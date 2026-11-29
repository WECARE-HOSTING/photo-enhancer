#!/usr/bin/env python3
"""Delivery core: put a finished job on the remote, prove it arrived whole and
identical, and only then let the local copy go.

A job folder holds the photographer's camera originals, the edits and the finals.
Once `discard_local` has run, the remote holds the only copy. So this module is
built to say no:

- `upload_and_verify` deletes nothing but what `prune` names, all of it
  regenerable. It returns a Verdict, and only a passing Verdict opens the door.
- A passing Verdict needs two witnesses that agree: rclone's own `check`, and the
  remote's listing of the copy held against checksums computed here, from the
  bytes on this disk. A check that answers "identical" for a file the remote does
  not hold cannot pass alone.
- `discard_local` acts only on a passing Verdict that `upload_and_verify` issued in
  this process for this very folder, and only if a fresh walk finds every file as
  it was walked before the copy: same paths, sizes, times and inodes. It walks once
  more after moving the job out of its folder, so a late write is never lost.
- `clean_trash` removes only what `discard_local` marked as confirmed.
- Anything that goes wrong becomes ok=False with a reason, never a delete.

It takes paths and names, never a job object: it knows the stage folders' names,
for `prune`, and nothing else of stages, the index or job.md — its caller decides
those. Every rclone call goes through `drive`. Its tests are `test_delivery.py`,
beside this file.
"""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import shutil
import stat
import sys
import threading
import unicodedata
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "shared"))
import drive  # noqa: E402
import paths  # noqa: E402
from drive import DriveError  # noqa: E402

# ---------------------------------------------------------------- what is pruned

# Regenerable, so removed locally before the upload: the upload set is then
# exactly the tree that is walked, copied and checked. Nothing is filtered on the
# rclone side; there are no filter flags anywhere.
#
# Narrow on purpose. `0_selection/source/` is the photographer's delivery as it
# arrived, and a `gate.txt`, a `review.html` or a half-downloaded `.part` in there
# is theirs: Finder's `.DS_Store` is the only thing ever removed from it. The
# pipeline's own page files and half-written downloads sit at the top of a stage
# folder, and only there are they removed.
STAGE_FOLDERS = tuple(paths.STAGE_FOLDERS.values())
SOURCE = paths.STAGE_FOLDERS["selection"] + "/source"
PRUNE_TOP_DIRS = (paths.STAGE_FOLDERS["selection"] + "/proxies",)       # only here
PRUNE_STAGE_FILES = ("review.html", "Open.command", "gate.txt")         # <stage>/<name>
PRUNE_STAGE_SUFFIXES = (".part",)                                       # <stage>/*.part
PRUNE_FILES = (".DS_Store",)                                            # anywhere
PRUNE_DIRS = ("__pycache__",)                                           # anywhere but source/

INCOMING_PREFIX = ".incoming-restore-"

# What discard_local calls a job in the trash: `<name>.unconfirmed-<id>` from the
# moment it is moved there until its last walk matches the verified one, then
# `<name>.verified-<id>`. clean_trash removes the second kind and nothing else.
UNCONFIRMED = ".unconfirmed-"
VERIFIED = ".verified-"
_TRASHED = re.compile(r".+" + re.escape(VERIFIED) + r"[0-9a-f]{16}")

# Checksums that rclone can ask a remote for and hashlib can compute here, best first.
_ALGORITHMS = ("md5", "sha1", "sha256")

# A remote folder of job N: `Job_<digits>_...`, or a bare `Job_<digits>`.
_JOB_NUMBER = re.compile(r"Job_(\d+)(?=_|$)")
# The job's own folder name carries its number and a slug: `Job_<digits>_<slug>`.
_OWN_NAME = re.compile(r"Job_(\d+)_.")


@dataclass(frozen=True)
class Verdict:
    """What upload_and_verify, or restore, concluded. Branch on `ok` alone.

    `reasons` says why not, one line each. `report` holds the numbers, in plain
    JSON types, for the caller to log. `path` and `files` name the folder and the
    files a passing upload verdict speaks for; `token` ties it to the seal this
    process keeps, which is what discard_local checks. A Verdict built by hand,
    rebuilt from saved data or carried to another process has no seal, and nothing
    is deleted on its word.
    """

    ok: bool
    reasons: list = field(default_factory=list)
    url: "str | None" = None
    report: dict = field(default_factory=dict)
    path: "str | None" = field(default=None, repr=False)
    files: frozenset = field(default=frozenset(), repr=False)
    token: "str | None" = field(default=None, repr=False, compare=False)


