"""The only door to rclone. Every call the delivery makes to the remote is built here.

Delivery copies a finished job to Google Drive and then deletes the local copy, so
one wrong flag can cost a client's photographs. Hence the shape of this file:

- Every command is an argv list, never a shell string, and `run` accepts only the
  subcommands and flags listed below. `move`, `moveto`, `sync`, `delete`, `purge`,
  `rmdir`, `rmdirs`, `dedupe`, `cleanup` and `link` (which makes a folder public)
  cannot be spelled from here, and neither can a flag that makes a copy or a check
  skip a file or trust one it did not compare: filters, `--size-only`,
  `--ignore-checksum`, `--ignore-existing`, `-L`. A filter on `copy` and not on
  `check`, or the reverse, either blocks the delete forever or deletes files nobody
  verified.
- rclone reads RCLONE_<FLAG> environment variables as if the flag were typed, so
  the child gets an environment without them. Only the variables that say where the
  config is, or unlock it, survive.
- The exit status is read from the process itself and handed back. A shell pipe
  (`| tail`) would hide it.
- No call waits forever: the reads have a deadline, and a copy or a check that goes
  silent is stopped (IDLE_TIMEOUT).
- $PE_RCLONE, the stand-in rclone of the tests, is only ever pointed at local
  folders. A stand-in can answer "identical" for files it never stored; it must
  never be able to say so about a real remote.

`DRIVE_REMOTE` is read from the environment. Loading `_config/.env` into it is the
caller's job; this module never reads a file of settings.

What rclone v1.74.4 was seen to do, on a local-folder remote, and what this file
relies on, is noted where it matters.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unicodedata


class DriveError(Exception):
    """A refusal or a failure. The message is one line a person can act on."""


# Seconds allowed for the calls that only read the remote: its folders, features,
# quota, and the listing of one job's files with their checksums.
QUICK_TIMEOUT = 300

# Seconds of silence after which a copy or a check is taken for hung and killed.
# Both run with `--stats 15s -v`, and rclone v1.74.4 then prints a stats line every
# 15 s once both ends are open, even while nothing moves (seen during a check's
# hashing); ten minutes without a line is not a slow transfer but a process that
# will never finish. A big job takes as long as it needs: only silence is cut
# short, and a copy stopped half way only means a slower resume.
IDLE_TIMEOUT = 600

# How often a running rclone is looked at for those two limits.
_POLL = 0.2

# Where Homebrew installs rclone, for a process started without the login PATH.
_FALLBACK_RCLONE = ("/opt/homebrew/bin/rclone", "/usr/local/bin/rclone")

# What `run` will pass to rclone, and nothing else.
SUBCOMMANDS = frozenset({"lsjson", "about", "backend", "copy", "check"})
BACKEND_COMMANDS = frozenset({"features"})
FLAGS = {  # flag -> whether it takes a value
    "--dirs-only": False,
    "--files-only": False,
    "-R": False,
    "--hash": False,
    "--no-mimetype": False,
    "--no-modtime": False,
    "--json": False,
    "--one-way": False,
    "--stats-one-line": False,
    "-v": False,
    "--transfers": True,
    "--stats": True,
    "--combined": True,
    "--hash-type": True,
}

COPY_FLAGS = ("--transfers", "4", "--stats", "15s", "--stats-one-line", "-v")
# Display only: they change what check prints, never what it compares. They give
# the stats line every 15 s that IDLE_TIMEOUT listens for; a plain check is silent
# until it ends.
CHECK_FLAGS = ("--stats", "15s", "--stats-one-line", "-v")
LIST_FLAGS = ("-R", "--files-only", "--hash", "--no-mimetype", "--no-modtime")

# An rclone remote spec: a remote name, a colon, then any path. Remote names may
# hold letters, digits, `_ . + @ -` and spaces, and neither start with `-` or a
# space nor end with a space (rclone's own rule).
_REMOTE = re.compile(r"[\w.+@][\w.+@ -]*(?<! ):")

# A Drive folder id, as it goes into a URL.
_DRIVE_ID = re.compile(r"[A-Za-z0-9_-]+")


# ---------------------------------------------------------------- names and roots

def unsafe_char(text: str) -> "str | None":
    """The first character rclone cannot carry verbatim through its reports, or None.

    rclone v1.74.4 writes a control character in `check --combined` as its U+2400
    control picture (a newline comes out as U+240A), writes a literal control
    picture with a U+201B quote in front, and fails to copy a name holding U+201B
    at all. A name with any of them can never match the walk, so it is refused up
    front, where the message can say why. Line and paragraph separators and lone
    surrogates (bytes that are not UTF-8) are refused with them.
    """
    for ch in text:
        code = ord(ch)
        if (unicodedata.category(ch) in ("Cc", "Cs", "Zl", "Zp")
                or 0x2400 <= code <= 0x243F or code == 0x201B):
            return ch
    return None


def check_name(name) -> str:
    """Refuse a folder name that rclone could read as a flag, a path or another name.

    Spaces inside, accents, `@ & #` and quotes are fine: every call is an argv list.
    """
    if not isinstance(name, str) or not name:
        raise DriveError("the folder name is empty")
    bad = unsafe_char(name)
    if bad is not None:
        raise DriveError(f"the folder name {name!r} holds {bad!r}, which rclone "
                         "cannot carry safely")
    if name.startswith("-"):
        raise DriveError(f"the folder name {name!r} starts with '-' and would be "
                         "read as an rclone flag")
    if name in (".", "..") or "/" in name:
        raise DriveError(f"{name!r} is not a single folder name")
    if name != name.strip():
        raise DriveError(f"the folder name {name!r} starts or ends with a space")
    if len(name.encode("utf-8")) > 255:
        raise DriveError(f"the folder name {name[:40]!r}... is longer than 255 bytes")
    return name


def _check_root(root, what: str = "the remote") -> str:
    """An rclone remote spec (`pe-drive:`, `pe-drive:sub/dir`) or an absolute path."""
    if not isinstance(root, str) or not root:
        raise DriveError(f"{what} is empty")
    bad = unsafe_char(root)
    if bad is not None:
        raise DriveError(f"{what} {root!r} holds {bad!r}")
    if root.startswith("/") or _REMOTE.match(root):
        return root
    raise DriveError(f"{what} must be an rclone remote such as `pe-drive:` or an "
                     f"absolute folder path, not {root!r}")


def remote_root() -> str:
    """The configured destination: `DRIVE_REMOTE`, a remote spec or an absolute path."""
    root = os.environ.get("DRIVE_REMOTE", "").strip()
    if not root:
        raise DriveError("DRIVE_REMOTE is not set: add the line "
                         "`DRIVE_REMOTE=pe-drive:` to _config/.env")
    return _check_root(root, "DRIVE_REMOTE")


def is_local(root) -> bool:
    """True when the remote is a folder on this machine (tests), not an rclone remote."""
    return isinstance(root, str) and root.startswith("/")


def join(root, name) -> str:
    """The destination of a folder called `name` under `root`.

    `pe-drive:` + name gets no slash (`remote:/name` is an absolute path on some
    backends); `pe-drive:sub/dir` and a local folder get one.
    """
    _check_root(root)
    check_name(name)
    return root + name if root.endswith((":", "/")) else root + "/" + name


def _local_dir(path, *, must_exist: bool = True) -> str:
    """An absolute local folder, as rclone must see it.

    Always absolute: a relative path holding a colon (`Job_1:x`) would be read by
    rclone as a remote called `Job_1`. Never a symbolic link: the job is walked as
    the folder itself.
    """
    p = os.path.abspath(os.fspath(path))
    bad = unsafe_char(p)
    if bad is not None:
        raise DriveError(f"the local path {p!r} holds {bad!r}")
    if os.path.islink(p):
        raise DriveError(f"{p} is a symbolic link; rclone is only pointed at a real folder")
    if must_exist:
        if not os.path.isdir(p):
            raise DriveError(f"{p} is not a folder")
    else:
        if os.path.lexists(p) and not os.path.isdir(p):
            raise DriveError(f"{p} exists and is not a folder")
        if not os.path.isdir(os.path.dirname(p)):
            raise DriveError(f"{os.path.dirname(p)} does not exist")
    return p


# ---------------------------------------------------------------- running rclone

def rclone() -> str:
    """The rclone binary: $PE_RCLONE when set, else the one on PATH, else Homebrew's."""
    override = os.environ.get("PE_RCLONE", "")
    if override:
        if os.path.isfile(override) and os.access(override, os.X_OK):
            return override
        raise DriveError(f"PE_RCLONE={override!r} is not an executable file; "
                         "unset it to use the rclone on PATH")
    found = shutil.which("rclone")
    if found:
        return found
    for candidate in _FALLBACK_RCLONE:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise DriveError("rclone is not installed: brew install rclone")


