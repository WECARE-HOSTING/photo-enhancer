#!/usr/bin/env python3
"""Where the four stages are, and how to spell a command that runs one.

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "shared"))
    import paths

Every script in this project imports this. Nothing else in the codebase may
hold a stage-folder literal: five of them existed before the restructure, and
one — `develop.py`'s `INPUT_DIR = ROOT / "1 - input"` — was the dangerous kind,
because the restructure reuses the numbers 1 and 2. A stale constant pointing
at "1 - input" would have resolved to a folder that exists and is wrong, and
nothing would have raised.

`cmd()` exists for the same reason at a different layer. There were 34
hardcoded `./_config/.venv/bin/python "<stage>/<script>.py"` strings in printed
next-steps, argparse help and docstrings — including one baked inside the
generated review page's JavaScript, which is what the Approve button puts on
your clipboard. Derived from `__file__`, a printed command cannot outlive a
rename; typed out by hand, it fails silently and confusingly.

## Two roots

`CODE_ROOT` is this repository: the scripts, `_config/`, the prompts. `DATA_ROOT`
is where the shoots and the jobs are — `$PE_ROOT` when that is set, and the
repository itself when it is not, which is every run there had been until the
variable existed. Unset, the two are one folder and nothing here behaves any
differently from before.

The stage scripts live inside the stage folders, so with the roots apart each
stage is two places and has a constant for each: `EDIT_DIR` is where its jobs
are, `EDIT_CODE_DIR` is where its `batch.py` is. Asking for the wrong one is
silent in the usual case and wrong in the other — `EDIT_DIR / "batch.py"` names
a file that is not there the moment the photographs are on another volume — so
the rule is: a folder you read photographs from or write them to is `*_DIR`, a
script you run or import is `*_CODE_DIR`. No script works out a root from its
own `__file__`. That is for finding this module, for naming the script itself
in a command and for importing the files beside it; anything that is data or
configuration is asked for here.

`PE_ROOT` is read once, when this module is imported. `PE_FAKE` is asked about
every time — see `fake()`.
"""

from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path

CODE_ROOT = Path(__file__).resolve().parent.parent.parent
PIPELINE_DIR = CODE_ROOT / "pipeline"
SHARED_DIR = PIPELINE_DIR / "shared"
CONFIG_DIR = CODE_ROOT / "_config"

# What `PE_ROOT` held when this module was imported. Kept because "was it set"
# is a different fact from "where does it point": a sandbox is a data root that
# somebody *named*, never the repository by default.
_PE_ROOT = os.environ.get("PE_ROOT") or ""

# The empty file that marks a data root as a sandbox. See `sandbox()`.
SENTINEL = ".pe-sandbox"


def _data_root() -> Path:
    """`$PE_ROOT`, or the repository when it is not set.

    Refuses a relative path and a folder that is not there, at import, in one
    line. A relative root would mean a different place from every working
    directory. A missing one is usually a volume that is not mounted, and there
    the first `mkdir(parents=True)` on an output path — `fetch.py` and
    `develop.py` each have one — would quietly start a second, empty pipeline
    wherever the path happened to lead.
    """
    if not _PE_ROOT:
        return CODE_ROOT
    root = Path(_PE_ROOT)
    if not root.is_absolute():
        sys.exit(f"error: PE_ROOT must be an absolute path — got {_PE_ROOT!r}")
    if not root.is_dir():
        sys.exit(f"error: PE_ROOT is not a folder that exists: {_PE_ROOT}")
    return root.resolve()


DATA_ROOT = _data_root()

# The four stages, in the order a job passes through them. A job's folder
# location IS its status — nothing else records it — so these names are
# load-bearing and renaming one means renaming it here and nowhere else.
#
# Written once, on the code side, because that is where the folders always
# exist; the data side takes the same names under its own root.
SELECTION_CODE_DIR = PIPELINE_DIR / "0_selection"
EDIT_CODE_DIR = PIPELINE_DIR / "1_edit"
MARCA_CODE_DIR = PIPELINE_DIR / "2_watermark"
COMPLETED_CODE_DIR = PIPELINE_DIR / "3_delivery"

# P1b: code and data no longer share folder names. The data folders keep their
# v1 names until the data layout changes.
SELECTION_DIR = DATA_ROOT / "0 - selection"
EDIT_DIR = DATA_ROOT / "1 - edit"
MARCA_DIR = DATA_ROOT / "2 - marca dagua"
COMPLETED_DIR = DATA_ROOT / "3 - completed"

# The three that hold Job_NNNN folders. `0 - selection/` holds shoots, not
# jobs — it is the one stage that receives and keeps.
JOB_DIRS = (EDIT_DIR, MARCA_DIR, COMPLETED_DIR)
STAGE_DIRS = (SELECTION_DIR, *JOB_DIRS)

# The two phases inside `1 - edit/`. They hold the stage's *tooling*, never a
# job: a `Job_NNNN/` stays whole in `1 - edit/` with its photo, its `_edit` and
# its `_log` side by side, because stages 2 and 3 find files by name in the job
# folder and splitting it would hide them. Code, so they stay with the code.
EDICAO_DIR = EDIT_CODE_DIR   # phase 1 — one fixed prompt, every photo
RETOQUE_DIR = EDIT_CODE_DIR # phase 3 — one free instruction, one photo

DROP_DIR = SELECTION_DIR / "drop"
LOGOS_DIR = CONFIG_DIR / "logos"
SELETOR_DIR = SELECTION_CODE_DIR

