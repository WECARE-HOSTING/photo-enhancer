#!/usr/bin/env python3
"""Tests for drive.py and the core of deliver.py, on throwaway local remotes.

No network and no Google Drive. Every remote is a local folder: reached by its
path, or by `pe-local:`, an alias remote in a private rclone.conf written here,
which is rclone's local backend behind a "name:" spec. Misbehaviour comes from a
fake rclone written below, which logs each call and then answers from a plan or
runs the real rclone, misbehaving around it on cue. The owner's rclone config is
never read: RCLONE_CONFIG points at the private one for the whole run.

Prints one line per case, "ok <name>" or "FAIL <name>: why", and exits 0 only if
every case passed.

    ./_config/.venv/bin/python pipeline/3_delivery/test_delivery.py [--keep]

--keep leaves the sandbox on disk and says where. Neither `./pe check` nor
`./pe selftest` runs this: it takes half a minute and exercises rclone itself.
Run it after any change to drive.py or to the core of deliver.py.
"""

import sys

sys.dont_write_bytecode = True

import contextlib  # noqa: E402
import dataclasses  # noqa: E402
import errno  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402
import shutil  # noqa: E402
import stat  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
import unicodedata  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "shared"))
sys.path.insert(0, HERE)

# The core is driven with explicit paths and needs no data root; an exported
# PE_FAKE with no sandbox behind it would stop `paths` at import.
for _key in ("PE_ROOT", "PE_FAKE"):
    os.environ.pop(_key, None)

import deliver as core  # noqa: E402
import drive  # noqa: E402
from drive import DriveError  # noqa: E402

REAL_RCLONE = shutil.which("rclone") or "/opt/homebrew/bin/rclone"
JOB = "Job_0042_Casa @ Praia & Mar #1 'Beira'"

BASE = ""          # the sandbox, set in main()
ALIAS_TARGET = ""  # the folder behind `pe-local:`
FAKE_WRAPPER = ""  # the fake rclone's executable

FAKE_RCLONE = r'''
"""Stand-in for rclone in the delivery tests: logs the call, then answers from the
plan or runs the real rclone and misbehaves around it on cue."""
import json, os, subprocess, sys, time

def main():
    argv = sys.argv[1:]
    log = os.environ.get("FAKE_RCLONE_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"argv": argv, "env": sorted(
                k for k in os.environ if k.startswith("RCLONE_"))}) + "\n")
    plan_path = os.environ.get("FAKE_RCLONE_PLAN")
    plan, state = {}, {}
    if plan_path:
        with open(plan_path, encoding="utf-8") as fh:
            plan = json.load(fh)
        if os.path.exists(plan_path + ".state"):
            with open(plan_path + ".state", encoding="utf-8") as fh:
                state = json.load(fh)
    sub = argv[0] if argv else ""
    n = state.get(sub, 0)
    state[sub] = n + 1
    if plan_path:
        with open(plan_path + ".state", "w", encoding="utf-8") as fh:
            json.dump(state, fh)
    rule = plan.get(sub, {})
    if isinstance(rule, list):
        rule = rule[min(n, len(rule) - 1)] if rule else {}
    for act in rule.get("before", []):
        target = os.path.join(argv[2], *act["path"].split("/"))
        if act["do"] == "corrupt":
            with open(target, "r+b") as fh:
                first = fh.read(1)
                fh.seek(0)
                fh.write(bytes([first[0] ^ 0xFF]))
        elif act["do"] == "delete":
            os.remove(target)
    if rule.get("sleep"):
        time.sleep(rule["sleep"])
    for _ in range(rule.get("ticks", 0)):
        sys.stderr.write("tick\n")
        sys.stderr.flush()
        time.sleep(0.2)
    if rule.get("report_all_equal"):
        # A check that lies: "=" for every file of the source, whatever the remote holds.
        src, path = argv[1], argv[argv.index("--combined") + 1]
        found = [os.path.relpath(os.path.join(d, f), src).replace(os.sep, "/")
                 for d, _, fs in os.walk(src) for f in fs]
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("".join("= " + p + "\n" for p in found))
        return rule.get("exit", 0)
    if rule.get("respond"):
        sys.stdout.write(rule.get("stdout", ""))
        sys.stderr.write(rule.get("stderr", ""))
        return rule.get("exit", 0)
    code = subprocess.run([os.environ["FAKE_RCLONE_REAL"]] + argv).returncode
    if "--combined" in argv and (rule.get("drop_lines") or rule.get("add_lines")):
        path = argv[argv.index("--combined") + 1]
        with open(path, encoding="utf-8") as fh:
            lines = [l for l in fh.read().split("\n") if l]
        lines = [l for l in lines if l not in rule.get("drop_lines", [])]
        lines += rule.get("add_lines", [])
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("".join(l + "\n" for l in lines))
    sys.stderr.write(rule.get("stderr_append", ""))
    sys.stderr.flush()
    return rule.get("exit_override", code)

sys.exit(main())
'''


# ---------------------------------------------------------------- helpers

def expect(cond, msg):
    if not cond:
        raise AssertionError(msg)


@contextlib.contextmanager
def raises(exc_type, contains=None):
    try:
        yield
    except exc_type as e:
        if contains is not None and contains not in str(e):
            raise AssertionError(f"{exc_type.__name__} raised without {contains!r}: {e}")
    else:
        raise AssertionError(f"{exc_type.__name__} was not raised")


@contextlib.contextmanager
def env(**changes):
    old = {key: os.environ.get(key) for key in changes}
    try:
        for key, value in changes.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        yield
    finally:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def nfc(text):
    return unicodedata.normalize("NFC", text)


def write_tree(root, tree):
    """tree: {relative path: bytes, or None for an empty folder}."""
    os.makedirs(root, exist_ok=True)
    for rel, data in tree.items():
        path = os.path.join(root, *rel.split("/"))
        if data is None:
            os.makedirs(path, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)


def read_tree(root):
    """{NFC relative path: bytes} of every regular file; a link anywhere is a failure."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in dirnames + filenames:
            path = os.path.join(dirpath, name)
            expect(not os.path.islink(path), f"unexpected link {path}")
        for name in filenames:
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            with open(path, "rb") as fh:
                out[nfc(rel)] = fh.read()
    return out


def files_of(tree):
    return {nfc(k): v for k, v in tree.items() if v is not None}


def force_rmtree(path):
    """Delete a test folder, read-only subfolders and all."""
    pending = [path]
    while pending:
        p = pending.pop()
        try:
            st = os.lstat(p)
        except OSError:
            continue
        if stat.S_ISDIR(st.st_mode):
            os.chmod(p, 0o700)
            pending.extend(os.path.join(p, n) for n in os.listdir(p))
    if os.path.lexists(path):
        shutil.rmtree(path)


def small_tree():
    return {
        "0_selection/source/IMG_0001.CR3": b"raw one " * 100,
        "0_selection/source/IMG_0002.CR3": b"raw two " * 100,
        "0_selection/rooms.md": b"| Room |\n",
        "1_edit/LIVING_01_0001.jpg": b"jpeg one " * 50,
        "1_edit/LIVING_01_0001_edit.jpg": b"edit one " * 50,
        "3_delivery/LIVING_01_0001_final.jpg": b"final one " * 50,
        "job.md": b"# Job_0042\n",
    }


class Box:
    """One case's corner of the sandbox: a jobs folder, a trash and a remote folder."""

    def __init__(self, name):
        self.root = os.path.join(BASE, name)
        self.jobs = os.path.join(self.root, "jobs")
        self.trash = os.path.join(self.jobs, ".trash")
        self.remote = os.path.join(self.root, "remote @ drive")
        os.makedirs(self.jobs)
        os.makedirs(self.remote)

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def job(self, tree, name=JOB):
        path = os.path.join(self.jobs, name)
        write_tree(path, tree)
        return path


class Fake:
    def __init__(self, box, plan):
        self.dir = tempfile.mkdtemp(prefix="fake-", dir=box.root)
        self.plan = os.path.join(self.dir, "plan.json")
        self.log = os.path.join(self.dir, "calls.jsonl")
        with open(self.plan, "w", encoding="utf-8") as fh:
            json.dump(plan, fh)

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def subcommands(self):
        return [call["argv"][0] for call in self.calls()]


@contextlib.contextmanager
def fake(box, plan=None):
    f = Fake(box, plan or {})
    with env(PE_RCLONE=FAKE_WRAPPER, FAKE_RCLONE_PLAN=f.plan, FAKE_RCLONE_LOG=f.log,
             FAKE_RCLONE_REAL=REAL_RCLONE):
        yield f