def _vet(args) -> "list[str]":
    """The argument list, if every part of it is on the allowlist above."""
    if isinstance(args, (str, bytes)) or not isinstance(args, (list, tuple)):
        raise DriveError("rclone arguments must be a list, never a shell string")
    args = list(args)
    if not args or not all(isinstance(a, str) for a in args):
        raise DriveError("rclone arguments must be a non-empty list of strings")
    sub = args[0]
    if sub not in SUBCOMMANDS:
        raise DriveError(f"refusing to run `rclone {sub}`: only "
                         f"{', '.join(sorted(SUBCOMMANDS))} are run from here")
    if sub == "backend" and (len(args) < 2 or args[1] not in BACKEND_COMMANDS):
        raise DriveError("refusing `rclone backend` for anything but `features`")
    needs_value = None
    for arg in args[1:]:
        if needs_value is not None:
            if arg.startswith("-") or not arg:
                raise DriveError(f"{needs_value} needs a value, got {arg!r}")
            needs_value = None
            continue
        if arg.startswith("-"):
            flag, eq, _ = arg.partition("=")
            if flag not in FLAGS:
                raise DriveError(f"refusing to pass {flag} to rclone")
            if FLAGS[flag] and not eq:
                needs_value = flag
            elif not FLAGS[flag] and eq:
                raise DriveError(f"{flag} takes no value")
    if needs_value is not None:
        raise DriveError(f"{needs_value} needs a value")
    return args


