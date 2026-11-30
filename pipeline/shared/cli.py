#!/usr/bin/env python3
"""`./pe` — the one command line for the whole pipeline. `./pe -h` lists the verbs.

    ./pe status
    ./pe fetch --name "WC-00660 - Casa MAD Alter"     # adopts what is in inbox/
    ./pe select 29
    ./pe edit 29 --rework

Each verb resolves the job (`29`, `0029`, `Job_0029` or the folder's full name),
checks that it is at the stage the verb applies to, prints one header line, and
runs the stage script as a **child process**, its output passed straight
through. Never an import: `1_edit/` and `2_watermark/` both have a `batch.py` and
a `review.py` that are imported by bare name, and two of them in one interpreter
would be one module. When the child exits this prints exactly one more line —
`DONE <verb> Job_NNNN` or `FAILED <verb> Job_NNNN (exit N)` — then the job's
status with the next command, and exits with the child's code. The stage scripts
stay directly runnable; this only spares you their paths and flags.

**The human decisions are verbs in first position** — `develop`, `approve` and
`restore` — so that a permission rule can match them by prefix. That is why
`edit --approve` and `mark --approve` are refused here rather than passed on.

A Ctrl-C while a stage is serving its page reaches the child, which ends its
server cleanly; this process waits for it rather than dying first.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jobs  # noqa: E402
import paths  # noqa: E402

FETCH = paths.SELECTION_CODE_DIR / "fetch.py"
CULL = paths.SELECTION_CODE_DIR / "cull.py"
DEVELOP = paths.SELECTION_CODE_DIR / "develop.py"
EDIT = paths.EDIT_CODE_DIR / "batch.py"
MARK = paths.WATERMARK_CODE_DIR / "batch.py"
DELIVER = paths.DELIVERY_CODE_DIR / "deliver.py"
SELFTEST = paths.SHARED / "selftest.py"

# (verb, arguments, cost, who may start it, what it does) — the `-h` table.
VERBS = (
    ("status", "[job]", "free", "anyone",
     "every job, its stage, what it holds, and the next valid command"),
    ("fetch", "[source] --name NAME", "free", "anyone",
     "create the job from a delivery; no source adopts what is in inbox/"),
    ("select", "<job> [--free]", "cents", "anyone",
     "build the contact sheet, rooms checked and picks proposed by a model; "
     "--free re-cuts it without asking the model anything"),
    ("develop", "<job> [--then-edit]", "free", "HUMAN ONLY",
     "turn the picks into the edit stage; --then-edit then runs the PAID edit "
     "on them, as the selection page's Confirm button does"),
    ("edit", "<job> [--rework|--redo]", "PAID", "anyone",
     "fal.ai edits every photo without an edit; --rework retouches the ones "
     "gate.txt marks, --redo draws every photo again"),
    ("mark", "<job> [--rework|--rebrand]", "free", "anyone",
     "put the watermark on every edit; --rework the marked ones, --rebrand all"),
    ("approve", "<job>", "free", "HUMAN ONLY",
     "approve the gate the job is at — edit, or watermark, which then delivers "
     "the whole job to the remote and deletes it here once the copy is proven"),
    ("open", "<job>", "free", "anyone",
     "redraw and serve the current stage's page; never processes, never spends"),
    ("upload", "<job>", "free", "anyone",
     "deliver an approved job that is still here: upload it, prove the copy "
     "identical, then delete it here; safe to repeat"),
    ("restore", "<job>", "free", "HUMAN ONLY",
     "bring an archived job back from the remote, at watermark; the remote copy stays"),
    ("check", "", "free", "anyone",
     "audits that change nothing: the prompt, the vocabulary, every job folder, "
     "the index, leftovers, the remote"),
    ("selftest", "[-v] [--keep DIR]", "free", "anyone",
     "the whole pipeline on synthetic photos, no network, no cost"),
)


def what(verb: str) -> str:
    return next(v[4] for v in VERBS if v[0] == verb)


def usage() -> str:
    lines = ["usage: ./pe <verb> [arguments]", ""]
    for verb, args, cost, who, what in VERBS:
        lines.append(f"  {verb} {args}".rstrip().ljust(36)
                     + f"{cost:<6}{'' if who == 'anyone' else who}".rstrip())
        lines += [f"      {l}" for l in textwrap.wrap(what, 70)]
    lines += ["",
              "cost: PAID spends at fal.ai, cents spends a little, free costs nothing.",
              "HUMAN ONLY: a decision only a person makes — never start it on your "
              "own initiative.",
              "A job is 29, 0029, Job_0029 or its folder's full name. Every verb that "
              "serves a page",
              "takes --no-serve. `./pe <verb> -h` says more about one verb."]
    return "\n".join(lines)


# ------------------------------------------------------------------- running

def spawn(script: Path, args: "list[str]") -> int:
    """Run one stage script to the end, its output straight through. Returns its
    exit code, with a signal death as 128 + the signal, the way a shell says it."""
    argv = [str(paths.VENV_PY_ABS), str(script), *args]
    sys.stdout.flush()
    try:
        proc = subprocess.Popen(argv, cwd=str(paths.CODE_ROOT))
    except OSError as e:
        print(f"error: could not run {paths.rel(script)}: {e}", file=sys.stderr)
        return 127
    while True:
        try:
            code = proc.wait()
            break
        except KeyboardInterrupt:
            # The same Ctrl-C went to the child, which is ending on its own —
            # a server says goodbye and exits 0. Dying first would orphan it.
            continue
    return 128 - code if code < 0 else code


def finish(verb: str, job: "Path | int | None", code: int) -> int:
    """The last line, then where the job stands now. `job` is a number for a job
    that has no folder here — one archived, or one a restore was asked for."""
    who = (f" Job_{job:04d}" if isinstance(job, int)
           else f" {jobs.short(job)}" if job is not None else "")
    print("\n" + (f"DONE {verb}{who}" if code == 0 else f"FAILED {verb}{who} (exit {code})"))
    if job is not None:
        # By number, so a job that has just left the disk — archived — still says
        # where it is and what comes next, from its index row.
        lines = jobs.status_lines(job if isinstance(job, int) or job.is_dir()
                                  else jobs.number(job))
        if lines:
            print("\n".join(lines))
    elif verb == "fetch":
        lines = jobs.status_lines()
        if lines:
            print("\n".join(lines))
    sys.stdout.flush()
    return code


def header(verb: str, job: Path) -> None:
    print(f"pe {verb} — {jobs.short(job)} · {jobs.delivery_name(job)} · "
          f"{jobs.stage_of(job) or 'no stage'}", flush=True)


def at_stage(verb: str, job: Path, stage: str) -> "int | None":
    """None when the job is at `stage`; otherwise the refusal, said and finished."""
    try:
        jobs.require_stage(job, stage)
    except SystemExit as e:
        return finish(verb, job, e.code if isinstance(e.code, int) else 2)
    return None


def parser(verb: str, what: str) -> argparse.ArgumentParser:
    return argparse.ArgumentParser(prog=f"./pe {verb}", description=what)


def serve_flag(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--no-serve", action="store_true",
                    help="write the page and stop, without serving it")


# --------------------------------------------------------------------- verbs

def do_status(rest: "list[str]") -> int:
    ap = parser("status", VERBS[0][4])
    ap.add_argument("job", nargs="?")
    a = ap.parse_args(rest)
    n = jobs.token_number(a.job) if a.job else None
    if n is not None and not any(jobs.number(j) == n for j in jobs.all_jobs()) \
            and jobs.index_row(n) is not None:
        lines = jobs.status_lines(n)          # no folder here: what the index remembers
    else:
        lines = jobs.status_lines(jobs.resolve(a.job) if a.job else None)
    print("\n".join(lines))
    return 0


def do_fetch(rest: "list[str]") -> int:
    ap = parser("fetch", VERBS[1][4])
    ap.add_argument("source", nargs="?",
                    help="a folder, a .zip, an rclone remote:path, or a link")
    ap.add_argument("--name", help="the delivery's name, e.g. 'WC-00660 - Casa MAD Alter'")
    ap.add_argument("--job", help="add to this job's source/ instead of creating one")
    ap.add_argument("--expect", metavar="N", help="how many photos were sent")
    ap.add_argument("--expect-list", metavar="FILE", help="the filenames that were sent")
    a, extra = ap.parse_known_args(rest)

    args: "list[str]" = []
    if a.source:
        # Made absolute here because the child runs from the project root, not
        # from wherever you typed the command.
        args.append(os.path.abspath(a.source) if os.path.exists(a.source) else a.source)
    if a.name:
        args += ["--name", a.name]
    target = None
    if a.job:
        target = jobs.resolve(a.job)
        if (refused := at_stage("fetch", target, "selection")) is not None:
            return refused
        args += ["--job", target.name]
    if a.expect:
        args += ["--expect", a.expect]
    if a.expect_list:
        args += ["--expect-list", os.path.abspath(a.expect_list)]

    before = {j.name for j in jobs.all_jobs()}
    print("pe fetch — " + (f"adding to {jobs.short(target)}" if target
                           else "a new job"), flush=True)
    if target is None:
        args += remote_names()
    code = spawn(FETCH, args + extra)
    if target is None:
        born = [j for j in jobs.all_jobs() if j.name not in before]
        target = born[-1] if born else None
    return finish("fetch", target, code)


def remote_names() -> "list[str]":
    """`--remote-names` for fetch.py: the folders on the remote, so a new job is
    numbered past every job archived there too — a number never names two
    deliveries, even once the index that remembered one is lost. Nothing when no
    remote is configured; a warning, and nothing, when one is and cannot be read:
    a fetch never fails for the remote."""
    try:
        sys.path.append(str(paths.DELIVERY_CODE_DIR))
        import deliver                  # noqa: E402 — only shared modules behind it
        names, why = deliver.remote_names()
    except Exception as e:              # noqa: BLE001 — a fetch never fails for the remote
        names, why = [], f"{type(e).__name__}: {e}"
    if why:
        print(f"warning: the remote's folders could not be read, so the new job is "
              f"numbered from this disk alone: {why}", file=sys.stderr, flush=True)
    return ["--remote-names", json.dumps(names, ensure_ascii=False)] if names else []


def do_select(rest: "list[str]") -> int:
    ap = parser("select", VERBS[2][4])
    ap.add_argument("job")
    ap.add_argument("--free", action="store_true",
                    help="re-cut with the rooms as rooms.md has them; asks no model, "
                         "costs nothing")
    serve_flag(ap)
    a, extra = ap.parse_known_args(rest)
    job = jobs.resolve(a.job)
    if (refused := at_stage("select", job, "selection")) is not None:
        return refused
    header("select", job)
    args = [job.name, "--no-classify" if a.free else "--vision"]
    args += ["--no-serve"] if a.no_serve else []
    return finish("select", job, spawn(CULL, args + extra))


def do_develop(rest: "list[str]") -> int:
    ap = parser("develop", VERBS[3][4])
    ap.add_argument("job")
    ap.add_argument("--force", action="store_true",
                    help="build the edit stage again, while it holds no paid edit")
    ap.add_argument("--then-edit", action="store_true",
                    help="once developed, run the PAID edit on every photo "
                         "(./pe edit), then open the edit page")
    a, extra = ap.parse_known_args(rest)
    job = jobs.resolve(a.job)
    # `--force` may also find the job at edit: develop.py itself refuses once
    # that stage holds a paid edit.
    if not (a.force and jobs.stage_of(job) == "edit"):
        if (refused := at_stage("develop", job, "selection")) is not None:
            return refused
    header("develop", job)
    args = [job.name] + (["--force"] if a.force else [])
    code = finish("develop", job, spawn(DEVELOP, args + extra))
    if code or not a.then_edit:
        return code
    # The same child `./pe edit <job>` runs, without `--no-serve`: from a
    # terminal it serves the edit page there; chained from the selection page's
    # server it opens that page in a Terminal window of its own (`serve.hand_over`).
    print(flush=True)
    header("edit", job)
    return finish("edit", job, spawn(EDIT, ["--job", job.name]))


def _batch(verb: str, stage: str, script: Path, flags: "tuple[str, ...]",
           rest: "list[str]") -> int:
    ap = parser(verb, next(v[4] for v in VERBS if v[0] == verb))
    ap.add_argument("job")
    group = ap.add_mutually_exclusive_group()
    for f in flags:
        group.add_argument(f, action="store_true")
    ap.add_argument("--approve", action="store_true", help=argparse.SUPPRESS)
    serve_flag(ap)
    a, extra = ap.parse_known_args(rest)
    job = jobs.resolve(a.job)
    if a.approve:
        print(f"error: approving is its own verb, so only a person starts it — "
              f"use {paths.cmd('approve', jobs.number(job))}", file=sys.stderr)
        return finish(verb, job, 2)
    if (refused := at_stage(verb, job, stage)) is not None:
        return refused
    header(verb, job)
    args = ["--job", job.name]
    args += [f for f in flags if getattr(a, f.lstrip("-").replace("-", "_"))]
    args += ["--no-serve"] if a.no_serve else []
    return finish(verb, job, spawn(script, args + extra))


def do_edit(rest: "list[str]") -> int:
    return _batch("edit", "edit", EDIT, ("--rework", "--redo"), rest)


def do_mark(rest: "list[str]") -> int:
    return _batch("mark", "watermark", MARK, ("--rework", "--rebrand"), rest)


def do_approve(rest: "list[str]") -> int:
    ap = parser("approve", VERBS[6][4])
    ap.add_argument("job")
    a = ap.parse_args(rest)
    job = jobs.resolve(a.job)
    script = {"edit": EDIT, "watermark": MARK}.get(jobs.stage_of(job))
    if script is None:
        st = jobs.status(job)
        how = (f"the command for that stage is {st['next']}" if st["next"]
               else st["say"])
        print(f"error: {jobs.short(job)} is at {st['stage'] or 'no stage'} — approve "
              f"applies at edit or watermark; {how}", file=sys.stderr)
        return finish("approve", job, 2)
    header("approve", job)
    return finish("approve", job, spawn(script, ["--job", job.name, "--approve"]))


def do_open(rest: "list[str]") -> int:
    ap = parser("open", VERBS[7][4])
    ap.add_argument("job")
    serve_flag(ap)
    a = ap.parse_args(rest)
    job = jobs.resolve(a.job)
    at = jobs.stage_of(job)
    serve = ["--no-serve"] if a.no_serve else []
    if at == "selection":
        script, args = CULL, [job.name, "--page-only", *serve]
    elif at in ("edit", "watermark"):
        script = EDIT if at == "edit" else MARK
        args = ["--job", job.name, "--page-only", *serve]
    else:
        print(f"error: {jobs.short(job)} is at {at or 'no stage'} — there is no page "
              "to open there.", file=sys.stderr)
        return finish("open", job, 2)
    header("open", job)
    return finish("open", job, spawn(script, args))


def do_upload(rest: "list[str]") -> int:
    ap = parser("upload", what("upload"))
    ap.add_argument("job")
    a = ap.parse_args(rest)
    job = jobs.resolve(a.job)
    if (refused := at_stage("upload", job, "delivery")) is not None:
        return refused
    header("upload", job)
    return finish("upload", job, spawn(DELIVER, ["--job", job.name]))


def do_restore(rest: "list[str]") -> int:
    ap = parser("restore", what("restore"))
    ap.add_argument("job", help="29, 0029, Job_0029 or the folder's full name — the job "
                                "need not be on this disk, and is not, normally")
    a = ap.parse_args(rest)
    n = jobs.token_number(a.job)
    if n is None:
        print(f"error: {a.job!r} names no job — give 29, 0029, Job_0029 or a job "
              "folder's name", file=sys.stderr)
        return 2
    print(f"pe restore — Job_{n:04d} · from the remote", flush=True)
    return finish("restore", n, spawn(DELIVER, ["--restore", a.job]))


def do_check(rest: "list[str]") -> int:
    parser("check", what("check")).parse_args(rest)
    print("pe check — audits that change nothing", flush=True)
    return finish("check", None, spawn(DELIVER, ["--check"]))


def do_selftest(rest: "list[str]") -> int:
    code = spawn(SELFTEST, rest)
    return finish("selftest", None, code)


HANDLERS = {"status": do_status, "fetch": do_fetch, "select": do_select,
            "develop": do_develop, "edit": do_edit, "mark": do_mark,
            "approve": do_approve, "open": do_open, "upload": do_upload,
            "restore": do_restore, "check": do_check, "selftest": do_selftest}


def main(argv: "list[str] | None" = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] in ("-h", "--help", "help"):
        print(usage())
        return 0
    verb, rest = args[0], args[1:]
    if verb not in HANDLERS:
        print(f"error: no verb {verb!r}\n\n{usage()}", file=sys.stderr)
        return 2
    return HANDLERS[verb](rest)


if __name__ == "__main__":
    sys.exit(main())