def refused(box, job, verdict, want, tree):
    """A verdict that must fail: the reason is given, nothing local is gone, no delete."""
    expect(not verdict.ok, "the verdict passed")
    expect(any(want in r for r in verdict.reasons),
           f"no reason mentions {want!r}: {verdict.reasons}")
    expect(verdict.token is None, "a failed verdict carries a seal")
    expect(read_tree(job) == files_of(tree), "the local job changed")
    with raises(DriveError):
        core.discard_local(job, box.trash, verdict)
    expect(os.path.isdir(job), "the job was deleted")


def trash_left(box):
    return sorted(os.listdir(box.trash)) if os.path.isdir(box.trash) else []


CASES = []


def case(fn):
    CASES.append(fn)
    return fn


# ---------------------------------------------------------------- drive.py, no transfers

@case
def names_and_roots(box):
    n = "Job_0042_x"
    expect(drive.join("pe-drive:", n) == "pe-drive:Job_0042_x", "remote root")
    expect(drive.join("pe-drive:sub/dir", n) == "pe-drive:sub/dir/Job_0042_x", "remote path")
    expect(drive.join("pe-drive:sub/", n) == "pe-drive:sub/Job_0042_x", "remote path /")
    expect(drive.join("/abs/remote dir", n) == "/abs/remote dir/Job_0042_x", "local")
    expect(drive.join("/abs/dir/", n) == "/abs/dir/Job_0042_x", "local /")
    weird = "Job_0042_Café @ & # 'q' \"dq\" (1)"
    expect(drive.join("pe-drive:", weird) == "pe-drive:" + weird, "special characters")
    expect(drive.join("pe drive:", n) == "pe drive:" + n, "space inside a remote name")
    expect(drive.is_local("/x") and not drive.is_local("pe-drive:")
           and not drive.is_local("pe-drive:/x"), "is_local")
    for bad in ["", "-rf", "--dry-run", "Job_1_a\nb", "a/b", ".", "..", " lead", "trail ",
                "x␊y", "x‛y", "tab\there", "x" * 256, None, 42]:
        with raises(DriveError):
            drive.join("pe-drive:", bad)
    for bad_root in ["", "relative/dir", "-x:", " x:", "x :", "pe drive", "a\nb:", ":memory:",
                     None]:
        with raises(DriveError):
            drive.join(bad_root, n)
    with env(DRIVE_REMOTE=None), raises(DriveError, "_config/.env"):
        drive.remote_root()
    with env(DRIVE_REMOTE="   "), raises(DriveError, "DRIVE_REMOTE"):
        drive.remote_root()
    with env(DRIVE_REMOTE="relative/dir"), raises(DriveError):
        drive.remote_root()
    with env(DRIVE_REMOTE="pe-drive:"):
        expect(drive.remote_root() == "pe-drive:", "remote spec")
    with env(DRIVE_REMOTE=" /abs/dir "):
        expect(drive.remote_root() == "/abs/dir", "local root, trimmed")
    good = "1X2-jGl9W5tzfke68eVIv8imVMxPkQoU6"
    expect(drive.folder_url({"name": n, "id": good})
           == "https://drive.google.com/drive/folders/" + good, "folder url")
    expect(drive.folder_url(good) == "https://drive.google.com/drive/folders/" + good, "id")
    for no in [{"name": n, "id": None}, None, "", "bad/id", "a b"]:
        expect(drive.folder_url(no) is None, f"url for {no!r}")


@case
def run_refuses_what_is_not_allowed(box):
    forbidden = [
        ["delete", "x:"], ["purge", "x:"], ["move", "/a", "/b"], ["moveto", "/a", "/b"],
        ["sync", "/a", "/b"], ["link", "x:"], ["rmdir", "x:"], ["rmdirs", "x:"],
        ["dedupe", "x:"], ["cleanup", "x:"], ["config"], ["backend", "drop", "x:"],
        ["copy", "/a", "/b", "--size-only"], ["copy", "/a", "/b", "-L"],
        ["copy", "/a", "/b", "--copy-links"], ["copy", "/a", "/b", "--exclude=*.CR3"],
        ["copy", "/a", "/b", "--exclude", "*.CR3"], ["check", "/a", "/b", "--ignore-checksum"],
        ["copy", "/a", "/b", "--ignore-existing"], ["copy", "/a", "/b", "--max-age", "1d"],
        ["copy", "/a", "/b", "--filter", "- x"], ["copy", "/a", "/b", "--include", "*.jpg"],
        ["copy", "/a", "/b", "-vL"], ["copy", "/a", "/b", "--transfers", "--size-only"],
        ["copy", "/a", "/b", "--transfers"], ["check", "/a", "/b", "--one-way=yes"],
        ["copy", "/a", "/b", "--dry-run"], "copy /a /b", [], [3],
    ]
    with fake(box) as f:
        for args in forbidden:
            with raises(DriveError):
                drive.run(args)
        expect(f.calls() == [], f"rclone was invoked: {f.calls()}")


@case
def environment_flags_never_reach_rclone(box):
    keep = {"RCLONE_CONFIG_PETEST_TYPE": "local", "RCLONE_PASSWORD_COMMAND": "true"}
    drop = {"RCLONE_SIZE_ONLY": "true", "RCLONE_EXCLUDE": "*.CR3", "RCLONE_DRY_RUN": "true",
            "RCLONE_LOCAL_COPY_LINKS": "true", "RCLONE_IGNORE_CHECKSUM": "true"}
    with env(**keep, **drop), fake(box) as f:
        drive.list_folders(box.remote)
        seen = set(f.calls()[0]["env"])
    expect(not seen & set(drop), f"flag variables reached rclone: {seen & set(drop)}")
    expect({"RCLONE_CONFIG", *keep} <= seen, f"config variables were dropped: {seen}")


@case
def size_only_in_environment_cannot_weaken_check(box):
    # Seen with rclone v1.74.4: RCLONE_SIZE_ONLY=true makes `check` report a
    # same-size corrupted file as "=" and exit 0. drive.py must strip it.
    tree = small_tree()
    job = box.job(tree)
    plan = {"check": {"before": [{"do": "corrupt", "path": "job.md"}]}}
    with env(RCLONE_SIZE_ONLY="true", RCLONE_IGNORE_CHECKSUM="true"), fake(box, plan):
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "differ", tree)
    expect(v.report["check"]["differ"] == ["job.md"], f"differ: {v.report['check']}")


@case
def listing_space_and_checksums(box):
    expect(drive.list_folders(box.remote) == [], "an empty remote is an empty list")
    write_tree(box.remote, {"Job_0001_a": None, "Job_0002_b c": None, "loose file.txt": b"x"})
    got = sorted(drive.list_folders(box.remote), key=lambda f: f["name"])
    expect(got == [{"name": "Job_0001_a", "id": None}, {"name": "Job_0002_b c", "id": None}],
           f"listing: {got}")
    free = drive.free_bytes(box.remote)
    expect(isinstance(free, int) and free > 0, f"free: {free!r}")
    expect("md5" in drive.hash_types(box.remote), "a local remote has md5")
    with raises(DriveError, "could not list"):
        drive.list_folders(box.path("no such folder"))
    unsupported = {"respond": True, "exit": 1,
                   "stderr": "NOTICE: Failed to about: Memory root '' doesn't support about\n"}
    with fake(box, {"about": unsupported}):
        expect(drive.free_bytes(box.remote) is None, "about unsupported -> None")
    with fake(box, {"about": {"respond": True, "stdout": '{"total": 5, "used": 1}'}}):
        expect(drive.free_bytes(box.remote) is None, "no 'free' -> None")
    with fake(box, {"about": {"respond": True, "exit": 1, "stderr": "ERROR: boom\n"}}):
        with raises(DriveError, "free space"):
            drive.free_bytes(box.remote)
    with fake(box, {"lsjson": {"respond": True, "stdout": "this is not json"}}):
        with raises(DriveError, "not JSON"):
            drive.list_folders(box.remote)
    with fake(box, {"lsjson": {"respond": True, "stdout": "[", "exit": 3,
                               "stderr": "ERROR : error listing: directory not found\n"}}):
        with raises(DriveError, "exit 3"):
            drive.list_folders(box.remote)
    entry = [{"Path": "Job_0003_x", "Name": "Job_0003_x", "IsDir": True, "ID": "1AbC_d-9"}]
    with fake(box, {"lsjson": {"respond": True, "stdout": json.dumps(entry)}}):
        got = drive.list_folders(box.remote)
        expect(got == [{"name": "Job_0003_x", "id": "1AbC_d-9"}], f"drive-like listing: {got}")
        expect(drive.folder_url(got[0]) == "https://drive.google.com/drive/folders/1AbC_d-9",
               "url from listing")
    with fake(box, {"lsjson": {"respond": True, "stdout": '[{"Name": "f", "IsDir": false}]'}}):
        with raises(DriveError, "unexpected entry"):
            drive.list_folders(box.remote)
    with fake(box, {"backend": {"respond": True, "stdout": '{"Name": "crypt", "Hashes": []}'}}):
        expect(drive.hash_types(box.remote) == [], "no hashes")


