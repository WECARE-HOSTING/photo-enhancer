#!/usr/bin/env python3
"""The job: its number, its folder, its stage, and the bookkeeping every stage shares.

    import jobs
    job = jobs.resolve("29")                 # jobs/Job_0029_WC-00660-Casa-MAD-Alter
    jobs.require_stage(job, "edit")
    folder = paths.stage_dir(job, "edit")
    todo = [p for p in jobs.photos_in(folder) if not jobs.is_done(folder, p, "_edit")]

**A job is born at intake and never moves.** `fetch.py` calls `create()` the
moment a delivery has arrived, so the photographer's files live inside the job
from the first minute, and every stage after that reads the previous stage's
folder and writes its own. **The stage is the highest-numbered stage folder that
is reached** — `stage_of()` — and nothing else records it: no status file, no
column to keep in step. Every stage folder exists from the job's birth, so a
person sees the whole job's shape at once; one not reached yet holds only the
hidden `.not_reached` marker (`scaffold()`). That is why `enter()` is the only
thing that may reach a stage, and why a stage script calls `require_stage()`
before it touches anything.

`job.md` at the root is the job's card and its whole history: the header
`create()` writes, then one block per thing that happened, appended by `log()`
and never rewritten. Its `**Delivery:**` line is the only one any script parses.
`jobs/index.md` is generated from the folders by `write_index()`, and is what
remembers a job once it is archived on the remote and its folder is gone.

## The photo helpers

Shared **functions**, deliberately not a framework. The two batch stages look
alike but differ where it matters: the edit is network-bound, billed and
non-deterministic and wants threads; the watermark is CPU-bound, free and
deterministic. So each keeps its own `main()`, its own pool and its own printing,
and borrows the bookkeeping from here — each helper takes the stage folder it
should look in.

**Rejecting a photo means deleting its result** — `is_done()` asks the filesystem
whether the file exists, `drop_results()` deletes the rejected ones, and the
ordinary skip rule re-runs exactly those. No retry list, no state file, nothing
that can disagree with the disk.

**The retouch is the exception, and it has to be.** A retouch *edits the
`_edit.jpg`* — the result is the input, so deleting it would destroy what the run
needs. So `pipeline/1_edit/batch.py --rework` passes an explicit list of stems
instead of leaning on the skip rule, and `shelve_result()` renames the old result
aside rather than dropping it. Read `pipeline/1_edit/CONTEXT.md` → "The retouch"
before assuming the delete rule is universal.
"""

from __future__ import annotations

import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate  # noqa: E402
import paths  # noqa: E402

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

# What a delivery counts as a photograph — the same sets `fetch.py` counts with,
# here only to say how many camera files a job holds.
CAMERA_EXTS = IMAGE_EXTS | {
    ".tif", ".tiff", ".heic", ".heif",
    ".nef", ".nrw", ".cr2", ".cr3", ".crw", ".arw", ".srf", ".sr2", ".raf",
    ".orf", ".rw2", ".pef", ".dng", ".srw", ".3fr", ".fff", ".iiq", ".erf",
    ".mos", ".mrw", ".x3f",
}

JOB_RE = re.compile(r"^Job_(\d{4,})_(.+)$")
JOB_MD = "job.md"

# The last job number v1 minted. v2 counts on from it, so a number never means
# two different deliveries across the two systems.
LAST_V1_JOB = 28

# The suffix of a stage folder being built. `stage_of()` never sees one — it is
# not a stage folder's name — so a half-built stage cannot look finished.
PARTIAL = ".partial"
# Inside a stage folder made ahead of time, so a person sees every stage of the
# job from the start: the stage is not reached while this file is in it. Hidden,
# so Finder shows the folder empty. Only `scaffold()` writes it, only `enter()`
# removes it.
NOT_REACHED = ".not_reached"
# What may sit in a stage folder that is not reached yet: the marker, and what
# Finder drops into a folder somebody opened.
PLACEHOLDER_FILES = (NOT_REACHED, ".DS_Store")