@dataclass(frozen=True)
class _Seal:
    pid: int
    path: str            # realpath of the job folder
    folder: tuple        # (st_dev, st_ino) of the job folder
    files: frozenset
    fingerprint: tuple   # sorted (path, size, mtime_ns, ctime_ns, ino, dev)


# Issued by upload_and_verify for a passing verdict, taken (once) by discard_local.
_SEALS: "dict[str, _Seal]" = {}
_SEALS_LOCK = threading.Lock()


# ---------------------------------------------------------------- small helpers

def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _few(items, limit: int = 5) -> str:
    items = sorted(items)
    shown = ", ".join(repr(i) for i in items[:limit])
    return shown + (f" and {len(items) - limit} more" if len(items) > limit else "")


def _human(n) -> str:
    if n is None:
        return "an unknown amount"
    size = float(n)
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1000:
            return f"{size:.0f} {unit}" if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1000
    return f"{size:.1f} TB"


def _reason(exc: Exception) -> str:
    return str(exc) if isinstance(exc, DriveError) else f"{type(exc).__name__}: {exc}"


def _guarded(stream):
    """A caller's line sink that can fail without failing the delivery."""
    live = [stream if callable(stream) else None]

    def say(line: str) -> None:
        if live[0] is not None:
            try:
                live[0](line)
            except Exception:
                live[0] = None
    return say


def _tee(say, tail):
    """Pass rclone's lines on to the console, keeping the last few for the reasons."""
    def feed(line: str) -> None:
        if tail is not None and line.strip():
            tail.append(line.strip())
        say(line)
    return feed


def _job_root(job_dir) -> str:
    path = os.path.abspath(os.fspath(job_dir))
    if os.path.islink(path):
        raise DriveError(f"{path} is a symbolic link, not the job folder itself")
    if not os.path.isdir(path):
        raise DriveError(f"{path} is not a folder")
    return path


def _is_real_dir(path: str) -> bool:
    try:
        return stat.S_ISDIR(os.lstat(path).st_mode)
    except OSError:
        return False


def _is_real_file(path: str) -> bool:
    try:
        return stat.S_ISREG(os.lstat(path).st_mode)
    except OSError:
        return False


def _folder_id(path: str) -> tuple:
    try:
        st = os.lstat(path)
    except OSError as e:
        raise DriveError(f"cannot read the folder {path} ({e.strerror or e})") from None
    return (st.st_dev, st.st_ino)


def _job_number(folder_name: str) -> "int | None":
    m = _JOB_NUMBER.match(_nfc(folder_name))
    return int(m.group(1)) if m else None


def _check_number(name: str, number) -> None:
    if isinstance(number, bool) or not isinstance(number, int) or number < 0:
        raise DriveError(f"the job number must be a whole number, not {number!r}")
    m = _OWN_NAME.match(_nfc(name))
    if not m:
        raise DriveError(f"{name!r} is not a job folder name (Job_<number>_<name>)")
    if int(m.group(1)) != number:
        raise DriveError(f"{name!r} carries job number {int(m.group(1))}, not {number}")


def _algorithm(hashes, root) -> str:
    """The checksum both witnesses compare: one the remote reports and hashlib knows."""
    if not hashes:
        raise DriveError(f"{root} reports no checksums, so nothing copied to or from it "
                         "can be proven identical")
    for algo in _ALGORITHMS:
        if algo in hashes:
            return algo
    raise DriveError(f"{root} reports only {', '.join(hashes)} checksums, and none of them "
                     "can be computed here to prove a copy identical")


def _refuse_overlap(jroot: str, dest: str) -> None:
    """Refuse a destination folder on this machine that is the job, inside it, or holds it.

    rclone v1.74.4 asked to copy a folder onto itself logs "Nothing to do as source
    and destination are the same" and exits 0, and a check of a folder against
    itself marks every file `=`. So a remote root that is the jobs folder (or an
    alias remote over it) passes every other condition of the gate, with the job as
    its own backup, and the discard then deletes the only copy. Compared by device
    and inode, so another spelling of the same folder (a link, `..`, another letter
    case on this Mac) is caught as well.
    """
    def chain(path):
        path = os.path.realpath(path)
        while True:
            yield path
            parent = os.path.dirname(path)
            if parent == path:
                return
            path = parent

    def same(a, b):
        try:
            return os.path.samefile(a, b)
        except OSError:
            return False

    if any(same(up, jroot) for up in chain(dest)):
        raise DriveError(f"the destination {dest} is the job folder itself, or inside it: "
                         "the job would be its own backup; point the remote elsewhere")
    if any(same(up, dest) for up in chain(jroot)):
        raise DriveError(f"the job lies inside the destination {dest}: the job would be its "
                         "own backup; point the remote elsewhere")