@case
def run_streams_lines_and_honours_timeout(box):
    lines = []
    res = drive.run(["lsjson", box.remote, "--dirs-only"], stream=lines.append)
    expect(res.returncode == 0 and res.stdout.split() == ["[", "]"], f"lsjson: {res}")
    expect(lines == ["[", "]"], f"streamed lines: {lines}")

    def boom(line):
        raise RuntimeError("console closed")
    res = drive.run(["lsjson", box.remote, "--dirs-only"], stream=boom)
    expect(res.returncode == 0 and "[" in res.stdout, "output kept after the stream died")
    with fake(box, {"lsjson": {"respond": True, "sleep": 5}}):
        with raises(DriveError, "stopped after"):
            drive.run(["lsjson", box.remote, "--dirs-only"], timeout=0.5)


@case
def check_report_sigils(box):
    src, dst = box.path("src"), box.path("dst")
    write_tree(src, {"same.txt": b"same", "differ.txt": b"aaaa", "missing.txt": b"m",
                     "sub dir/x @ y.txt": b"xy"})
    write_tree(dst, {"same.txt": b"same", "differ.txt": b"bbbb", "extra.txt": b"e",
                     "sub dir/x @ y.txt": b"xy"})
    chk = drive.check(src, dst)
    expect(chk["code"] != 0, "differences must make check exit non-zero")
    expect(chk["matched"] == {"same.txt", "sub dir/x @ y.txt"}, f"matched {chk['matched']}")
    expect(chk["differ"] == {"differ.txt"}, f"differ {chk['differ']}")
    expect(chk["missing"] == {"missing.txt"}, f"missing {chk['missing']}")
    expect("+ missing.txt" in chk["raw"].split("\n"), "rclone marks missing-on-dest with +")
    expect(chk["extra"] == set() and chk["errors"] == set(), "one-way: no extras, no errors")
    expect(chk["unhashed"] == 0, "md5 was compared")
    parsed = drive.parse_combined("= a\n* b\n+ c\n- d\n! e\ngarbage\n= sp ace/f g\n\n")
    expect(parsed["matched"] == {"a", "sp ace/f g"} and parsed["differ"] == {"b"}
           and parsed["missing"] == {"c"} and parsed["extra"] == {"d"}, f"parsed {parsed}")
    expect("e" in parsed["errors"] and len(parsed["errors"]) == 2, f"errors {parsed['errors']}")


# ---------------------------------------------------------------- the whole delivery

@case
def happy_path(box):
    nfd = unicodedata.normalize("NFD", "Pão de Açúcar.jpg")
    nfc_name = unicodedata.normalize("NFC", "Coração.jpg")
    tree = {
        "0_selection/source/IMG_0001.CR3": random.Random(42).randbytes(20 * 1024 * 1024 + 7),
        "0_selection/source/sub folder @ 2/IMG_0002.jpg": b"jpeg" * 1000,
        "1_edit/" + nfd: b"nfd bytes",
        "1_edit/" + nfc_name: b"nfc bytes",
        "1_edit/empty.bin": b"",
        "1_edit/nested/deeper/still deeper/z & y #.txt": b"z",
        "2_watermark/watermark.md": b"| Photo |\n",
        "3_delivery/LIVING_01_0001_final.jpg": b"final" * 2000,
        "job.md": b"# Job_0042\n",
        "empty folder": None,
        "1_edit/empty inside": None,
    }
    regenerable = {"0_selection/proxies/IMG_0001.jpg": b"proxy", "1_edit/review.html": b"<p>",
                   "1_edit/gate.txt": b"x", ".DS_Store": b"ds", "2_watermark/Open.command": b"#!"}
    job = box.job({**tree, **regenerable})
    names = os.listdir(os.path.join(job, "1_edit"))
    expect(nfd in names and nfc_name in names, "both accent forms are on disk as written")
    lines = []
    v = core.upload_and_verify(job, box.remote, JOB, 42, stream=lines.append)
    expect(v.ok, f"verdict failed: {v.reasons}")
    expect(v.url is None, "a local remote has no folder id")
    expect(v.report["files"] == len(files_of(tree)), f"report: {v.report}")
    expect(v.report["pruned"] == sorted(["0_selection/proxies/", "1_edit/review.html",
                                         "1_edit/gate.txt", ".DS_Store",
                                         "2_watermark/Open.command"]), f"{v.report['pruned']}")
    expect(any("Copied" in line for line in lines), "rclone's own lines reached the stream")
    expect(lines[-1].startswith("delivery: verified"), f"last line: {lines[-1]!r}")
    core.discard_local(job, box.trash, v)
    expect(not os.path.lexists(job), "the local job is gone")
    expect(os.listdir(box.trash) == [], "nothing left in the trash")
    remote = os.path.join(box.remote, JOB)
    expect(read_tree(remote) == files_of(tree), "the remote is the job, byte for byte")
    # Observed rclone behaviour, pinned: the NFD name keeps its form, and empty
    # folders are not copied (so a restore never brings them back).
    expect(nfd in os.listdir(os.path.join(remote, "1_edit")), "NFD kept on the remote")
    expect(not os.path.exists(os.path.join(remote, "empty folder")), "empty folders not copied")


@case
def remote_spec_roots(box):
    sub = "remote_spec_roots/sub dir"
    os.makedirs(os.path.join(ALIAS_TARGET, *sub.split("/")))
    name = "Job_0043_Spec @ Root"
    job = box.job(small_tree(), name=name)
    v = core.upload_and_verify(job, f"pe-local:{sub}", name, 43)
    expect(v.ok, f"verdict failed: {v.reasons}")
    expect(v.report["dest"] == f"pe-local:{sub}/{name}", f"dest {v.report['dest']}")
    expect(read_tree(os.path.join(ALIAS_TARGET, *sub.split("/"), name))
           == files_of(small_tree()), "remote content")
    core.discard_local(job, box.trash, v)
    expect(not os.path.lexists(job), "discarded")
    bare = "Job_0044_Bare"
    job2 = box.job(small_tree(), name=bare)
    v2 = core.upload_and_verify(job2, "pe-local:", bare, 44)
    expect(v2.ok, f"verdict failed: {v2.reasons}")
    expect(v2.report["dest"] == "pe-local:" + bare, f"dest {v2.report['dest']}")
    expect(read_tree(os.path.join(ALIAS_TARGET, bare)) == files_of(small_tree()), "content")


@case
def command_lines_are_exactly_the_spec(box):
    job = box.job(small_tree())
    with fake(box) as f:
        v = core.upload_and_verify(job, box.remote, JOB, 42)
        calls = [c["argv"] for c in f.calls()]
    expect(v.ok, f"verdict failed: {v.reasons}")
    dest = os.path.join(box.remote, JOB)
    expect([c[0] for c in calls]
           == ["lsjson", "backend", "about", "copy", "check", "lsjson", "lsjson"],
           f"calls: {[c[0] for c in calls]}")
    expect(calls[0] == ["lsjson", box.remote, "--dirs-only"], f"lsjson: {calls[0]}")
    expect(calls[1] == ["backend", "features", box.remote], f"features: {calls[1]}")
    expect(calls[2] == ["about", box.remote, "--json"], f"about: {calls[2]}")
    expect(calls[3] == ["copy", job, dest, "--transfers", "4", "--stats", "15s",
                        "--stats-one-line", "-v"], f"copy: {calls[3]}")
    # The spec's check, plus display flags that only make it print while it works.
    expect(calls[4][:5] == ["check", job, dest, "--one-way", "--combined"]
           and calls[4][6:] == ["--stats", "15s", "--stats-one-line", "-v"]
           and len(calls[4]) == 10, f"check: {calls[4]}")
    expect(calls[5] == ["lsjson", dest, "-R", "--files-only", "--hash", "--no-mimetype",
                        "--no-modtime", "--hash-type", "md5"], f"listing: {calls[5]}")
    expect(calls[6] == ["lsjson", box.remote, "--dirs-only"], f"lsjson after: {calls[6]}")