# What marks a file as a result rather than a source.
#   `_edit`     the fal.ai output, the edit stage
#   `_final`    the watermarked deliverable, the watermark stage
#
# `_final` is the one that must never be forgotten — a `_final.jpg` that is not
# recognised as a result is read as a source photo and **sent to the paid API**.
RESULT_MARKERS = ("_edit", "_final")

DELIVERY_RE = re.compile(r"^\*\*Delivery:\*\* (.+)$", re.M)
BORN_RE = re.compile(r"^\*\*Born:\*\* (.+)$", re.M)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- the folder

def slug(name: str) -> str:
    """The folder-safe form of a delivery's name: `WC-00660 - Casa MAD Alter` ->
    `WC-00660-Casa-MAD-Alter`.

    ASCII only, accents stripped rather than dropped (`Suíte` -> `Suite`), and any
    run of characters outside `A-Z a-z 0-9 .` — a hyphen included, so ` - ` does
    not become `---` — becomes one `-`. A folder name that needs no quoting is one
    that survives a shell, a zip, a Drive download and a URL. The display name is
    kept verbatim in `job.md`; this is only the folder.
    """
    ascii_ = (unicodedata.normalize("NFKD", name)
              .encode("ascii", "ignore").decode("ascii"))
    out = re.sub(r"[^A-Za-z0-9.]+", "-", ascii_).strip("-")
    return out[:60].strip("-") or "job"


def all_jobs() -> "list[Path]":
    """Every job folder in `jobs/`, by number. Never a dot-folder: `.incoming`
    and `.trash` hold things that are not, or are no longer, jobs."""
    if not paths.JOBS_DIR.is_dir():
        return []
    found = [p for p in paths.JOBS_DIR.iterdir()
             if p.is_dir() and not p.name.startswith(".") and JOB_RE.match(p.name)]
    return sorted(found, key=lambda p: (number(p), p.name))


def number(job: Path) -> int:
    return int(JOB_RE.match(Path(job).name).group(1))


def short(job: Path) -> str:
    """`Job_0029` — what a person calls it, without the delivery's name."""
    return f"Job_{JOB_RE.match(Path(job).name).group(1)}"


def resolve(token: "str | int") -> Path:
    """The job a person named: `29`, `0029`, `Job_0029`, or the full folder name.

    Anything else, or a number two folders share, exits with every job and its
    stage — the list a person needs to try again.
    """
    t = Path(str(token)).name                    # a path to the folder works too
    m = re.fullmatch(r"(?:Job_)?(\d+)", t)
    jobs = all_jobs()
    if m:
        found = [j for j in jobs if number(j) == int(m.group(1))]
    else:
        found = [j for j in jobs if j.name == t]
    if len(found) == 1:
        return found[0]
    why = (f"error: {len(found)} folders share the number {token}: "
           + ", ".join(j.name for j in found) + " — rename one of them by hand"
           if found else f"error: no job {str(token)!r}")
    asked = token_number(token)
    row = index_row(asked) if asked is not None and not found else None
    if row and len(row["cells"]) > 5 and row["cells"][3] == ARCHIVED:
        # Not on this disk because it was delivered: say where it is, and the one
        # command that brings it back — a person's decision, like every move.
        n = row["number"]
        why = (f"error: Job_{n:04d} is archived — on the remote, not on this disk: "
               f"{where(row['cells'][5])}\n       to work on it again: "
               f"{paths.cmd('restore', n)}   (HUMAN ONLY)")
    lines = [why]
    if jobs:
        lines.append("       jobs here:")
        lines += [f"         {short(j)}  {stage_of(j) or '—':<10}  {delivery_name(j)}"
                  for j in jobs]
    else:
        lines.append(f"       there are no jobs yet — {paths.cmd('fetch', '--name', 'NAME')}")
    sys.exit("\n".join(lines))


def token_number(token: "str | int") -> "int | None":
    """The number in what a person typed for a job — `29`, `0029`, `Job_0029`, the
    full folder name, or a path to it — or None. For a job that may have no folder
    here (an archived one), where `resolve()` would refuse."""
    t = Path(str(token)).name
    m = re.fullmatch(r"(?:Job_)?(\d+)", t) or JOB_RE.match(t)
    return int(m.group(1)) if m else None