# ---------------------------------------------------------------- prune and walk

def prune(job_dir) -> "list[str]":
    """Remove the regenerable files and folders; return what went, relative, sorted.

    Removes a real `0_selection/proxies/` folder at the top of the job; at the top
    of each stage folder (`<job>/<stage>/<file>`), real files named review.html,
    Open.command or gate.txt and real files ending in .part; anywhere, real
    .DS_Store files; and anywhere but `0_selection/source/`, real folders named
    __pycache__. Inside `0_selection/source/` only .DS_Store goes. A symbolic link
    is never followed and never removed, whatever its name: it stays for walk() to
    refuse, loudly, so a person decides. Nothing outside job_dir is touched.
    """
    root = _job_root(job_dir)
    removed = []
    for rel in PRUNE_TOP_DIRS:
        parts = rel.split("/")
        if all(_is_real_dir(os.path.join(root, *parts[:i + 1])) for i in range(len(parts))):
            shutil.rmtree(os.path.join(root, *parts))
            removed.append(rel + "/")
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        rel_dir = os.path.relpath(dirpath, root)
        rel_dir = "" if rel_dir == "." else rel_dir.replace(os.sep, "/")
        prefix = rel_dir + "/" if rel_dir else ""
        in_source = rel_dir == SOURCE or rel_dir.startswith(SOURCE + "/")
        stage_top = rel_dir in STAGE_FOLDERS
        for name in list(dirnames):
            path = os.path.join(dirpath, name)
            if not in_source and name in PRUNE_DIRS and _is_real_dir(path):
                shutil.rmtree(path)
                dirnames.remove(name)
                removed.append(prefix + name + "/")
        for name in filenames:
            if name in PRUNE_FILES or (stage_top and (name in PRUNE_STAGE_FILES
                                                      or name.endswith(PRUNE_STAGE_SUFFIXES))):
                path = os.path.join(dirpath, name)
                if _is_real_file(path):
                    os.unlink(path)
                    removed.append(prefix + name)
    return sorted(removed)


def _kind(mode: int) -> str:
    if stat.S_ISFIFO(mode):
        return "named pipe"
    if stat.S_ISSOCK(mode):
        return "socket"
    if stat.S_ISCHR(mode):
        return "character device"
    if stat.S_ISBLK(mode):
        return "block device"
    return "special file"


def _refuse_nfc_collisions(paths) -> None:
    """Two paths that are one name once accents are normalised.

    rclone matches names with Unicode normalisation (an NFD file on this Mac and
    its NFC twin on the remote are one file to it), so two such local files would
    be uploaded and checked as one. APFS cannot hold both in one folder; another
    disk can.
    """
    seen: "dict[str, str]" = {}
    for path in sorted(paths):
        key = _nfc(path)
        if key in seen:
            raise DriveError(f"{seen[key]!r} and {path!r} are the same name once accents "
                             "are normalised, and rclone would treat them as one file; "
                             "rename one")
        seen[key] = path


def _scan(job_dir) -> dict:
    """{relative path: (size, mtime_ns, ctime_ns, ino, dev)} for every file; or refuse."""
    root = _job_root(job_dir)
    files: dict = {}
    pending = [""]
    while pending:
        rel_dir = pending.pop()
        here = os.path.join(root, *rel_dir.split("/")) if rel_dir else root
        try:
            with os.scandir(here) as it:
                entries = list(it)
        except OSError as e:
            raise DriveError(f"cannot read the folder {rel_dir or '.'!r} in the job "
                             f"({e.strerror or e}); fix its permissions") from None
        for entry in entries:
            rel = f"{rel_dir}/{entry.name}" if rel_dir else entry.name
            bad = drive.unsafe_char(entry.name)
            if bad is not None:
                raise DriveError(f"{rel!r} has {bad!r} in its name, which rclone's report "
                                 "cannot carry verbatim; rename it")
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError as e:
                raise DriveError(f"cannot read {rel!r} in the job ({e.strerror or e})") from None
            if stat.S_ISLNK(st.st_mode):
                raise DriveError(f"the job holds a symbolic link, {rel!r}: rclone skips links, "
                                 "so it would never reach the remote; replace it with the "
                                 "real file or remove it")
            if stat.S_ISDIR(st.st_mode):
                pending.append(rel)
            elif stat.S_ISREG(st.st_mode):
                if not os.access(entry.path, os.R_OK):
                    raise DriveError(f"cannot read {rel!r} in the job; fix its permissions")
                files[rel] = (st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino, st.st_dev)
            else:
                raise DriveError(f"the job holds {rel!r}, a {_kind(st.st_mode)}, which "
                                 "cannot be uploaded")
    if not files:
        raise DriveError(f"the job folder {root} holds no files")
    _refuse_nfc_collisions(files)
    return files