@case
def resume_after_a_partial_upload(box):
    tree = {f"1_edit/photo_{i:02d}.jpg": f"photo {i} ".encode() * 100 for i in range(10)}
    job = box.job(tree)
    dest = drive.join(box.remote, JOB)
    expect(drive.copy_up(job, dest) == 0, "first copy")
    for name in sorted(os.listdir(os.path.join(dest, "1_edit")))[::2]:
        os.remove(os.path.join(dest, "1_edit", name))
    v = core.upload_and_verify(job, box.remote, JOB, 42)
    expect(v.ok, f"verdict failed: {v.reasons}")
    expect(v.report["resume"] is True, "a folder with this name was already there")
    expect(read_tree(dest) == files_of(tree), "remote whole again")


@case
def second_upload_is_idempotent(box):
    job = box.job(small_tree())
    v1 = core.upload_and_verify(job, box.remote, JOB, 42)
    v2 = core.upload_and_verify(job, box.remote, JOB, 42)
    expect(v1.ok and v2.ok, f"{v1.reasons} {v2.reasons}")
    expect(v2.report["resume"] is True and v2.report["folders_named"] == 1, f"{v2.report}")
    core.discard_local(job, box.trash, v2)
    expect(not os.path.lexists(job), "discarded")


# ---------------------------------------------------------------- each gate condition alone

@case
def gate_remote_file_corrupted(box):
    tree = small_tree()
    job = box.job(tree)
    plan = {"check": {"before": [{"do": "corrupt", "path": "1_edit/LIVING_01_0001_edit.jpg"}]}}
    with fake(box, plan):
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "files differ on the remote", tree)
    expect(v.report["check"]["differ"] == ["1_edit/LIVING_01_0001_edit.jpg"], f"{v.report}")


@case
def gate_remote_file_missing(box):
    tree = small_tree()
    job = box.job(tree)
    with fake(box, {"check": {"before": [{"do": "delete", "path": "job.md"}]}}):
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "missing on the remote", tree)


@case
def gate_report_confirms_fewer_files(box):
    tree = small_tree()
    job = box.job(tree)
    with fake(box, {"check": {"drop_lines": ["= job.md"]}}):
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "not confirmed: 'job.md'", tree)


@case
def gate_report_confirms_a_file_never_walked(box):
    tree = small_tree()
    job = box.job(tree)
    with fake(box, {"check": {"add_lines": ["= ghost.jpg"]}}):
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "confirmed but never walked: 'ghost.jpg'", tree)


@case
def gate_remote_without_checksums(box):
    tree = small_tree()
    job = box.job(tree)
    plan = {"backend": {"respond": True, "stdout": '{"Name": "crypt", "Hashes": []}'}}
    with fake(box, plan) as f:
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "reports no checksums", tree)
    expect("copy" not in f.subcommands(), "copied to a remote that cannot prove anything")


@case
def gate_check_compared_sizes_only(box):
    # What rclone v1.74.4 prints, exit 0 and every file "=", against a remote with
    # no hash in common (seen with a crypt remote).
    tree = small_tree()
    job = box.job(tree)
    log = ("2026/11/29 08:21:38 ERROR : No common hash found - not using a hash for checks\n"
           "2026/11/29 08:21:38 NOTICE: Encrypted drive 'x': 7 hashes could not be checked\n")
    with fake(box, {"check": {"stderr_append": log}}):
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "by size alone", tree)


@case
def gate_symlink_in_job(box):
    tree = small_tree()
    job = box.job(tree)
    outside = box.path("outside.jpg")
    write_tree(box.root, {"outside.jpg": b"not in the job"})
    os.symlink(outside, os.path.join(job, "1_edit", "link.jpg"))
    with fake(box) as f:
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    expect(not v.ok and any("symbolic link" in r for r in v.reasons), f"{v.reasons}")
    expect("copy" not in f.subcommands(), "copied a job holding a link")
    expect(os.path.islink(os.path.join(job, "1_edit", "link.jpg")), "the link was removed")
    expect(not os.path.exists(os.path.join(box.remote, JOB)), "something reached the remote")


@case
def gate_zero_files(box):
    job = box.job({"0_selection": None, "1_edit/empty": None, "1_edit/review.html": b"<p>"})
    v = core.upload_and_verify(job, box.remote, JOB, 42)
    expect(not v.ok and any("holds no files" in r for r in v.reasons), f"{v.reasons}")
    expect(os.path.isdir(os.path.join(job, "1_edit", "empty")), "folders kept")
    expect(os.listdir(box.remote) == [], "the remote was touched")


@case
def gate_fifo_in_job(box):
    tree = small_tree()
    job = box.job(tree)
    os.mkfifo(os.path.join(job, "1_edit", "pipe"))
    v = core.upload_and_verify(job, box.remote, JOB, 42)
    expect(not v.ok and any("named pipe" in r for r in v.reasons), f"{v.reasons}")
    expect(os.listdir(box.remote) == [], "the remote was touched")


@case
def gate_unreadable_folder(box):
    tree = small_tree()
    job = box.job(tree)
    locked = os.path.join(job, "1_edit", "locked")
    write_tree(locked, {"x.jpg": b"x"})
    os.chmod(locked, 0)
    try:
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    finally:
        os.chmod(locked, 0o755)
    expect(not v.ok and any("cannot read the folder" in r for r in v.reasons), f"{v.reasons}")
    expect(os.listdir(box.remote) == [], "the remote was touched")


@case
def gate_name_rclone_cannot_report(box):
    # rclone v1.74.4 prints a newline in a name as U+240A in its report, so the
    # walk refuses the name instead of failing the comparison later.
    for i, bad in enumerate(["a\nb.jpg", "Icon\r", "lit␊name.jpg", "q‛x.jpg"]):
        name = f"Job_00{80 + i}_bad"
        job = box.job({**small_tree(), "1_edit/" + bad: b"x"}, name=name)
        v = core.upload_and_verify(job, box.remote, name, 80 + i)
        expect(not v.ok and any("cannot carry verbatim" in r for r in v.reasons),
               f"{bad!r}: {v.reasons}")
    expect(os.listdir(box.remote) == [], "the remote was touched")


@case
def nfc_collision_refused(box):
    one = unicodedata.normalize("NFD", "1_edit/Café.jpg")
    two = unicodedata.normalize("NFC", "1_edit/Café.jpg")
    with raises(DriveError, "same name once accents"):
        core._refuse_nfc_collisions({one, two})
    core._refuse_nfc_collisions({"1_edit/Café.jpg", "1_edit/Cafe.jpg"})
    job = box.job({"job.md": b"x", one: b"first"})
    with open(os.path.join(job, *two.split("/")), "wb") as fh:
        fh.write(b"second")
    on_disk = os.listdir(os.path.join(job, "1_edit"))
    if len(on_disk) == 2:          # a disk that keeps both spellings
        with raises(DriveError, "same name once accents"):
            core.walk(job)
    else:                          # APFS: one name, one file, whichever spelling wrote it
        expect(len(core.walk(job)) == 2, f"walk: {core.walk(job)}")
    # APFS cannot hold the collision, so prove the walk hands every path it found
    # to the check above.
    seen = []
    real = core._refuse_nfc_collisions
    core._refuse_nfc_collisions = lambda paths: (seen.append(set(paths)), real(paths))
    try:
        walked = core.walk(job)
    finally:
        core._refuse_nfc_collisions = real
    expect(seen == [walked], f"walk did not check its paths for collisions: {seen}")


@case
def gate_duplicate_name_on_remote_before(box):
    tree = {**small_tree(), "1_edit/review.html": b"<p>"}
    job = box.job(tree)
    twins = [{"Path": JOB, "Name": JOB, "IsDir": True, "ID": "a1"},
             {"Path": JOB, "Name": JOB, "IsDir": True, "ID": "b2"}]
    with fake(box, {"lsjson": {"respond": True, "stdout": json.dumps(twins)}}) as f:
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "already holds 2 folders", tree)
    expect("copy" not in f.subcommands(), "copied anyway")


@case
def gate_duplicate_name_on_remote_after(box):
    tree = small_tree()
    job = box.job(tree)
    twins = [{"Path": JOB, "Name": JOB, "IsDir": True}, {"Path": JOB, "Name": JOB, "IsDir": True}]
    # lsjson calls: the folders before, the copy's files, the folders after.
    plan = {"lsjson": [{}, {}, {"respond": True, "stdout": json.dumps(twins)}]}
    with fake(box, plan):
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "holds 2 folders named", tree)