def next_number(remote_names: "tuple[str, ...] | list[str]" = ()) -> int:
    """The number the next job gets: one past every number already used.

    Local folders, the index's rows — which remember jobs whose folder has gone —
    and any folder names a caller read off the remote, and never below v1's last.
    """
    used = [number(j) for j in all_jobs()]
    used += [r["number"] for r in index_rows()]
    used += [int(m.group(1)) for n in remote_names
             if (m := re.match(r"Job_(\d+)", Path(n).name))]
    return max(used + [LAST_V1_JOB]) + 1


def create(display_name: str, source_desc: str, built_source: Path,
           remote_names: "tuple[str, ...] | list[str]" = ()) -> Path:
    """Mint a number and make the job around a delivery that has already arrived.

    `built_source` is the folder the delivery was gathered in; it becomes the
    job's `0_selection/source/`, by rename — the photographs never exist in two
    places, and never in a job folder that is not finished being made. If
    anything fails once the job folder exists, the delivery goes back where it
    was and the empty folder is removed: an interrupted creation leaves the
    delivery, never half a job. `remote_names` are the folders on the remote,
    for `next_number()`.
    """
    paths.JOBS_DIR.mkdir(exist_ok=True)
    for _ in range(5):
        n = next_number(remote_names)
        job = paths.JOBS_DIR / f"Job_{n:04d}_{slug(display_name)}"
        job.mkdir()                   # an existing folder is a refusal, never a merge
        # Two fetches minting at once would both see the same free number and,
        # with different names, both succeed. The loser steps back and goes again.
        if [j for j in all_jobs() if number(j) == n and j != job]:
            job.rmdir()
            continue
        break
    else:
        sys.exit("error: could not mint a job number — another fetch keeps taking it")

    build = job / (paths.STAGE_FOLDERS["selection"] + PARTIAL)
    try:
        (job / JOB_MD).write_text(
            f"# {short(job)} — {display_name}\n\n"
            f"**Delivery:** {display_name}\n"
            f"**Born:** {now()}\n"
            f"**Source:** {source_desc}\n", encoding="utf-8")
        build.mkdir()
        Path(built_source).rename(build / "source")
        enter(job, "selection", build=build)
        scaffold(job)
    except BaseException:
        for src in (build / "source", paths.stage_dir(job, "selection") / "source"):
            if src.exists() and not Path(built_source).exists():
                src.rename(built_source)
        for d in (build, *(paths.stage_dir(job, s) for s in paths.STAGES)):
            (d / NOT_REACHED).unlink(missing_ok=True)
            try:
                d.rmdir()
            except OSError:
                pass
        (job / JOB_MD).unlink(missing_ok=True)
        try:
            job.rmdir()
        except OSError:
            pass
        raise
    return job


# ------------------------------------------------------------------ the stage

def reached(job: Path, stage: str) -> bool:
    """Whether the job has entered `stage`: its folder exists and holds no
    `.not_reached` marker. Every test of "has the job got this far" asks this,
    never `is_dir()` — the folder of a stage not reached exists too."""
    d = paths.stage_dir(job, stage)
    return d.is_dir() and not (d / NOT_REACHED).exists()


def stage_of(job: Path) -> "str | None":
    """The highest stage the job has reached, or None.

    A `*.partial` folder is not a stage folder's name, so a stage still being
    built is invisible here until it is renamed into place.
    """
    for stage in reversed(paths.STAGES):
        if reached(job, stage):
            return stage
    return None


def scaffold(job: Path) -> None:
    """Make the folder of every stage the job has not reached, each holding only
    the hidden marker, so the job shows all its stages from the start. Called at
    birth, after every advance and after a restore; harmless to repeat."""
    at = stage_of(job)
    have = -1 if at is None else paths.STAGES.index(at)
    for stage in paths.STAGES[have + 1:]:
        d = paths.stage_dir(job, stage)
        d.mkdir(exist_ok=True)
        (d / NOT_REACHED).touch()