def walk(job_dir) -> "set[str]":
    """Every regular file in the job, as relative POSIX paths.

    Refuses (DriveError) a symbolic link, a socket, pipe or device, a folder or file
    it cannot read, a name rclone's report cannot carry, two names that collide
    once accents are normalised, and a job with no files at all. Empty folders are
    not counted: rclone does not copy them.
    """
    return set(_scan(job_dir))


def _fingerprint(files: dict) -> tuple:
    return tuple(sorted((path, *meta) for path, meta in files.items()))


def _diff(before: dict, after: dict) -> str:
    added = set(after) - set(before)
    gone = set(before) - set(after)
    changed = {p for p in set(before) & set(after) if before[p] != after[p]}
    parts = []
    if added:
        parts.append(f"new: {_few(added, 3)}")
    if gone:
        parts.append(f"gone: {_few(gone, 3)}")
    if changed:
        parts.append(f"changed: {_few(changed, 3)}")
    return "; ".join(parts) or "the folder itself was replaced"


def _tree_size(root: str) -> int:
    """Bytes in regular files under root, links not followed; for the space check."""
    total = 0
    for dirpath, _dirs, names in os.walk(root, followlinks=False):
        for name in names:
            try:
                st = os.lstat(os.path.join(dirpath, name))
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode):
                total += st.st_size
    return total