@case
def gate_same_job_number_elsewhere(box):
    tree = small_tree()
    job = box.job(tree)
    for other in ["Job_042_Other delivery", "Job_0042"]:
        os.makedirs(os.path.join(box.remote, other))
        v = core.upload_and_verify(job, box.remote, JOB, 42)
        refused(box, job, v, "job number 42 is already on the remote", tree)
        expect(not os.path.exists(os.path.join(box.remote, JOB)), "copied anyway")
        os.rmdir(os.path.join(box.remote, other))
    for harmless in ["Job_00420_x", "Job_0042x", "job_0042_lowercase"]:
        os.makedirs(os.path.join(box.remote, harmless))
    v = core.upload_and_verify(job, box.remote, JOB, 42)
    expect(v.ok, f"other numbers must not block: {v.reasons}")


@case
def gate_free_space_too_small(box):
    tree = {**small_tree(), "1_edit/review.html": b"<p>"}
    job = box.job(tree)
    about = json.dumps({"total": 100, "used": 90, "free": 10})
    with fake(box, {"about": {"respond": True, "stdout": about}}) as f:
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "10 bytes free", tree)
    expect("copy" not in f.subcommands(), "copied anyway")


@case
def gate_free_space_unknown_is_not_a_refusal(box):
    job = box.job(small_tree())
    unsupported = {"respond": True, "exit": 1, "stderr": "Failed to about: doesn't support about\n"}
    with fake(box, {"about": unsupported}):
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    expect(v.ok and v.report["free"] is None, f"{v.reasons} {v.report}")


@case
def gate_rclone_missing(box):
    tree = small_tree()
    job = box.job(tree)
    with env(PE_RCLONE=box.path("no rclone here")):
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "PE_RCLONE", tree)
    empty_bin = box.path("empty bin")
    os.makedirs(empty_bin)
    saved = drive._FALLBACK_RCLONE
    drive._FALLBACK_RCLONE = ()
    try:
        with env(PE_RCLONE=None, PATH=empty_bin):
            v = core.upload_and_verify(job, box.remote, JOB, 42)
    finally:
        drive._FALLBACK_RCLONE = saved
    refused(box, job, v, "brew install rclone", tree)
    expect(os.listdir(box.remote) == [], "the remote was touched")


@case
def gate_copy_exits_non_zero(box):
    # The bytes do arrive; the exit code alone must still refuse.
    tree = small_tree()
    job = box.job(tree)
    with fake(box, {"copy": {"exit_override": 7}}):
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "rclone copy exited 7", tree)


@case
def gate_check_exits_non_zero(box):
    # Every line of the report says "=", but check failed: refuse.
    tree = small_tree()
    job = box.job(tree)
    with fake(box, {"check": {"exit_override": 1}}):
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "rclone check exited 1", tree)


@case
def gate_listing_not_json(box):
    tree = small_tree()
    job = box.job(tree)
    with fake(box, {"lsjson": {"respond": True, "stdout": "<html>login</html>"}}) as f:
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "not JSON", tree)
    expect("copy" not in f.subcommands(), "copied anyway")


@case
def gate_job_changes_during_upload(box):
    tree = small_tree()
    job = box.job(tree)
    added = os.path.join(job, "1_edit", "late.jpg")

    def meddle(line):
        if line.startswith("delivery: comparing") and not os.path.exists(added):
            with open(added, "wb") as fh:
                fh.write(b"arrived during the upload")
    v = core.upload_and_verify(job, box.remote, JOB, 42, stream=meddle)
    expect(not v.ok, "a job that changed during the upload passed")
    expect(any("changed while it was being uploaded" in r for r in v.reasons)
           and any("late.jpg" in r for r in v.reasons), f"{v.reasons}")
    expect(os.path.exists(added), "the late file is still local")


# ---------------------------------------------------------------- discard

@case
def discard_refuses_a_job_changed_after_verify(box):
    changes = {
        "append": lambda job: open(os.path.join(job, "job.md"), "ab").write(b"more"),
        "add": lambda job: open(os.path.join(job, "1_edit", "new.jpg"), "wb").write(b"n"),
        "remove": lambda job: os.remove(os.path.join(job, "0_selection", "rooms.md")),
        "touch": lambda job: os.utime(os.path.join(job, "job.md"), (1, 1)),
        "chmod": lambda job: os.chmod(os.path.join(job, "job.md"), 0o600),
    }
    for i, (what, change) in enumerate(changes.items()):
        name = f"Job_00{50 + i}_{what}"
        job = box.job(small_tree(), name=name)
        v = core.upload_and_verify(job, box.remote, name, 50 + i)
        expect(v.ok, f"{what}: {v.reasons}")
        change(job)
        with raises(DriveError, "changed after it was verified"):
            core.discard_local(job, box.trash, v)
        expect(os.path.isdir(job), f"{what}: the job was deleted")
        expect(trash_left(box) == [], f"{what}: left in the trash: {trash_left(box)}")
    name = "Job_0059_replaced"
    job = box.job(small_tree(), name=name)
    v = core.upload_and_verify(job, box.remote, name, 59)
    expect(v.ok, f"replace: {v.reasons}")
    aside = box.path("aside")
    os.rename(job, aside)
    shutil.copytree(aside, job)
    with raises(DriveError, "replaced since"):
        core.discard_local(job, box.trash, v)
    expect(os.path.isdir(job) and os.path.isdir(aside), "deleted something")


@case
def discard_refuses_forged_and_stale_verdicts(box):
    job_a = box.job(small_tree(), name="Job_0060_A")
    job_b = box.job(small_tree(), name="Job_0061_B")
    v_a = core.upload_and_verify(job_a, box.remote, "Job_0060_A", 60)
    v_b = core.upload_and_verify(job_b, box.remote, "Job_0061_B", 61)
    expect(v_a.ok and v_b.ok, f"{v_a.reasons} {v_b.reasons}")
    for forged in [core.Verdict(True, [], None, {}),
                   core.Verdict(True, [], None, {}, path=v_a.path, files=v_a.files,
                                token="0" * 32)]:
        with raises(DriveError, "not issued"):
            core.discard_local(job_a, box.trash, forged)
    for not_a_verdict in [{"ok": True}, None, True]:
        with raises(DriveError, "not a delivery verdict"):
            core.discard_local(job_a, box.trash, not_a_verdict)
    failed = core.upload_and_verify(job_a, box.remote, "Job_0060_A", 99)
    expect(not failed.ok, "number mismatch passed")
    with raises(DriveError, "not issued"):
        core.discard_local(job_a, box.trash, dataclasses.replace(failed, ok=True))
    with raises(DriveError, "speaks for"):
        core.discard_local(job_b, box.trash, v_a)
    with raises(DriveError, "already used"):
        core.discard_local(job_a, box.trash, v_a)
    core.discard_local(job_b, box.trash, v_b)
    expect(not os.path.lexists(job_b), "B's own verdict did not discard B")
    restored = core.restore(box.remote, "Job_0061_B", box.jobs)
    expect(restored.ok, f"restore: {restored.reasons}")
    with raises(DriveError, "not issued"):
        core.discard_local(job_b, box.trash, restored)
    v_c = core.upload_and_verify(job_a, box.remote, "Job_0060_A", 60)
    expect(v_c.ok, f"{v_c.reasons}")
    with raises(DriveError, "inside the job"):
        core.discard_local(job_a, os.path.join(job_a, ".trash"), v_c)
    expect(not os.path.exists(os.path.join(job_a, ".trash")), "made a trash inside the job")
    v_d = core.upload_and_verify(job_a, box.remote, "Job_0060_A", 60)
    link = box.path("trash link")
    os.symlink(box.path("elsewhere"), link)
    with raises(DriveError, "symbolic link"):
        core.discard_local(job_a, link, v_d)
    expect(read_tree(job_a) == files_of(small_tree()) and read_tree(job_b)
           == files_of(small_tree()), "A or B lost files")


@case
def interrupted_discard_then_clean_trash(box):
    tree = small_tree()
    job = box.job(tree)
    os.chmod(os.path.join(job, "0_selection", "source"), 0o555)   # rmtree cannot empty it
    v = core.upload_and_verify(job, box.remote, JOB, 42)
    expect(v.ok, f"{v.reasons}")
    with raises(DriveError, "clean_trash"):
        core.discard_local(job, box.trash, v)
    expect(not os.path.lexists(job), "a half-deleted job sits where the job was")
    left = trash_left(box)
    expect(len(left) == 1 and re.fullmatch(re.escape(JOB) + r"\.verified-[0-9a-f]{16}", left[0]),
           f"the trashed copy: {left}")
    expect(read_tree(os.path.join(box.remote, JOB)) == files_of(tree), "remote not whole")
    expect(core.clean_trash(box.trash) == left, "clean_trash did not report the leftover")
    expect(os.listdir(box.trash) == [], "the trash is not empty")
    expect(core.clean_trash(box.path("no trash here")) == [], "a missing trash is empty")