def _clear_placeholder(dest: Path) -> None:
    """Remove a not-reached stage folder so a built one can be renamed into its
    place. Refuses, naming the files, when somebody put something in it."""
    if not dest.is_dir():
        return
    extra = sorted(p.name for p in dest.iterdir() if p.name not in PLACEHOLDER_FILES)
    if extra:
        sys.exit(f"error: {paths.rel(dest)} is a stage not reached yet, but holds "
                 f"{', '.join(extra[:5])} — move those out, then run the command again.")
    for name in PLACEHOLDER_FILES:
        (dest / name).unlink(missing_ok=True)
    dest.rmdir()


def enter(job: Path, stage: str, build: "Path | None" = None) -> Path:
    """Create the job's folder for `stage` — the only code that ever does.

    Refuses unless `stage` is exactly the next one: a job cannot skip a stage or
    enter one twice. With `build`, a sibling folder already filled, that folder
    is renamed into place, which is atomic — the stage appears whole or not at
    all. Records the advance in `job.md` and the index.
    """
    at = stage_of(job)
    have = -1 if at is None else paths.STAGES.index(at)
    if stage not in paths.STAGES or paths.STAGES.index(stage) != have + 1:
        sys.exit(f"error: {short(job)} is at {at or 'no stage'} and cannot enter "
                 f"{stage!r} — a job enters only the stage after the one it is at.")
    dest = paths.stage_dir(job, stage)
    if build is not None:
        _clear_placeholder(dest)
        Path(build).rename(dest)
    else:
        dest.mkdir(exist_ok=True)
        (dest / NOT_REACHED).unlink(missing_ok=True)
    log(job, f"Entered {stage}")
    scaffold(job)
    write_index()
    return dest


def require_stage(job: Path, stage: str) -> Path:
    """Exit 2, naming where the job really is and what applies there, unless the
    job is at `stage`. Returns the stage folder when it is."""
    if stage not in paths.STAGES:
        raise ValueError(f"{stage!r} is not one of {paths.STAGES}")
    at = stage_of(job)
    if at != stage:
        st = status(job)
        how = (f"the command for that stage is {st['next']}" if st["next"]
               else st["say"])
        print(f"error: {short(job)} is at {at or 'no stage'}, not {stage}; {how}",
              file=sys.stderr)
        sys.exit(2)
    return paths.stage_dir(job, stage)


# --------------------------------------------------------------------- job.md

def _card(job: Path) -> str:
    try:
        return (Path(job) / JOB_MD).read_text(encoding="utf-8")
    except OSError:
        return ""


def delivery_name(job: Path) -> str:
    """The delivery's name as the photographer's side wrote it — `job.md`'s
    `**Delivery:**` line, the one line any script parses out of it. Falls back to
    the folder's slug, so a job whose card was damaged still has a title."""
    found = DELIVERY_RE.search(_card(job))
    if found:
        return found.group(1).strip()
    m = JOB_RE.match(Path(job).name)
    return m.group(2) if m else Path(job).name


def born(job: Path) -> str:
    found = BORN_RE.search(_card(job))
    return found.group(1).strip() if found else ""


def log(job: Path, title: str, lines: "list[str] | tuple[str, ...]" = ()) -> None:
    """Append one `## <title> <stamp>` block to `job.md`. Never rewrites it."""
    body = "\n".join(lines)
    with (Path(job) / JOB_MD).open("a", encoding="utf-8") as fh:
        fh.write(f"\n## {title} {now()}\n" + (f"\n{body}\n" if body else ""))


def log_run(job: Path, lines: "list[str]") -> None:
    """Append one run block to `job.md`: `## Run <stamp>` and a bullet a line."""
    log(job, "Run", [f"- {l}" for l in lines])


# ------------------------------------------------------------------ the index

INDEX_HEAD = """# Jobs

_Generated by `pipeline/shared/jobs.py` whenever a job is created, changes
stage, is archived or is restored — edits here are overwritten. A row for a job
with a folder here is rebuilt from that folder; a row with no folder is carried
over as it was, which is how an archived job is remembered._

| Job | Delivery | Born | Stage | Photos | Where |
|---|---|---|---|---|---|
"""