def _digests(root: str, files, algo: str) -> dict:
    """{relative path: hex checksum} of every walked file, read here, links never followed."""
    sums = {}
    for rel in sorted(files):
        path = os.path.join(root, *rel.split("/"))
        digest = hashlib.new(algo)
        try:
            fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            with os.fdopen(fd, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    digest.update(chunk)
        except OSError as e:
            raise DriveError(f"cannot read {rel!r} in the job ({e.strerror or e})") from None
        sums[rel] = digest.hexdigest()
    return sums


# ---------------------------------------------------------------- the gate

def _summary(chk: dict) -> dict:
    """A check result in plain JSON types, for the report."""
    out = {"code": chk["code"], "matched": len(chk["matched"]), "unhashed": chk["unhashed"]}
    for key in ("differ", "missing", "extra", "errors"):
        out[key] = sorted(chk[key])[:50]
    return out


def _check_reasons(chk: dict, expected, where: str) -> "list[str]":
    """Everything a check must show before its source may be trusted to the remote.

    `expected` is the set of files walked on the side that was copied from.
    """
    reasons = []
    if chk["code"] != 0:
        reasons.append(f"rclone check exited {chk['code']}: {drive.tail(chk['log'])}")
    if chk["differ"]:
        reasons.append(f"{len(chk['differ'])} files differ {where}: {_few(chk['differ'])}")
    if chk["missing"]:
        reasons.append(f"{len(chk['missing'])} files are missing {where}: "
                       f"{_few(chk['missing'])}")
    if chk["errors"]:
        reasons.append(f"{len(chk['errors'])} files could not be checked: "
                       f"{_few(chk['errors'])}")
    if chk["unhashed"]:
        reasons.append(f"rclone compared {chk['unhashed']} files by size alone (no "
                       "checksum in common with the remote), which proves nothing")
    matched = chk["matched"]
    if not matched:
        reasons.append("rclone check confirmed no files at all")
    want = {_nfc(p) for p in expected}
    got = {_nfc(p) for p in matched}
    if got != want:
        detail = []
        if want - got:
            detail.append(f"not confirmed: {_few(want - got)}")
        if got - want:
            detail.append(f"confirmed but never walked: {_few(got - want)}")
        reasons.append("the files rclone confirmed are not the files walked ("
                       + "; ".join(detail) + ")")
    elif len(matched) != len(expected):
        reasons.append(f"rclone confirmed {len(matched)} paths for {len(expected)} files")
    return reasons


def _listing_reasons(listing, files: dict, digests: dict, algo: str,
                     exact: bool = False) -> "list[str]":
    """Everything the remote's own listing must show for the files walked here.

    The second witness, independent of `check`: each walked file listed
    (Unicode-normalised) with the size walked and with the checksum computed here
    from its bytes. Drive can hold two files of one name, and leaves an identical
    twin behind when a timed-out upload is retried; twins that both match are the
    same bytes twice, twins that differ are refused. With `exact` (a restore) the
    remote holds nothing else.
    """
    listed: "dict[str, list]" = {}
    for entry in listing:
        listed.setdefault(_nfc(entry["path"]), []).append(entry)
    absent, twice, sized, unsummed, unequal = [], [], [], [], []
    for rel, meta in files.items():
        entries = listed.get(_nfc(rel), [])
        if not entries:
            absent.append(rel)
        elif len(entries) > 1 and any(e != entries[0] for e in entries):
            twice.append(rel)
        elif entries[0]["size"] != meta[0]:
            sized.append(rel)
        elif entries[0]["hash"] is None:
            unsummed.append(rel)
        elif entries[0]["hash"] != digests[rel]:
            unequal.append(rel)
    reasons = []
    if absent:
        reasons.append(f"{len(absent)} files are not in the remote's own listing: "
                       f"{_few(absent)}")
    if twice:
        reasons.append(f"{len(twice)} files are on the remote more than once, and the "
                       f"copies differ: {_few(twice)}; remove the wrong ones by hand")
    if sized:
        reasons.append(f"{len(sized)} files have another size on the remote: {_few(sized)}")
    if unsummed:
        reasons.append(f"{len(unsummed)} files have no {algo} on the remote, so nothing "
                       f"proves them identical: {_few(unsummed)}")
    if unequal:
        reasons.append(f"{len(unequal)} files have another {algo} on the remote than the "
                       f"bytes on this disk: {_few(unequal)}")
    if exact:
        extra = set(listed) - {_nfc(p) for p in files}
        if extra:
            reasons.append(f"{len(extra)} files on the remote are not here: {_few(extra)}")
    return reasons


# ---------------------------------------------------------------- upload

def upload_and_verify(job_dir, root, name, number, stream=None) -> Verdict:
    """Copy the job to `root`/`name` and prove the copy whole and identical.

    In order: arguments (`name` is the folder's own name); pre-flight (rclone
    present, the remote lists and reports a checksum, a destination on this machine
    is not the job itself, free space above the job's size when the remote reports
    it, no other folder there with this job number, at most one already with this
    name, which is a resume); prune; walk; checksums of every file, read here; copy;
    check; the remote's own listing; the gate; the folder's link.

    The gate passes only if: copy exited 0; check exited 0; nothing differs, is
    missing or failed; check compared checksums, not sizes alone; the files check
    confirmed are, Unicode-normalised, exactly the files walked, and there are
    some; the remote lists every walked file exactly once, with its size and the
    checksum computed here; the job did not change during the upload; and
    afterwards the remote holds exactly one folder with this name.

    Never raises and never deletes anything but what prune() names. `stream`, when
    callable, gets rclone's lines and a few of its own, prefixed "delivery:".
    """
    say = _guarded(stream)
    report = {"name": name, "number": number, "root": root, "dest": None}
    try:
        verdict = _upload(job_dir, root, name, number, say, report)
    except Exception as e:
        verdict = Verdict(False, [_reason(e)], None, report)
    if verdict.ok:
        say(f"delivery: verified, {report['files']} files identical on {report['dest']}")
    else:
        for reason in verdict.reasons:
            say(f"delivery: NOT verified: {reason}")
    return verdict


def _upload(job_dir, root, name, number, say, report) -> Verdict:
    # The arguments, before anything reaches rclone or touches the folder.
    drive.check_name(name)
    _check_number(name, number)
    jroot = _job_root(job_dir)
    if _nfc(os.path.basename(jroot)) != _nfc(name):
        # Under another name the copy would merge into another job's folder on the
        # remote and overwrite its files of the same name, its only copy.
        raise DriveError(f"{jroot} is uploaded under its own name only, not as {name!r}")
    dest = drive.join(root, name)
    report["dest"] = dest

    # Pre-flight: read-only on both sides, so a refusal leaves everything as it was.
    drive.rclone()
    folders = drive.list_folders(root)
    feats = drive.features(root)
    report["hashes"] = feats["hashes"]
    algo = _algorithm(feats["hashes"], root)
    report["hash"] = algo
    for here in {root if drive.is_local(root) else None, feats["local_root"]} - {None}:
        _refuse_overlap(jroot, os.path.join(here, name))
    same = [f for f in folders if _nfc(f["name"]) == _nfc(name)]
    if len(same) > 1:
        raise DriveError(f"the remote already holds {len(same)} folders named {name!r}; "
                         "merge or remove the extras by hand first")
    others = [f["name"] for f in folders
              if _nfc(f["name"]) != _nfc(name) and _job_number(f["name"]) == number]
    if others:
        raise DriveError(f"job number {number} is already on the remote as "
                         f"{_few(others)}; two folders must never share a number")
    report["resume"] = bool(same)
    size = _tree_size(jroot)
    free = drive.free_bytes(root)
    report["free"] = free
    if free is not None and free <= size:
        raise DriveError(f"the remote has {_human(free)} free and the job takes "
                         f"{_human(size)}")

    report["pruned"] = prune(jroot)
    before = _scan(jroot)
    folder = _folder_id(jroot)
    files = frozenset(before)
    report["files"] = len(files)
    report["bytes"] = sum(meta[0] for meta in before.values())
    say(f"delivery: reading the {algo} of {len(files)} files ({_human(report['bytes'])})")
    digests = _digests(jroot, before, algo)

    say(f"delivery: copying {len(files)} files to {dest}")
    tail = deque(maxlen=8)
    code = drive.copy_up(jroot, dest, stream=_tee(say, tail))
    report["copy_exit"] = code

    say(f"delivery: comparing checksums with {dest}")
    chk = drive.check(jroot, dest, stream=_tee(say, None))
    report["check"] = _summary(chk)

    reasons = []
    if code != 0:
        reasons.append(f"rclone copy exited {code}: {' | '.join(tail) or '(no output)'}")
    reasons += _check_reasons(chk, files, "on the remote")
    try:
        listing = drive.list_files(dest, algo)
    except DriveError as e:
        reasons.append(f"the remote's own listing of {dest} failed: {e}")
    else:
        report["listed"] = len(listing)
        reasons += _listing_reasons(listing, before, digests, algo)
    after = _scan(jroot)
    if _folder_id(jroot) != folder or _fingerprint(after) != _fingerprint(before):
        reasons.append(f"the job changed while it was being uploaded ({_diff(before, after)})")
    mine = [f for f in drive.list_folders(root) if _nfc(f["name"]) == _nfc(name)]
    report["folders_named"] = len(mine)
    if len(mine) != 1:
        reasons.append(f"after the upload the remote holds {len(mine)} folders named "
                       f"{name!r}, not exactly one")
    if reasons:
        return Verdict(False, reasons, None, report)

    url = drive.folder_url(mine[0])     # best effort: no part of the gate
    report["url"] = url
    real = os.path.realpath(jroot)
    token = secrets.token_hex(16)
    with _SEALS_LOCK:
        _SEALS[token] = _Seal(os.getpid(), real, folder, files, _fingerprint(before))
    return Verdict(True, [], url, report, path=real, files=files, token=token)


# ---------------------------------------------------------------- discard

def discard_local(job_dir, trash_dir, verdict) -> None:
    """Delete the local job, on the word of a passing verdict for this very folder.

    Refuses (DriveError) unless `verdict` passed and was issued by
    upload_and_verify in this process for this folder, and unless a fresh walk,
    right before acting, finds every file exactly as the upload walked it. A
    verdict is good for one attempt.

    Then the folder is renamed into `trash_dir` (created if missing; same disk, so
    the move is atomic and a half-deleted job never sits where the job was) as
    `<name>.unconfirmed-<id>`, and walked once more there: out of its own path,
    nothing that writes by path can reach it any more, and whatever was written
    between the last walk and the move shows. Only if that walk still matches is it
    renamed `<name>.verified-<id>` and deleted; if not, it goes back where it was
    and nothing is deleted. If the deletion fails, the `.verified-` copy stays, the
    error says so, and clean_trash removes it later: by then the job is already
    safe on the remote.
    """
    if not isinstance(verdict, Verdict):
        raise DriveError("refusing to delete: that is not a delivery verdict")
    if verdict.ok is not True:
        raise DriveError("refusing to delete: the upload was not verified")
    with _SEALS_LOCK:
        seal = _SEALS.pop(verdict.token, None) if isinstance(verdict.token, str) else None
    if seal is None or seal.pid != os.getpid():
        raise DriveError("refusing to delete: this verdict was not issued by "
                         "upload_and_verify in this process, or was already used")
    jroot = _job_root(job_dir)
    real = os.path.realpath(jroot)
    if real != seal.path or verdict.path != seal.path or verdict.files != seal.files:
        raise DriveError(f"refusing to delete {real}: the verdict speaks for {seal.path}")
    if _folder_id(jroot) != seal.folder:
        raise DriveError(f"refusing to delete {real}: it is not the folder that was "
                         "verified, it was replaced since")

    troot = os.path.abspath(os.fspath(trash_dir))
    if os.path.islink(troot):
        raise DriveError(f"refusing to use {troot} as the trash: it is a symbolic link")
    treal = os.path.realpath(troot)
    if treal == real or treal.startswith(real + os.sep):
        raise DriveError(f"refusing to use {troot} as the trash: it is inside the job")
    try:
        os.makedirs(troot, exist_ok=True)
        if os.path.islink(troot) or not os.path.isdir(troot):
            raise DriveError(f"refusing to use {troot} as the trash: not a real folder")
        other_disk = os.lstat(troot).st_dev != os.lstat(jroot).st_dev
    except OSError as e:
        raise DriveError(f"refusing to delete: the trash {troot} cannot be used "
                         f"({e.strerror or e})") from None
    if other_disk:
        raise DriveError(f"refusing to delete: the trash {troot} is on another disk, so "
                         "moving the job into it would not be atomic")
    stamp = secrets.token_hex(8)
    base = os.path.basename(jroot)
    held = os.path.join(troot, base + UNCONFIRMED + stamp)
    gone = os.path.join(troot, base + VERIFIED + stamp)
    if os.path.lexists(held) or os.path.lexists(gone):
        raise DriveError(f"refusing to delete: {held} is in the way")

    # The last look from where the job sits: a change refuses before anything moves.
    _same_as_sealed(_scan(jroot), seal, real)
    try:
        os.rename(jroot, held)
    except OSError as e:
        raise DriveError(f"refusing to delete {real}: moving it into the trash failed "
                         f"({e.strerror or e}); nothing was deleted") from None
    # And once more from the trash, where nothing that writes by path reaches it.
    try:
        _same_as_sealed(_scan(held), seal, real)
    except DriveError as e:
        try:
            os.rename(held, jroot)
            where = f"it is back at {jroot}, untouched"
        except OSError:
            where = f"it is kept at {held}, which clean_trash leaves alone; move it back"
        raise DriveError(f"{e}; {where}") from None
    try:
        os.rename(held, gone)
    except OSError as e:
        raise DriveError(f"the job is safe on the remote and unchanged, but marking it "
                         f"for deletion failed ({e.strerror or e}); it is at {held}, which "
                         "clean_trash leaves alone: delete it by hand") from None
    try:
        shutil.rmtree(gone)
    except OSError as e:
        raise DriveError(f"the job is safe on the remote and was moved to {gone}, but "
                         f"deleting it there failed ({e.strerror or e}); clean_trash "
                         "removes it") from e


def _same_as_sealed(now: dict, seal: _Seal, real: str) -> None:
    if _fingerprint(now) != seal.fingerprint:
        then = {t[0]: tuple(t[1:]) for t in seal.fingerprint}
        raise DriveError(f"refusing to delete {real}: it changed after it was verified "
                         f"({_diff(then, now)}); upload it again")


def _unlock(path: str, st) -> None:
    """Clear Finder's lock (and append-only) on one entry."""
    flags = getattr(st, "st_flags", 0)
    locked = flags & (stat.UF_IMMUTABLE | stat.UF_APPEND)
    if locked and hasattr(os, "chflags"):
        os.chflags(path, flags & ~locked, follow_symlinks=False)


def _unlock_tree(top: str) -> None:
    """Give the owner write and search rights on every folder under top, and clear
    locks, so a leftover with a read-only folder or a locked file can go."""
    pending = [top]
    while pending:
        path = pending.pop()
        try:
            st = os.lstat(path)
            _unlock(path, st)
            if stat.S_ISDIR(st.st_mode):
                os.chmod(path, stat.S_IMODE(st.st_mode) | stat.S_IRWXU)
                with os.scandir(path) as it:
                    pending.extend(entry.path for entry in it)
        except OSError:
            continue


def clean_trash(trash_dir) -> "list[str]":
    """Remove what an interrupted discard left in `trash_dir`; return the names removed.

    Only folders named `<job>.verified-<id>` go: discard_local gives a job that name
    once its last walk matched a verified upload. Everything else is left alone: a
    `.unconfirmed-` job (moved, never confirmed; a person decides), a file someone
    put there, a whole jobs folder passed here by mistake. A missing trash is an
    empty one. Links are never followed. Raises DriveError naming whatever could
    not be removed.
    """
    troot = os.path.abspath(os.fspath(trash_dir))
    if not os.path.lexists(troot):
        return []
    if os.path.islink(troot) or not os.path.isdir(troot):
        raise DriveError(f"refusing to empty {troot}: it is not a real folder")
    removed, failed = [], []
    for name in sorted(os.listdir(troot)):
        path = os.path.join(troot, name)
        if not _TRASHED.fullmatch(name) or not _is_real_dir(path):
            continue
        try:
            try:
                shutil.rmtree(path)
            except OSError:
                _unlock_tree(path)
                shutil.rmtree(path)
            removed.append(name)
        except OSError as e:
            failed.append(f"{name} ({e.strerror or e})")
    if failed:
        raise DriveError(f"could not empty the trash {troot}: {', '.join(failed)}"
                         + (f"; removed {', '.join(removed)}" if removed else ""))
    return removed


# ---------------------------------------------------------------- restore

def restore(root, name, dest_parent, stream=None) -> Verdict:
    """Bring `root`/`name` back to `dest_parent`/`name`, verified, or say why not.

    Refuses if `dest_parent`/`name` exists. Downloads into
    `dest_parent`/.incoming-restore-<name> (a dot-folder, so it never reads as a
    job), checks that every remote file is there and equal and that nothing else
    is (by rclone's check, and by the remote's listing held against checksums
    computed here), and only then renames it into place. On failure the partial
    folder stays, the reasons say where, and a second call resumes into it. Never
    raises.
    """
    say = _guarded(stream)
    report = {"name": name, "root": root, "src": None, "path": None}
    incoming = None
    try:
        drive.check_name(name)
        src = drive.join(root, name)
        report["src"] = src
        parent = os.path.abspath(os.fspath(dest_parent))
        if not os.path.isdir(parent):
            raise DriveError(f"{parent} is not a folder")
        final = os.path.join(parent, name)
        report["path"] = final
        if os.path.lexists(final):
            raise DriveError(f"{final} already exists; restore never writes over a folder")
        incoming = os.path.join(parent, INCOMING_PREFIX + name)
        if os.path.lexists(incoming) and (os.path.islink(incoming)
                                          or not os.path.isdir(incoming)):
            raise DriveError(f"{incoming} is in the way and is not a folder")

        drive.rclone()
        same = [f for f in drive.list_folders(root) if _nfc(f["name"]) == _nfc(name)]
        if not same:
            raise DriveError(f"{name!r} is not on the remote {root}")
        if len(same) > 1:
            raise DriveError(f"the remote holds {len(same)} folders named {name!r}; "
                             "restore cannot tell which one is the job")
        algo = _algorithm(drive.features(root)["hashes"], root)

        say(f"restore: copying {src} into {incoming}")
        tail = deque(maxlen=8)
        code = drive.copy_down(src, incoming, stream=_tee(say, tail))
        report["copy_exit"] = code
        reasons = []
        if code != 0:
            reasons.append(f"rclone copy exited {code}: {' | '.join(tail) or '(no output)'}")
        if os.path.isdir(incoming):
            say("restore: comparing checksums")
            chk = drive.check_down(src, incoming, stream=_tee(say, None))
            report["check"] = _summary(chk)
            local = _scan(incoming)
            report["files"] = len(local)
            reasons += _check_reasons(chk, frozenset(local), "in the download")
            digests = _digests(incoming, local, algo)
            try:
                listing = drive.list_files(src, algo)
            except DriveError as e:
                reasons.append(f"the remote's own listing of {src} failed: {e}")
            else:
                reasons += _listing_reasons(listing, local, digests, algo, exact=True)
        else:
            reasons.append("nothing was downloaded")
        if os.path.lexists(final):
            reasons.append(f"{final} appeared while restoring")
        if reasons:
            if os.path.lexists(incoming):
                reasons.append(f"the partial download is left at {incoming}")
            return Verdict(False, reasons, None, report)
        os.rename(incoming, final)
        url = drive.folder_url(same[0])
        report["url"] = url
        say(f"restore: verified, {report['files']} files in {final}")
        return Verdict(True, [], url, report)
    except Exception as e:
        reasons = [_reason(e)]
        if incoming and os.path.lexists(incoming):
            reasons.append(f"the partial download is left at {incoming}")
        return Verdict(False, reasons, None, report)