# ---------------------------------------------------------------- restore

@case
def restore_round_trip(box):
    nfd = unicodedata.normalize("NFD", "1_edit/Ação & Reação.jpg")
    tree = {**small_tree(), nfd: b"accented", "0_selection/source/big.CR3":
            random.Random(7).randbytes(3 * 1024 * 1024), "1_edit/zero.bin": b""}
    job = box.job(tree)
    v = core.upload_and_verify(job, box.remote, JOB, 42)
    expect(v.ok, f"{v.reasons}")
    core.discard_local(job, box.trash, v)
    lines = []
    r = core.restore(box.remote, JOB, box.jobs, stream=lines.append)
    expect(r.ok, f"restore failed: {r.reasons}")
    expect(read_tree(job) == files_of(tree), "the restored job is not the original")
    incoming = os.path.join(box.jobs, core.INCOMING_PREFIX + JOB)
    expect(not os.path.lexists(incoming), "the incoming folder stayed")
    expect(any("Copied" in line for line in lines), "rclone's lines reached the stream")

    r = core.restore(box.remote, JOB, box.jobs)
    expect(not r.ok and any("already exists" in x for x in r.reasons), f"{r.reasons}")
    expect(read_tree(job) == files_of(tree) and not os.path.lexists(incoming), "overwrote")
    r = core.restore(box.remote, "Job_0099_Nowhere", box.jobs)
    expect(not r.ok and any("not on the remote" in x for x in r.reasons), f"{r.reasons}")

    force_rmtree(job)
    with fake(box, {"check": {"before": [{"do": "corrupt", "path": "job.md"}]}}):
        r = core.restore(box.remote, JOB, box.jobs)
    expect(not r.ok and any("partial download is left at" in x for x in r.reasons),
           f"{r.reasons}")
    expect(os.path.isdir(incoming) and not os.path.lexists(job), "partial not left aside")
    write_tree(incoming, {"stray.txt": b"not on the remote"})
    r = core.restore(box.remote, JOB, box.jobs)
    expect(not r.ok and any("not confirmed: 'stray.txt'" in x for x in r.reasons),
           f"a local extra passed: {r.reasons}")
    os.remove(os.path.join(incoming, "stray.txt"))
    r = core.restore(box.remote, JOB, box.jobs)
    expect(r.ok, f"the resumed restore failed: {r.reasons}")
    expect(read_tree(job) == files_of(tree), "the resumed restore is not the original")


@case
def restore_refuses_ambiguous_or_unprovable(box):
    job = box.job(small_tree())
    v = core.upload_and_verify(job, box.remote, JOB, 42)
    expect(v.ok, f"{v.reasons}")
    core.discard_local(job, box.trash, v)
    twins = [{"Path": JOB, "Name": JOB, "IsDir": True}, {"Path": JOB, "Name": JOB, "IsDir": True}]
    with fake(box, {"lsjson": {"respond": True, "stdout": json.dumps(twins)}}) as f:
        r = core.restore(box.remote, JOB, box.jobs)
    expect(not r.ok and any("cannot tell which one" in x for x in r.reasons), f"{r.reasons}")
    expect("copy" not in f.subcommands(), "downloaded from an ambiguous name")
    plan = {"backend": {"respond": True, "stdout": '{"Name": "crypt", "Hashes": []}'}}
    with fake(box, plan) as f:
        r = core.restore(box.remote, JOB, box.jobs)
    expect(not r.ok and any("reports no checksums" in x for x in r.reasons), f"{r.reasons}")
    expect("copy" not in f.subcommands(), "downloaded what cannot be proven")
    expect(sorted(os.listdir(box.jobs)) == [".trash"], f"left behind: {os.listdir(box.jobs)}")


# ---------------------------------------------------------------- prune

@case
def prune_removes_exactly_the_list(box):
    outside = box.path("outside")
    write_tree(outside, {"keep.txt": b"keep", "review.html": b"outside page"})
    gone = {
        "0_selection/proxies/IMG_0001.jpg": b"p", "0_selection/proxies/sub/IMG_0002.jpg": b"p",
        "0_selection/review.html": b"r", "1_edit/review.html": b"r", "2_watermark/review.html": b"r",
        "1_edit/Open.command": b"o", "1_edit/gate.txt": b"g", "2_watermark/gate.txt": b"g",
        ".DS_Store": b"d", "1_edit/.DS_Store": b"d", "1_edit/LIVING_01_0001_edit.jpg.part": b"p",
        "__pycache__/x.pyc": b"c", "1_edit/sub/__pycache__/y.pyc": b"c",
    }
    stay = {
        "0_selection/source/proxies/IMG_0003.jpg": b"decoy", "1_edit/proxies/IMG_0004.jpg": b"decoy",
        "1_edit/review.html.bak": b"decoy", "1_edit/Open.command.txt": b"decoy",
        "1_edit/notes.part.txt": b"decoy", "1_edit/gate.txt.old": b"decoy",
        "3_delivery/Review.html": b"decoy", "3_delivery/__pycache__": b"a file, not a folder",
        "3_delivery/gate.txt/inner.txt": b"a folder named gate.txt",
        "1_edit/LIVING_01_0001.jpg": b"photo", "job.md": b"card",
    }
    job = box.job({**gone, **stay})
    os.makedirs(os.path.join(job, "2_watermark", "sub"))
    links = {
        "1_edit/link to outside": outside,
        "2_watermark/sub/review.html": os.path.join(outside, "review.html"),
        "1_edit/__pycache__": outside,
    }
    for rel, target in links.items():
        os.symlink(target, os.path.join(job, *rel.split("/")))
    removed = core.prune(job)
    expect(removed == sorted([
        ".DS_Store", "0_selection/proxies/", "0_selection/review.html", "1_edit/.DS_Store",
        "1_edit/Open.command", "1_edit/LIVING_01_0001_edit.jpg.part", "1_edit/gate.txt",
        "1_edit/review.html", "1_edit/sub/__pycache__/", "2_watermark/gate.txt",
        "2_watermark/review.html", "__pycache__/"]), f"removed: {removed}")
    files, found_links = set(), set()
    for dirpath, dirnames, filenames in os.walk(job, followlinks=False):
        for name in dirnames + filenames:
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, job).replace(os.sep, "/")
            if os.path.islink(path):
                found_links.add(rel)
            elif os.path.isfile(path):
                files.add(rel)
    expect(files == set(stay), f"files left: {sorted(files ^ set(stay))}")
    expect(found_links == set(links), f"links left: {found_links}")
    expect(os.path.isdir(os.path.join(job, "1_edit", "sub")), "an emptied folder went too")
    expect(read_tree(outside) == {"keep.txt": b"keep", "review.html": b"outside page"},
           "something outside the job changed")
    expect(core.prune(job) == [], "a second prune found more")
    linked = box.path("jobs", "Job_0070_Linked")
    os.makedirs(linked)
    elsewhere = box.path("elsewhere")
    write_tree(elsewhere, {"proxies/IMG.jpg": b"x"})
    os.symlink(elsewhere, os.path.join(linked, "0_selection"))
    expect(core.prune(linked) == [], "followed a linked 0_selection")
    expect(os.path.exists(os.path.join(elsewhere, "proxies", "IMG.jpg")), "deleted through a link")


@case
def prune_never_touches_the_photographers_files(box):
    # The first prune removed review.html, Open.command, gate.txt and *.part
    # anywhere in the job, the photographer's own 0_selection/source/ included.
    # Now those go only from the top of a stage folder, and nothing but Finder's
    # .DS_Store ever leaves source/.
    gone = {
        "0_selection/proxies/IMG_0001.jpg": b"proxy", "0_selection/review.html": b"page",
        "0_selection/Open.command": b"launcher", "1_edit/gate.txt": b"marks",
        "3_delivery/LIVING_01_0001_final.jpg.part": b"half", "1_edit/sub/__pycache__/y.pyc": b"c",
        "0_selection/source/.DS_Store": b"finder", "0_selection/source/sub/.DS_Store": b"finder",
    }
    stay = {
        "0_selection/source/gate.txt": b"the photographer's",
        "0_selection/source/review.html": b"the photographer's",
        "0_selection/source/Open.command": b"the photographer's",
        "0_selection/source/IMG_0002.JPG.part": b"a download of theirs, cut short",
        "0_selection/source/__pycache__/notes.txt": b"theirs",
        "0_selection/source/proxies/IMG_0003.jpg": b"theirs",
        "0_selection/source/0_selection/proxies/IMG_0004.jpg": b"theirs, nested",
        "0_selection/source/1_edit/review.html": b"theirs, nested",
        "0_selection/source/sub/gate.txt": b"theirs",
        "1_edit/sub/review.html": b"below the top of a stage", "1_edit/sub/gate.txt": b"below",
        "2_watermark/sub/x.part": b"below", "review.html": b"the job's root is no stage",
        "gate.txt": b"the root", "job.part": b"the root", "1_edit/LIVING_01_0001.jpg": b"photo",
        "job.md": b"card",
    }
    job = box.job({**gone, **stay})
    removed = core.prune(job)
    expect(removed == sorted([
        "0_selection/Open.command", "0_selection/proxies/", "0_selection/review.html",
        "0_selection/source/.DS_Store", "0_selection/source/sub/.DS_Store", "1_edit/gate.txt",
        "1_edit/sub/__pycache__/", "3_delivery/LIVING_01_0001_final.jpg.part"]),
           f"removed: {removed}")
    expect(read_tree(job) == files_of(stay), f"left: {sorted(read_tree(job))}")
    # And through a whole delivery: every decoy reaches the remote, byte for byte.
    v = core.upload_and_verify(job, box.remote, JOB, 42)
    expect(v.ok, f"verdict failed: {v.reasons}")
    expect(read_tree(os.path.join(box.remote, JOB)) == files_of(stay), "the remote lost a decoy")