def _positionals(args) -> "list[str]":
    """The parts of a vetted argument list that are neither flags nor flag values."""
    found, skip = [], False
    for arg in args[1:]:
        if skip:
            skip = False
        elif arg.startswith("-"):
            flag, eq, _ = arg.partition("=")
            skip = FLAGS[flag] and not eq
        else:
            found.append(arg)
    return found


def _refuse_standin(args) -> None:
    """Refuse to point a stand-in rclone ($PE_RCLONE) at anything but local folders."""
    if not os.environ.get("PE_RCLONE"):
        return
    for arg in _positionals(args):
        if not arg.startswith("/") and _REMOTE.match(arg):
            raise DriveError(f"PE_RCLONE names a stand-in rclone for tests, and a stand-in "
                             f"is never pointed at a remote ({arg!r}); unset PE_RCLONE")


def _child_env() -> dict:
    """This process's environment minus every RCLONE_* variable that is a flag.

    RCLONE_SIZE_ONLY=true would turn `check` into a size comparison, RCLONE_EXCLUDE
    would hide files from both commands, RCLONE_LOCAL_COPY_LINKS would follow links
    out of the job. Kept: RCLONE_CONFIG, RCLONE_CONFIG_* (the config password and
    remotes defined in the environment) and RCLONE_PASSWORD_COMMAND. Options for
    the remote belong in its section of rclone.conf, which rclone reads as usual.
    """
    env = {}
    for key, value in os.environ.items():
        if key.startswith("RCLONE_") and not (
                key == "RCLONE_CONFIG" or key.startswith("RCLONE_CONFIG_")
                or key == "RCLONE_PASSWORD_COMMAND"):
            continue
        env[key] = value
    return env