# The Stage cell of a job that lives on the remote now. Not a stage: no folder
# says it, only the index row `deliver.archive()` writes before the local copy goes.
ARCHIVED = "archived"


def index_rows() -> "list[dict]":
    """The index's job rows: `number`, `cells`, and the `line` itself."""
    try:
        text = paths.INDEX.read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        if not (line.startswith("|") and line.rstrip().endswith("|")):
            continue
        cells = [c.strip() for c in line.strip()[1:-1].split("|")]
        m = re.search(r"\bJob_(\d{4,})\b", cells[0]) if cells else None
        if m:
            out.append({"number": int(m.group(1)), "cells": cells, "line": line})
    return out


def index_row(n: int) -> "dict | None":
    """The index's row for job number `n`, if it has one."""
    return next((r for r in index_rows() if r["number"] == n), None)


def archived_row(job: Path, place: str) -> str:
    """The index row of a job that is on the remote and about to leave this disk.

    `place` is the Drive folder's link when the remote gave one, written as a
    link named after the folder; otherwise where the copy is (`pe-drive:Job_...`,
    or a folder in tests), as code.
    """
    cell = (f"[{job.name}]({place})" if place.startswith("https://")
            else f"`{gate.cell(place)}`")
    return (f"| {short(job)} | {gate.cell(delivery_name(job))} | {born(job)} | "
            f"{ARCHIVED} | {_photos(job)} | {cell} |")


def where(cell: str) -> str:
    """What a Where cell points at: the link of `[name](link)`, the text of
    `` `text` ``, else the cell as it is."""
    m = re.fullmatch(r"\[[^\]]*\]\((\S+)\)", cell) or re.fullmatch(r"`(.+)`", cell)
    return m.group(1) if m else cell


def _photos(job: Path) -> int:
    edit = paths.stage_dir(job, "edit")
    if reached(job, "edit"):
        return len(photos_in(edit))
    return _camera_files(job)


def _camera_files(job: Path) -> int:
    src = paths.stage_dir(job, "selection") / "source"
    if not src.is_dir():
        return 0
    return sum(1 for p in src.rglob("*")
               if p.is_file() and p.suffix.lower() in CAMERA_EXTS)


def write_index(archived: "dict[int, str] | None" = None) -> None:
    """Rewrite `jobs/index.md`: one row per job folder, rebuilt from disk, plus
    the rows of jobs that have no folder here, carried over verbatim. Through a
    temporary and `os.replace`, so a reader never sees half a table.

    `archived` maps a number to the row `archived_row()` made for it, written in
    place of that job's own: `deliver.archive()` records a job as archived while
    its folder is still here, before the delete — after it, the row is carried."""
    if not paths.JOBS_DIR.is_dir():
        return
    archived = archived or {}
    local = {number(j): j for j in all_jobs()}
    rows = [(r["number"], r["line"]) for r in index_rows()
            if r["number"] not in local and r["number"] not in archived]
    for n, j in local.items():
        rows.append((n, archived.get(n) or
                     f"| {short(j)} | {gate.cell(delivery_name(j))} | {born(j)} | "
                     f"{stage_of(j) or '—'} | {_photos(j)} | [on disk]({j.name}/) |"))
    rows += [(n, line) for n, line in archived.items() if n not in local]
    rows.sort(key=lambda r: r[0])
    scratch = paths.INDEX.with_name(paths.INDEX.name + ".new")
    try:
        scratch.write_text(INDEX_HEAD + "".join(f"{line}\n" for _, line in rows),
                           encoding="utf-8")
        os.replace(scratch, paths.INDEX)
    finally:
        scratch.unlink(missing_ok=True)


# ----------------------------------------------------------------- the status

def _sent_back(folder: Path, known: "set[str]") -> "list[str]":
    """The photos a stage folder's `gate.txt` sends back, as source stems."""
    try:
        marks = gate.parse(folder / gate.NAME)
    except ValueError:                  # Rich Text, or a line in neither form —
                                        # the stage script says so
        return []
    return [k for m in marks
            if m.back and (k := strip_result(Path(m.key).stem)) in known]