# ---------------------------------------------------------------- arguments

@case
def argument_safety(box):
    tree = {**small_tree(), "1_edit/review.html": b"<p>"}
    job = box.job(tree)
    with fake(box) as f:
        for name, number in [("-Job_0042_x", 42), ("--dry-run", 42), ("Job_0042_a\nb", 42),
                             ("Job_0042_x/../../etc", 42), ("..", 42), ("", 42),
                             (" Job_0042_x", 42), ("Job_0042_x", 43), ("Job_0042_x", "42"),
                             ("Job_0042_x", True), ("Job_0042_x", -1), ("Casa sem número", 42),
                             ("Job_0042", 42), (None, 42)]:
            v = core.upload_and_verify(job, box.remote, name, number)
            expect(not v.ok and v.reasons, f"{name!r}/{number!r} passed")
        for bad_root in ["-x:", "relative", "x\ny:", ""]:
            v = core.upload_and_verify(job, bad_root, JOB, 42)
            expect(not v.ok, f"root {bad_root!r} passed")
        link = box.path("linked", JOB)               # the job folder itself a link
        os.makedirs(os.path.dirname(link))
        os.symlink(job, link)
        v = core.upload_and_verify(link, box.remote, JOB, 42)
        expect(not v.ok and any("symbolic link" in r for r in v.reasons), f"{v.reasons}")
        for name in ["-Job_0042_x", "Job_0042_a\nb", "../Job_0042_x"]:
            r = core.restore(box.remote, name, box.jobs)
            expect(not r.ok, f"restore {name!r} passed")
        expect(f.calls() == [], f"rclone was called: {f.subcommands()}")
    expect(read_tree(job) == files_of(tree), "the job was touched (prune ran)")
    expect(os.listdir(box.remote) == [], "the remote was touched")


@case
def stream_that_fails_is_dropped(box):
    def boom(line):
        raise RuntimeError("console closed")
    job = box.job(small_tree())
    v = core.upload_and_verify(job, box.remote, JOB, 42, stream=boom)
    expect(v.ok, f"a broken console failed the delivery: {v.reasons}")


# ---------------------------------------------------------------- attacks that once got through

@case
def gate_destination_is_the_job_itself(box):
    # rclone v1.74.4 copies a folder onto itself as "Nothing to do" with exit 0, and
    # checks it against itself as all "=". A remote root that is the jobs folder, by
    # any spelling or behind an alias, passed the gate; the discard then deleted the
    # only copy.
    tree = small_tree()
    job = box.job(tree)
    os.makedirs(os.path.join(job, "backup"))
    roots = [box.jobs, os.path.join(box.jobs, "..", "jobs"), os.path.join(job, "backup")]
    upper = os.path.join(box.root, "JOBS")
    if os.path.exists(upper) and os.path.samefile(upper, box.jobs):   # this Mac's disk
        roots.append(upper)
    with fake(box) as f:
        for root in roots:
            v = core.upload_and_verify(job, root, JOB, 42)
            refused(box, job, v, "the job would be its own backup", tree)
        expect("copy" not in f.subcommands(), f"copied: {f.subcommands()}")
    with open(os.environ["RCLONE_CONFIG"], "a", encoding="utf-8") as fh:
        fh.write(f"\n[pe-jobs]\ntype = alias\nremote = {box.jobs}\n")
    v = core.upload_and_verify(job, "pe-jobs:", JOB, 42)
    refused(box, job, v, "the job would be its own backup", tree)


@case
def gate_check_lies_the_listing_does_not(box):
    # A check that answers "=" for every file, over a copy that stored nothing, on
    # a resume: the old gate passed and the job was deleted with one file on the
    # remote. The remote's own listing, held against checksums computed here, stops it.
    tree = small_tree()
    job = box.job(tree)
    dest = os.path.join(box.remote, JOB)
    write_tree(dest, {"job.md": tree["job.md"]})          # an earlier, partial upload
    liar = {"copy": {"respond": True}, "check": {"report_all_equal": True}}
    with fake(box, liar):
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "not in the remote's own listing", tree)
    write_tree(dest, tree)                                  # all there, one byte off
    with open(os.path.join(dest, "1_edit", "LIVING_01_0001_edit.jpg"), "r+b") as fh:
        first = fh.read(1)
        fh.seek(0)
        fh.write(bytes([first[0] ^ 0xFF]))
    with fake(box, liar):
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "another md5 on the remote", tree)
    # Restore: a download corrupted under a check that says "=" is not put in place.
    shutil.rmtree(dest)
    v = core.upload_and_verify(job, box.remote, JOB, 42)
    expect(v.ok, f"{v.reasons}")
    core.discard_local(job, box.trash, v)
    plan = {"check": {"before": [{"do": "corrupt", "path": "job.md"}], "report_all_equal": True}}
    with fake(box, plan):
        r = core.restore(box.remote, JOB, box.jobs)
    expect(not r.ok and any("another md5" in x for x in r.reasons), f"{r.reasons}")
    expect(not os.path.lexists(job), "a corrupted download was put in place")


@case
def gate_twins_in_the_remote_listing(box):
    # Drive keeps two files of one name side by side, and a timed-out upload that is
    # retried leaves an identical twin: the same bytes twice pass, twins that differ
    # do not.
    tree = small_tree()
    job = box.job(tree)
    entries = [{"Path": p, "Name": p.rsplit("/", 1)[-1], "Size": len(d), "IsDir": False,
                "Hashes": {"md5": hashlib.md5(d).hexdigest()}} for p, d in tree.items()]
    same = dict(entries[0])
    other = {**entries[0], "Hashes": {"md5": "0" * 32}}
    for twin, passes in [(same, True), (other, False)]:
        plan = {"lsjson": [{}, {"respond": True, "stdout": json.dumps(entries + [twin])}, {}]}
        with fake(box, plan):
            v = core.upload_and_verify(job, box.remote, JOB, 42)
        if passes:
            expect(v.ok, f"identical twins refused: {v.reasons}")
        else:
            refused(box, job, v, "the copies differ", tree)


@case
def gate_name_is_not_the_folders_own(box):
    # Uploaded under another job's name, a folder merged into that job's remote
    # folder and overwrote its job.md, the only copy.
    other = {"job.md": b"# Job_0042, the only copy of its card\n", "a.jpg": b"a"}
    write_tree(os.path.join(box.remote, JOB), other)
    tree = {"job.md": b"# Job_0043, another card\n", "x.jpg": b"x"}
    job = box.job(tree, name="Job_0043_Outra")
    with fake(box) as f:
        v = core.upload_and_verify(job, box.remote, JOB, 42)
    refused(box, job, v, "under its own name only", tree)
    expect(f.calls() == [], f"rclone was called: {f.subcommands()}")
    expect(read_tree(os.path.join(box.remote, JOB)) == other, "the other job's copy changed")


@case
def clean_trash_removes_only_confirmed_jobs(box):
    # Handed the jobs folder by mistake, clean_trash deleted every job in it.
    job = box.job(small_tree())
    write_tree(box.jobs, {"index.md": b"| Job |\n"})
    expect(core.clean_trash(box.jobs) == [], "removed something from the jobs folder")
    expect(read_tree(job) == files_of(small_tree()), "a job never uploaded lost files")
    keep = {JOB + ".unconfirmed-0123456789abcdef/job.md": b"moved, never confirmed",
            JOB + ".verified-not-hex-at-all1/job.md": b"not discard's name",
            "loose.txt": b"someone's file"}
    gone = JOB + ".verified-0123456789abcdef"
    write_tree(box.trash, {**keep, gone + "/1_edit/a.jpg": b"confirmed"})
    expect(core.clean_trash(box.trash) == [gone], "clean_trash removed the wrong things")
    expect(read_tree(box.trash) == files_of(keep), f"left: {sorted(read_tree(box.trash))}")