def run(args, *, stream=None, timeout=None, idle=None) -> subprocess.CompletedProcess:
    """Run `rclone <args>` and return its exit code, stdout and stderr.

    `stream`, when callable, gets every output line (stdout and stderr, newline
    stripped) as it arrives, from a reader thread, one call at a time; the lines
    are kept as well. A stream that raises is dropped for the rest of the run: the
    console is a view, and losing it must not stop or change the transfer. stdin is
    closed, so rclone can never sit waiting for a password nobody will type.

    `timeout` bounds the whole run and `idle` the silence between two lines, in
    seconds. Past either, rclone is killed and the call raises DriveError.
    """
    args = _vet(args)
    _refuse_standin(args)
    argv = [rclone(), *args]
    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, env=_child_env())
    out: "list[str]" = []
    err: "list[str]" = []
    lock = threading.Lock()
    live = [stream if callable(stream) else None]
    heard = [time.monotonic()]

    def pump(pipe, sink):
        with pipe:
            for raw in iter(pipe.readline, b""):
                line = raw.decode("utf-8", "replace")
                with lock:
                    heard[0] = time.monotonic()
                    sink.append(line)
                    if live[0] is not None:
                        try:
                            live[0](line.rstrip("\r\n"))
                        except Exception:
                            live[0] = None

    readers = [threading.Thread(target=pump, args=(proc.stdout, out), daemon=True),
               threading.Thread(target=pump, args=(proc.stderr, err), daemon=True)]
    for reader in readers:
        reader.start()
    try:
        why = _watch(proc, lock, heard, timeout, idle)
    except BaseException:
        _kill(proc, readers)
        raise
    if why is not None:
        _kill(proc, readers)
        raise DriveError(f"rclone {args[0]} {why}")
    # rclone has exited; its pipes close with it. A child it left behind holding
    # them (a password command) must not hold this call up for ever either.
    for reader in readers:
        reader.join(timeout=30)
    if any(reader.is_alive() for reader in readers):
        raise DriveError(f"rclone {args[0]} exited, but its output never closed")
    return subprocess.CompletedProcess(argv, proc.returncode, "".join(out), "".join(err))


def _watch(proc, lock, heard, timeout, idle) -> "str | None":
    """Wait for rclone to exit; None when it did, else why it must be stopped."""
    started = time.monotonic()
    while True:
        try:
            proc.wait(timeout=_POLL)
            return None
        except subprocess.TimeoutExpired:
            pass
        now = time.monotonic()
        with lock:
            quiet = now - heard[0]
        if timeout is not None and now - started >= timeout:
            return f"was stopped after {timeout} s without finishing"
        if idle is not None and quiet >= idle:
            return f"printed nothing for {idle} s and was stopped as hung"


def _kill(proc, readers) -> None:
    proc.kill()
    proc.wait()
    for reader in readers:
        reader.join(timeout=5)


def tail(text: str, lines: int = 4) -> str:
    """The last few non-empty lines of rclone's output, on one line."""
    kept = [line.strip() for line in text.splitlines() if line.strip()]
    return " | ".join(kept[-lines:]) or "(no output)"


# ---------------------------------------------------------------- reading the remote

def list_folders(root) -> "list[dict]":
    """The folders directly under `root`: [{"name": ..., "id": ... or None}].

    From `rclone lsjson <root> --dirs-only`. An empty root is an empty list. A
    non-zero exit, or output that is not the expected JSON, is a DriveError: on a
    missing folder rclone v1.74.4 prints a lone `[` and exits 3, which must not
    read as "no folders". A local remote has no "ID" field, so its ids are None.
    """
    _check_root(root)
    res = run(["lsjson", root, "--dirs-only"], timeout=QUICK_TIMEOUT)
    if res.returncode != 0:
        raise DriveError(f"could not list {root} (rclone exit {res.returncode}): "
                         f"{tail(res.stderr)}")
    try:
        items = json.loads(res.stdout)
    except ValueError:
        raise DriveError(f"the listing of {root} is not JSON: {res.stdout[:120]!r}") from None
    if not isinstance(items, list):
        raise DriveError(f"the listing of {root} is not a list: {res.stdout[:120]!r}")
    folders = []
    for item in items:
        if (not isinstance(item, dict) or not isinstance(item.get("Name"), str)
                or not item["Name"] or item.get("IsDir") is not True):
            raise DriveError(f"unexpected entry in the listing of {root}: {item!r}"[:300])
        fid = item.get("ID")
        folders.append({"name": item["Name"],
                        "id": fid if isinstance(fid, str) and fid else None})
    return folders


def free_bytes(root) -> "int | None":
    """Free space on the remote, from `rclone about <root> --json`, or None.

    None when the backend has no `about` (rclone exits 1 with "... doesn't support
    about") or when its answer has no "free" (a quota-less drive). Any other
    failure is a DriveError.
    """
    _check_root(root)
    res = run(["about", root, "--json"], timeout=QUICK_TIMEOUT)
    if res.returncode != 0:
        said = res.stderr.lower()
        if ("doesn't support about" in said or "not supported" in said
                or "not implemented" in said):
            return None
        raise DriveError(f"could not read the free space of {root} (rclone exit "
                         f"{res.returncode}): {tail(res.stderr)}")
    try:
        info = json.loads(res.stdout)
    except ValueError:
        raise DriveError(f"`rclone about {root}` did not print JSON: "
                         f"{res.stdout[:120]!r}") from None
    if not isinstance(info, dict):
        raise DriveError(f"`rclone about {root}` printed {res.stdout[:120]!r}")
    free = info.get("free")
    if isinstance(free, bool) or not isinstance(free, (int, float)) or free < 0:
        return None
    return int(free)