def status(job: Path) -> dict:
    """Where the job is, what it holds, and the one command that comes next.

    Every answer is read off the files, the same way the stage scripts decide:
    a photo without an `_edit` is still to edit, a `redo` line in `gate.txt` is
    a photo going back.

    `tag` says who may start the next command and what it costs: `PAID` spends
    money at fal.ai, `cents` spends a little, `HUMAN` is a decision only a person
    makes, `free` is local.
    """
    if str(paths.SELECTION_CODE_DIR) not in sys.path:
        sys.path.insert(0, str(paths.SELECTION_CODE_DIR))
    import rooms                        # noqa: E402 — the owner of the catalogue's name

    n, at = number(job), stage_of(job)
    sel, edit, wm, dl = (paths.stage_dir(job, s) for s in paths.STAGES)
    counts: "dict[str, int]" = {}
    if (sel / "source").is_dir():
        counts["camera files"] = _camera_files(job)
    if (sel / gate.PICKS).exists():
        counts["picks"] = len(gate.picks(sel)[0])
    photos = photos_in(edit) if reached(job, "edit") else []
    if reached(job, "edit"):
        counts["photos"] = len(photos)
        counts["edits"] = sum(1 for p in photos if is_done(edit, p, "_edit"))
    if at == "watermark":
        counts["marked"] = sum(1 for p in photos if is_done(wm, p, "_final"))
    if reached(job, "delivery"):
        counts["finals"] = sum(1 for p in dl.iterdir()
                               if p.is_file() and "_final" in p.stem)

    nxt, tag, say = "", "", ""
    known = {p.stem for p in photos}
    if at == "selection":
        if not (sel / rooms.CATALOG_NAME).exists():
            nxt, tag, say = paths.cmd("select", n), "cents", "build the contact sheet"
        elif not (sel / gate.PICKS).exists():
            nxt, tag, say = (paths.cmd("open", n), "free",
                             "tick your picks on the page, then save them")
        else:
            nxt, tag, say = (paths.cmd("develop", n), "HUMAN",
                             "turn your picks into the edit stage")
    elif at == "edit":
        todo = counts["photos"] - counts["edits"]
        back = _sent_back(edit, known)
        if todo:
            nxt, tag, say = (paths.cmd("edit", n), "PAID",
                             f"{todo} photo(s) without an edit")
        elif back:
            nxt, tag, say = (paths.cmd("edit", n, "--rework"), "PAID",
                             f"{len(back)} photo(s) marked to redo in {gate.NAME}")
        else:
            nxt, tag, say = (paths.cmd("approve", n), "HUMAN",
                             f"after you review the page: {paths.cmd('open', n)}")
    elif at == "watermark":
        todo = sum(1 for p in photos if is_done(edit, p, "_edit")) - counts["marked"]
        back = _sent_back(wm, known)
        if todo > 0:
            nxt, tag, say = (paths.cmd("mark", n), "free",
                             f"{todo} photo(s) without the mark")
        elif back:
            nxt, tag, say = (paths.cmd("mark", n, "--rework"), "free",
                             f"{len(back)} photo(s) marked to redo in {gate.NAME}")
        else:
            nxt, tag, say = (paths.cmd("approve", n), "HUMAN",
                             f"after you check the mark on the page: "
                             f"{paths.cmd('open', n)}")
    elif at == "delivery":
        # Approved and not archived: the upload failed, or never ran. Either way
        # the same command finishes it — it is idempotent.
        nxt, tag, say = (paths.cmd("upload", n), "free",
                         "approved, not yet on the remote — upload, check, then delete here")
    else:
        say = "no stage folder — an interrupted creation? Nothing here to run"
    return {"job": job, "number": n, "short": short(job), "stage": at,
            "delivery": delivery_name(job), "counts": counts,
            "next": nxt, "tag": tag, "say": say}