@case
def discard_catches_a_write_after_the_last_look(box):
    # A write that lands between discard's last walk and its rename was deleted
    # with the job. The job is now walked again after the move, and put back.
    tree = small_tree()
    job = box.job(tree)
    v = core.upload_and_verify(job, box.remote, JOB, 42)
    expect(v.ok, f"{v.reasons}")
    late = os.path.join(job, "1_edit", "late.jpg")
    real_rename = os.rename

    def rename(src, dst, *args, **kwargs):
        if os.path.abspath(src) == job and not os.path.exists(late):
            with open(late, "wb") as fh:
                fh.write(b"written after the last look")
        return real_rename(src, dst, *args, **kwargs)
    os.rename = rename
    try:
        with raises(DriveError, "changed after it was verified"):
            core.discard_local(job, box.trash, v)
    finally:
        os.rename = real_rename
    expect(read_tree(job) == {**files_of(tree), "1_edit/late.jpg": b"written after the last look"},
           "the late write or the job was lost")
    expect(trash_left(box) == [], f"left in the trash: {trash_left(box)}")


@case
def discard_rename_failure_is_a_refusal(box):
    # A rename into the trash that fails (another disk, permissions) let a raw
    # OSError out of a function whose contract is DriveError.
    tree = small_tree()
    job = box.job(tree)
    v = core.upload_and_verify(job, box.remote, JOB, 42)
    expect(v.ok, f"{v.reasons}")
    real_rename = os.rename

    def rename(src, dst, *args, **kwargs):
        raise OSError(errno.EXDEV, "Cross-device link")
    os.rename = rename
    try:
        with raises(DriveError, "nothing was deleted"):
            core.discard_local(job, box.trash, v)
    finally:
        os.rename = real_rename
    expect(read_tree(job) == files_of(tree), "the job lost files")


@case
def run_stops_a_silent_rclone(box):
    # Copy and check had no limit at all: a hung rclone hung the caller for ever.
    # They print a stats line every 15 s, so silence past IDLE_TIMEOUT is a hang.
    with fake(box, {"lsjson": {"respond": True, "sleep": 60}}):
        with raises(DriveError, "printed nothing"):
            drive.run(["lsjson", box.remote, "--dirs-only"], idle=0.5)
    with fake(box, {"lsjson": {"respond": True, "ticks": 8, "stdout": "[]"}}):
        res = drive.run(["lsjson", box.remote, "--dirs-only"], idle=0.6)
        expect(res.returncode == 0 and res.stdout == "[]", "an rclone that talks was stopped")
    tree = small_tree()
    job = box.job(tree)
    saved = drive.IDLE_TIMEOUT
    drive.IDLE_TIMEOUT = 1
    started = time.monotonic()
    try:
        with fake(box, {"copy": {"respond": True, "sleep": 60}}):
            v = core.upload_and_verify(job, box.remote, JOB, 42)
    finally:
        drive.IDLE_TIMEOUT = saved
    expect(time.monotonic() - started < 20, "the caller waited on a hung copy")
    refused(box, job, v, "printed nothing for 1 s", tree)


@case
def standin_rclone_never_meets_a_real_remote(box):
    # $PE_RCLONE can name a stand-in that says "identical" for anything; it must
    # never speak for a real remote.
    tree = small_tree()
    job = box.job(tree)
    with fake(box) as f:
        for args in (["lsjson", "pe-local:", "--dirs-only"], ["copy", job, "pe-drive:x"],
                     ["backend", "features", "pe-drive:"], ["check", job, "pe-drive:x",
                                                            "--combined", "/tmp/x"]):
            with raises(DriveError, "stand-in"):
                drive.run(args)
        v = core.upload_and_verify(job, "pe-local:", JOB, 42)
        expect(f.calls() == [], f"the stand-in ran: {f.subcommands()}")
    refused(box, job, v, "stand-in", tree)


@case
def rclone_assumptions(box):
    """What drive.py and deliver.py rely on, seen again on the installed rclone."""
    src, dst = box.path("src"), box.path("dst")
    names = {" lead.jpg": b"1", "trail.jpg ": b"2", "q'uo\"te.jpg": b"3",
             "sp ace/x @ y.jpg": b"4", "zero.bin": b"", "-dash.jpg": b"5"}
    write_tree(src, {**names, "empty dir": None, "dir/also empty": None})
    expect(drive.copy_up(src, dst) == 0, "copy")
    chk = drive.check(src, dst)
    # Paths verbatim (spaces at either end, quotes, a leading dash); no line for a folder.
    expect(chk["code"] == 0 and chk["matched"] == set(names) and not chk["errors"],
           f"report: {chk['raw']!r}")
    # A control character comes back as its control picture: why unsafe_char refuses it.
    write_tree(box.path("ctl"), {"a\nb.jpg": b"x"})
    expect(drive.check(box.path("ctl"), box.path("ctl"))["matched"] == {"a␊b.jpg"},
           "control picture")
    # A folder copied onto itself: exit 0 and nothing done. Why the destination is
    # compared with the job by inode before anything is copied.
    res = drive.run(["copy", src, src])
    expect(res.returncode == 0 and "source and destination are the same" in res.stderr,
           f"copy onto itself: {res.returncode} {res.stderr!r}")
    # A folder and an alias over one are both IsLocal, with the folder as Root.
    expect(os.path.samefile(drive.features(dst)["local_root"], dst), "a folder's root")
    expect(os.path.samefile(drive.features("pe-local:")["local_root"], ALIAS_TARGET),
           "an alias's root")
    # The listing: the path as stored, the size, the md5 (the empty file's too).
    got = {e["path"]: (e["size"], e["hash"]) for e in drive.list_files(dst, "md5")}
    want = {p: (len(d), hashlib.md5(d).hexdigest()) for p, d in names.items()}
    expect(got == want, f"listing: {got}")
    # A missing folder: `[` and exit 3, never an empty listing.
    with raises(DriveError, "exit 3"):
        drive.list_files(box.path("nowhere"), "md5")
    with raises(DriveError, "exit 3"):
        drive.list_folders(box.path("nowhere"))


# ---------------------------------------------------------------- runner

def main():
    global BASE, ALIAS_TARGET, FAKE_WRAPPER
    keep = "--keep" in sys.argv[1:]
    BASE = tempfile.mkdtemp(prefix="pe delivery @ test ")
    ALIAS_TARGET = os.path.join(BASE, "alias target")
    os.makedirs(ALIAS_TARGET)
    conf = os.path.join(BASE, "rclone.conf")
    with open(conf, "w", encoding="utf-8") as fh:
        fh.write(f"[pe-local]\ntype = alias\nremote = {ALIAS_TARGET}\n")
    fake_py = os.path.join(BASE, "fake_rclone.py")
    with open(fake_py, "w", encoding="utf-8") as fh:
        fh.write(FAKE_RCLONE)
    FAKE_WRAPPER = os.path.join(BASE, "rclone-fake")
    with open(FAKE_WRAPPER, "w", encoding="utf-8") as fh:
        fh.write(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -I {shlex.quote(fake_py)} "$@"\n')
    os.chmod(FAKE_WRAPPER, 0o755)

    # Nothing here may read the owner's rclone config, use their remote or pick up
    # their flags: a private config, and every other RCLONE_* variable dropped.
    for key in [k for k in os.environ if k.startswith(("RCLONE_", "FAKE_RCLONE_"))]:
        del os.environ[key]
    for key in ("DRIVE_REMOTE", "PE_RCLONE"):
        os.environ.pop(key, None)
    os.environ["RCLONE_CONFIG"] = conf

    failures = 0
    for fn in CASES:
        try:
            fn(Box(fn.__name__))
            print(f"ok {fn.__name__}", flush=True)
        except Exception as e:
            failures += 1
            frame = traceback.extract_tb(e.__traceback__)[-1]
            kind = "" if isinstance(e, AssertionError) else f"{type(e).__name__}: "
            print(f"FAIL {fn.__name__}: {kind}{e} (line {frame.lineno})", flush=True)
    if keep:
        print(f"sandbox kept at {BASE}", file=sys.stderr)
    else:
        force_rmtree(BASE)
    print(f"{len(CASES) - failures} of {len(CASES)} cases passed", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