def features(root) -> dict:
    """What `rclone backend features <root>` says: {"hashes": [...], "local_root": ...}.

    `hashes` are the checksums the remote can report. An empty list means `check`
    can compare sizes only: rclone v1.74.4 then still exits 0 and marks every file
    `=` (seen against a crypt remote), so a caller that needs proof refuses such a
    remote before copying anything.

    `local_root` is the folder on this machine behind the remote, when rclone says
    the remote is local (its IsLocal feature), else None (Drive). v1.74.4 reports a
    plain folder and an alias remote over one alike: IsLocal, with the folder's
    absolute path as "Root". The caller needs it to refuse a destination that is the
    job itself.
    """
    _check_root(root)
    res = run(["backend", "features", root], timeout=QUICK_TIMEOUT)
    if res.returncode != 0:
        raise DriveError(f"could not read the features of {root} (rclone exit "
                         f"{res.returncode}): {tail(res.stderr)}")
    try:
        info = json.loads(res.stdout)
    except ValueError:
        raise DriveError(f"`rclone backend features {root}` did not print JSON") from None
    hashes = info.get("Hashes") if isinstance(info, dict) else None
    if not isinstance(hashes, list) or not all(isinstance(h, str) for h in hashes):
        raise DriveError(f"`rclone backend features {root}` gave no hash list")
    flags = info.get("Features")
    local_root = None
    if isinstance(flags, dict) and flags.get("IsLocal") is True:
        local_root = info.get("Root")
        if not isinstance(local_root, str) or not local_root.startswith("/"):
            raise DriveError(f"{root} is a folder on this machine, but rclone did not say "
                             f"which one (Root {local_root!r})")
    return {"hashes": [h for h in hashes if h], "local_root": local_root}


def hash_types(root) -> "list[str]":
    """The checksums the remote can report (see features)."""
    return features(root)["hashes"]


def list_files(dest, hash_type: str) -> "list[dict]":
    """Every file under `dest` as the remote itself lists it, with its checksum.

    From `rclone lsjson <dest> -R --files-only --hash --hash-type <type>
    --no-mimetype --no-modtime`: [{"path", "size", "hash"}], the path relative, with
    forward slashes, as stored (v1.74.4 keeps an NFD name in NFD); the hash in
    lowercase hex, or None when the remote has none for that file. Drive can keep
    two files of one name side by side, so a path may come twice: the caller's to
    refuse.

    A witness independent of `check`: the caller holds it against checksums it
    computed itself from the bytes on its disk. A non-zero exit (a missing folder
    exits 3) or output that is not that JSON is a DriveError.
    """
    _check_root(dest, "the folder")
    if not isinstance(hash_type, str) or not re.fullmatch(r"[a-z0-9]+", hash_type):
        raise DriveError(f"{hash_type!r} is not a checksum name")
    res = run(["lsjson", dest, *LIST_FLAGS, "--hash-type", hash_type], timeout=QUICK_TIMEOUT)
    if res.returncode != 0:
        raise DriveError(f"could not list the files of {dest} (rclone exit "
                         f"{res.returncode}): {tail(res.stderr)}")
    try:
        items = json.loads(res.stdout)
    except ValueError:
        raise DriveError(f"the listing of {dest} is not JSON: {res.stdout[:120]!r}") from None
    if not isinstance(items, list):
        raise DriveError(f"the listing of {dest} is not a list: {res.stdout[:120]!r}")
    files = []
    for item in items:
        hashes = item.get("Hashes", {}) if isinstance(item, dict) else None
        if (not isinstance(item, dict) or not isinstance(item.get("Path"), str)
                or not item["Path"] or item.get("IsDir") is not False
                or isinstance(item.get("Size"), bool) or not isinstance(item.get("Size"), int)
                or not isinstance(hashes, dict)):
            raise DriveError(f"unexpected entry in the listing of {dest}: {item!r}"[:300])
        digest = hashes.get(hash_type)
        files.append({"path": item["Path"], "size": item["Size"],
                      "hash": digest.lower() if isinstance(digest, str) and digest else None})
    return files