def away(row: dict) -> dict:
    """The status of a job the index remembers and this disk has no folder for:
    archived on the remote, or gone — moved or deleted by hand."""
    n, cells = row["number"], row["cells"] + [""] * 6
    st = {"job": None, "number": n, "short": f"Job_{n:04d}", "stage": cells[3] or "?",
          "delivery": cells[1], "counts": {}, "next": "", "tag": "", "say": ""}
    if cells[4].isdigit():
        st["counts"]["photos"] = int(cells[4])
    if cells[3] == ARCHIVED:
        st.update(next=paths.cmd("restore", n), tag="HUMAN",
                  say="only to work on it again: back to watermark, from the remote")
        st["counts"]["on the remote"] = where(cells[5])
    else:
        st["say"] = (f"index.md has it at {cells[3] or '?'}, and there is no folder for it "
                     f"here — moved or deleted by hand? {paths.cmd('check')}")
    return st


def status_lines(job: "Path | int | None" = None) -> "list[str]":
    """`./pe status`: every job (or one), its stage, what it holds, what is next.

    Every job means the folders here and the jobs the index remembers without
    one — archived, or gone — all in number order. One job may be a folder, or a
    number: the way to ask about a job that has no folder here."""
    if isinstance(job, int):
        here = [j for j in all_jobs() if number(j) == job]
        row = index_row(job)
        if not here and row is None:
            return []
        job = here[0] if here else None
        entries = [status(job)] if job is not None else [away(row)]
        one = True
    else:
        one = job is not None
        local = [job] if one else all_jobs()
        entries = [status(j) for j in local]
        if not one:
            numbers = {number(j) for j in local}
            entries += [away(r) for r in index_rows() if r["number"] not in numbers]
            entries.sort(key=lambda st: st["number"])
    out: "list[str]" = []
    for st in entries:
        counts = " · ".join(f"{v} {k}" if isinstance(v, int) else f"{k}: {v}"
                            for k, v in st["counts"].items())
        out += [f"{st['short']} · {st['delivery']} · {st['stage'] or 'no stage'}",
                f"  {counts or 'nothing in it yet'}"]
        if st["next"]:
            out.append(f"  next: {st['next']}   {st['tag']} · {st['say']}")
        else:
            out.append(f"  {st['say']}")
        if not one:
            out.append("")
    if not one:
        if not out:
            out = [f"No jobs yet. Put a delivery in {paths.rel(paths.INBOX_DIR)}/ and run:",
                   f"  {paths.cmd('fetch', '--name', 'NAME')}", ""]
        stray = (sorted(p.name for p in paths.INCOMING.iterdir() if not p.name.startswith("."))
                 if paths.INCOMING.is_dir() else [])
        if stray:
            out += [f"{paths.rel(paths.INCOMING)}/ holds {len(stray)} delivery(ies) that "
                    "never became a job: " + ", ".join(stray), ""]
        while out and not out[-1]:
            out.pop()
    return out


# -------------------------------------------------------------- the photos

def photos_in(job: Path) -> "list[Path]":
    """Source photos only, in one stage folder. A result is not an input."""
    return sorted(p for p in job.iterdir()
                  if p.is_file() and p.suffix.lower() in IMAGE_EXTS
                  and not any(m in p.stem for m in RESULT_MARKERS))


def strip_result(stem: str) -> str:
    """`LIVING_01_0001_edit` -> `LIVING_01_0001`. Unchanged if it is not a result."""
    for m in RESULT_MARKERS:
        if m in stem:
            return stem.split(m)[0]
    return stem


def photo_count(job: Path) -> int:
    """How many photographs a folder holds, counted by identity rather than file
    — a folder holding only results still holds those photographs."""
    return len({strip_result(p.stem) for p in job.iterdir()
                if p.is_file() and p.suffix.lower() in IMAGE_EXTS})


def result_of(job: Path, photo: Path, suffix: str) -> "Path | None":
    """This photo's result in this folder, if it has one.

    Two names are accepted because `NUM_IMAGES` decides which gets written: one
    image is `<name><suffix>.jpg`, and two or three — which is what you set while
    tuning the prompt — are `<name><suffix>_1.jpg`.
    """
    for candidate in (f"{photo.stem}{suffix}.jpg", f"{photo.stem}{suffix}_1.jpg"):
        p = job / candidate
        if p.exists():
            return p
    return None


def is_done(job: Path, photo: Path, suffix: str) -> bool:
    return result_of(job, photo, suffix) is not None