VENV_PY = "./_config/.venv/bin/python"

# The same interpreter, absolute. `VENV_PY` is a *printed* command and is
# relative on purpose — it is what you paste, and it reads as the project root.
# A `subprocess` spawn cannot use it: it would resolve against whatever cwd the
# parent happened to have. `serve.py` runs the stage scripts, so it needs this.
VENV_PY_ABS = CONFIG_DIR / ".venv" / "bin" / "python"


def sandbox() -> bool:
    """True when the data root is a sandbox: `$PE_ROOT/.pe-sandbox` exists.

    The file is the whole mechanism, and it cuts both ways. A data root that
    carries it may be run on the fakes (`fake()`), and may **not** be run for
    real — `fal.py` refuses every call to fal.ai from inside one, so a sandbox
    can never bill. Looked for on every call rather than remembered, so the
    answer is about the folder as it is now.
    """
    return bool(_PE_ROOT) and (DATA_ROOT / SENTINEL).exists()


def fake() -> bool:
    """True under `PE_FAKE=1`: fal.ai and the vision model are local stand-ins.

    **Refused outside a sandbox**, by exiting. `PE_FAKE` is the kind of variable
    that gets exported in a shell and forgotten, and a job run on the fakes
    looks finished — every photo has its `_edit`, the page draws, the gate
    opens — while holding nothing a client can be sent. So the variable alone
    is never enough: the data root has to say it is a sandbox too.

    Only the exact value `1` turns it on.
    """
    if os.environ.get("PE_FAKE") != "1":
        return False
    if not sandbox():
        sys.exit(f"error: PE_FAKE=1 is refused — {DATA_ROOT} is not a sandbox "
                 f"(no {SENTINEL} in $PE_ROOT). Unset PE_FAKE, or point PE_ROOT "
                 "at a sandbox.")
    return True


# Asked once here as well, because every script imports this first: a run told
# to fake a real data root stops before it has read or written anything, rather
# than at whichever line happens to ask — which for a stage that never calls
# fal.ai would be `notify()`, after all the work was done.
fake()


def is_data(p: "Path | str") -> bool:
    """True when `p` is in a data root that is not the repository.

    The question every `rel()` has to ask before it shortens a path — this
    module's, and the ones `cull.py`, `develop.py`, `fetch.py` and `ingest.py`
    keep for themselves. A short path means "from the project root" when a
    person reads it, but a script handed one back resolves it against the *data*
    root. With the roots apart those are two folders, so a shoot or a job must
    never be shortened: it is written out whole, the one spelling that means the
    same place to both.

    Being outside the repository is not the test, and that is the trap. A data
    root can sit *inside* it — a sandbox kept in a subfolder — and then every job
    is under both roots at once. Shortened against the code root there,
    `job.md`'s `**Shoot:**` line names a folder that resolves to nowhere, and
    the job is archived without its `originais/`, saying only that the shoot is
    gone. When one root contains the other, a path belongs to the inner one.
    """
    if DATA_ROOT == CODE_ROOT:
        return False
    full = Path(p).resolve()
    if not full.is_relative_to(DATA_ROOT):
        return False
    return not (full.is_relative_to(CODE_ROOT) and CODE_ROOT.is_relative_to(DATA_ROOT))


def rel(p: "Path | str") -> str:
    """A path as you would type it from the project root. Falls back to the
    absolute path for anything outside the project, rather than emitting the
    `../../..` chain that `Path.relative_to` would need.

    The project root is `CODE_ROOT`, because that is where commands are run
    from. With `PE_ROOT` pointing elsewhere a shoot or a job is always printed
    absolute — see `is_data()` — which is the form that names the same folder
    from any directory, and the one every script accepts back as an argument.
    """
    p = Path(p)
    if is_data(p):
        return str(p if p.is_absolute() else p.resolve())
    try:
        return str(p.resolve().relative_to(CODE_ROOT))
    except ValueError:
        return str(p)


def cmd(script: "Path | str", *args: str) -> str:
    """The command that runs `script`, ready to paste.

    Pass `Path(__file__)` from the calling script — that is what makes the
    printed command track a folder rename for free. Arguments are quoted only
    when they need it, so the common case stays readable.

    The environment is not part of it. A command printed under `PE_ROOT` acts on
    that data root only where the variable is still set, like any other.
    """
    parts = [VENV_PY, f'"{rel(script)}"']
    parts += [a if a.startswith("-") and " " not in a else shlex.quote(a)
              for a in args]
    return " ".join(parts)


def notify(title: str, message: str, sound: bool = True) -> None:
    """Ring and post a macOS notification. Best-effort and always silent on
    failure — this is a courtesy at the end of a 27-minute batch, never
    something a run should die for.

    A batch of 60 photos is ~27 minutes and you will walk away from it. Without
    this the run finishes into an unwatched terminal.

    Does nothing under `fake()`: a run on the stand-ins takes seconds, nobody
    has walked away from it, and a test suite that rings is a test suite that
    gets muted.
    """
    if fake():
        return
    import subprocess
    for argv in (["afplay", "/System/Library/Sounds/Glass.aiff"] if sound else None,
                 ["osascript", "-e",
                  f'display notification {json_str(message)} with title {json_str(title)}']):
        if not argv:
            continue
        try:
            subprocess.run(argv, check=False, timeout=10,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:                       # noqa: BLE001 — a courtesy, never a failure
            pass


def json_str(s: str) -> str:
    """AppleScript string literal. Double quotes and backslashes only."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'