def folder_url(folder) -> "str | None":
    """The Drive link of a folder (a list_folders entry, or its id), when an id is known.

    Never `rclone link`: that makes the folder public.
    """
    fid = folder.get("id") if isinstance(folder, dict) else folder
    if isinstance(fid, str) and _DRIVE_ID.fullmatch(fid):
        return "https://drive.google.com/drive/folders/" + fid
    return None


# ---------------------------------------------------------------- moving and comparing

def copy_up(local_dir, dest, stream=None) -> int:
    """`rclone copy <local_dir> <dest>`; the exit code. No filter flags, ever.

    rclone v1.74.4 skips a symbolic link here with only a NOTICE, and does not copy
    an empty folder: the caller's own walk has to account for both.
    """
    src = _local_dir(local_dir)
    _check_root(dest, "the destination")
    return run(["copy", src, dest, *COPY_FLAGS], stream=stream, idle=IDLE_TIMEOUT).returncode


def copy_down(src, local_dir, stream=None) -> int:
    """`rclone copy <src> <local_dir>` for a restore; the exit code."""
    _check_root(src, "the source")
    dst = _local_dir(local_dir, must_exist=False)
    return run(["copy", src, dst, *COPY_FLAGS], stream=stream, idle=IDLE_TIMEOUT).returncode


# `rclone check --combined` lines, as rclone v1.74.4 writes them (and as its
# docs say): "+" is a file only in the source, i.e. missing on the destination;
# "-" is a file only in the destination, which --one-way never reports.
_SIGILS = {"=": "matched", "*": "differ", "+": "missing", "-": "extra", "!": "errors"}

_UNHASHED = re.compile(r"(\d+) hashes could not be checked")


def parse_combined(text: str) -> dict:
    """The combined report as sets of paths, one per sigil.

    Paths are as rclone prints them: relative, forward slashes, in the source's
    Unicode form. Split on "\\n" only: rclone ends lines with it, and a name may
    hold characters that str.splitlines would also break on. A line that is not
    `<sigil> <path>` lands in "errors", so it can only ever fail a check.
    """
    report = {key: set() for key in _SIGILS.values()}
    for line in text.split("\n"):
        if not line:
            continue
        if len(line) > 2 and line[1] == " " and line[0] in _SIGILS:
            report[_SIGILS[line[0]]].add(line[2:])
        else:
            report["errors"].add(f"unreadable report line {line!r}")
    return report


def _unchecked_hashes(log: str) -> int:
    """How many files `check` compared by size alone, from its own summary lines."""
    count = sum(int(n) for n in _UNHASHED.findall(log))
    if "No common hash found" in log:
        count = max(count, 1)
    return count


def _check(src: str, dst: str, stream=None) -> dict:
    with tempfile.TemporaryDirectory(prefix="pe-check-") as tmp:
        path = os.path.join(tmp, "combined.txt")
        res = run(["check", src, dst, "--one-way", "--combined", path, *CHECK_FLAGS],
                  stream=stream, idle=IDLE_TIMEOUT)
        try:
            with open(path, "rb") as fh:
                raw = fh.read().decode("utf-8", "surrogateescape")
        except FileNotFoundError:
            raise DriveError(f"rclone check wrote no report (exit {res.returncode}): "
                             f"{tail(res.stderr)}") from None
    report = parse_combined(raw)
    report.update(code=res.returncode, raw=raw, log=res.stderr,
                  unhashed=_unchecked_hashes(res.stderr))
    return report


def check(local_dir, dest, stream=None) -> dict:
    """`rclone check <local_dir> <dest> --one-way --combined <file>`, parsed.

    (Plus CHECK_FLAGS, which only make it print while it works.) Returns code, matched, differ, missing (on the destination), extra (on the
    destination only; empty under --one-way), errors, raw (the report), log
    (rclone's stderr) and unhashed (files compared by size alone, from the log).
    """
    src = _local_dir(local_dir)
    _check_root(dest, "the destination")
    return _check(src, dest, stream)


def check_down(src, local_dir, stream=None) -> dict:
    """The restore direction: every file of `src` present in `local_dir` and equal."""
    _check_root(src, "the source")
    return _check(src, _local_dir(local_dir), stream)