def pairs_in(job: Path, suffix: str) -> "tuple[list[tuple[Path, Path]], list[str]]":
    """(source, result) for every photo that has one, plus the stems that do not."""
    pairs, missing = [], []
    for p in photos_in(job):
        got = result_of(job, p, suffix)
        (pairs.append((p, got)) if got else missing.append(p.stem))
    return pairs, missing


def drop_results(job: Path, stems: "list[str]", suffix: str,
                 also: "tuple[str, ...]" = ()) -> int:
    """Delete the rejected results so the skip rule runs those photos again.

    `also` names extra per-photo files this stage owns — the edit stage passes
    `("_log.md",)` because the fal receipt describes the run being discarded.
    The watermark stage passes nothing: the `_log.md` belongs to the edit stage
    and deleting it would destroy the only record of which prompt produced the
    image, with no way to rewrite it from there.
    """
    removed = 0
    for stem in stems:
        targets = sorted(job.glob(f"{stem}{suffix}*.jpg"))
        targets += [job / f"{stem}{s}" for s in also]
        for p in targets:
            if p.exists():
                p.unlink()
                removed += 1
    return removed


SHELVED_RE = re.compile(r"_edit_r\d+\.jpg$", re.I)


def shelve_result(job: Path, photo: Path, suffix: str,
                  current: "Path | None" = None) -> "Path | None":
    """Rename this photo's current result aside, keeping it. Returns the new path.

    The counterpart to `drop_results()`, for the one place where a rejected result
    must not be deleted: a retouch edits the `_edit.jpg`, so the previous edit is
    both the thing being replaced and the only way back if the retouch fixes what
    you asked and breaks something else. Renaming makes that undo a free rename
    instead of another paid run.

    **Pass `current` when you know which file you are replacing.** `result_of()`
    prefers `<stem>_edit.jpg` over `<stem>_edit_1.jpg`, so a folder that has both —
    which happens after a run at `NUM_IMAGES > 1` followed by one at 1 — would
    otherwise shelve one file while the caller overwrites the other, losing the
    second and keeping a stale copy of the first.

    `_edit_r1`, `_edit_r2`… — never `_edit_1`, which is what `NUM_IMAGES > 1`
    writes and what `result_of()` looks for. The two must not collide.

    Returns None when there was nothing to shelve, which is not an error: a
    retouch of a photo whose edit went missing still has work to do.
    """
    current = current or result_of(job, photo, suffix)
    if current is None or not current.exists():
        return None
    n = 1
    while (job / f"{photo.stem}{suffix}_r{n}.jpg").exists():
        n += 1
    dest = job / f"{photo.stem}{suffix}_r{n}.jpg"
    current.rename(dest)
    return dest


def drop_shelved(job: Path) -> int:
    """Delete every shelved edit in the folder. Returns how many went.

    Called by the approval of the edit: the versions exist so a human can choose
    between retouch rounds, and once the job has moved on there is nothing left to
    choose. Without this every delivered job would carry 2K images nobody will
    ever open. What happened is still in `gate.md` and in each `_log.md`.

    Matched by regex rather than by glob so that a hand-named file like
    `LIVING_01_0001_edit_red.jpg` is never swept up by a `*_edit_r*.jpg` pattern.
    """
    removed = 0
    for p in sorted(job.glob("*_edit_r*.jpg")):
        if SHELVED_RE.search(p.name):
            p.unlink()
            removed += 1
    return removed


def failure_summary(errors: "list[str]") -> str:
    """One line when a batch failed wholesale rather than photo by photo.

    Sixty identical failures is a key, a quota or an outage — not sixty photo
    problems — and telling someone to "re-run to retry just those" would burn
    another half hour and more money failing the same way.
    """
    if len(errors) < 2:
        return ""
    kinds = {e.split(":", 1)[0].strip() for e in errors}
    if len(kinds) > 1:
        return ""
    return (f"all {len(errors)} failed with the same error ({kinds.pop()}) — this "
            "is not a photo problem.\n            Check the FAL_KEY and fal.ai's "
            "status before running again.")
