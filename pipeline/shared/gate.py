#!/usr/bin/env python3
"""What the three gate pages share, and the format they hand work back in.

    import gate
    payload = gate.frame("edit", folder, ..., commands={"open": reopen, ...})
    payload.update(rooms=..., items=...)
    gate.write_page(folder, payload)

Three pages ask a human for a decision, each a `review.html` in its own stage
folder: selection (which photos), edit (is the edit right), watermark (is the
logo right). Their layouts genuinely differ — a contact sheet, a before/after
pair, a corner of each photo at true pixels — and all three are drawn by one
script and one stylesheet, `ui/ui.js` and `ui/ui.css`, from a payload the stage
builds. This module assembles the page and owns the wire format; the stage owns
what goes into its payload.

## The wire format

Every decision comes back as one file beside the page: `gate.txt`. Stage 0 keeps
`picks.txt` — a positive list of 63 out of 307 is not the same statement as
"these 3 of 63 go back" — but both are read by `parse()`.

A page opened from the disk cannot write that file, so it puts the text on your
clipboard and you paste it. A page opened from `pipeline/shared/serve.py` sends the same
text to the server, which writes it for you and can run the next command. Both
routes exist on every page and produce the same bytes: the producing function in
`ui.js` is the same one either way, and nothing composes a file of its own. See
"the page", below.

The one-click route exists only on the served page, so a page opened from the disk
**says so** — a band at the top naming `Open.command`, the double-clickable
launcher this module writes beside every page, which reopens it served. The band
and the launcher are one pair on purpose: see `frame()`.

    redo LIVING_01_0002     # the sofa came out with a plastic texture
    note KITCHEN_01_0001    # the counter got brighter than I wanted, but it passes

`redo` sends a photo back; `note` keeps it and records the sentence. Each line
says which one in a word. The grammar before it read a bare name as *send it
back* and `+NAME` as *keep it*, so a request typed with the wrong one was quietly
read as the other — now any other line is an error that names itself.

Four things make it survive contact with a real Mac:

1. **Every run pre-creates `gate.txt`** with its instructions inside. Telling
   someone to paste into a file that does not exist means TextEdit, and TextEdit
   defaults to RTF — you get `gate.txt.rtf` full of `{\\rtf1\\ansi` and an error
   saying "no gate.txt", which points at the wrong problem. Against a file that
   already exists, `open -e` gives plain text and the job is ⌘A ⌘V ⌘S.
2. **The button copies the whole file, not the changes.** Pasting twice is then
   harmless; a delta would silently double every record.
3. **RTF is rejected by name**, with the fix in the message.
4. **The page is pre-filled from `gate.txt`**, so notes survive closing the tab —
   no `localStorage`, which Safari refuses under `file://` anyway.
"""

from __future__ import annotations

import base64
import html
import json
import os
import re
import shlex
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402  — the only speller of a stage command, for the launcher

NAME = "gate.txt"
RECORD = "gate.md"
PICKS = "picks.txt"
LAUNCHER = "Open.command"

# The page, named in one place. Every stage writes it into its own folder under
# this one name; each stage's own writer holds the layout. Named here so a script
# can point at a sibling stage's page in a message without importing it —
# `develop.py` telling you where `picks.txt` comes from, for one.
PAGE = "review.html"

# The two words a `gate.txt` line starts with: `redo NAME # sentence` sends the
# photo back, `note NAME # sentence` keeps it and records the sentence. Spelled
# here and nowhere else — the pages are handed them in their payload's tokens
# (`frame()`), so what a page writes and what `parse()` reads cannot drift apart.
REDO, NOTE = "redo", "note"

# Options a comment may carry, e.g. `# ink=light`. Stripped out of the text the
# human sees again, and handed to the stage as instructions for the re-run.
# They apply to that run only — the resulting file on disk IS the persistence,
# so nothing has to read a log back to honour them. The values each one takes
# belong to the stage that honours it (`ink`: the watermark's inks).
OPTIONS = ("ink", "glow")
OPT_RE = re.compile(r"\b(" + "|".join(OPTIONS) + r")=([A-Za-z_-]+)", re.I)


@dataclass
class Mark:
    key: str                      # stem, or a source filename at stage 0
    back: bool                    # True = redo it; False = keep, comment only
    comment: str = ""
    opts: "dict[str, str]" = field(default_factory=dict)


# --------------------------------------------------------------- reading back

def parse(path: Path) -> "list[Mark]":
    """Read a pasted `gate.txt` into its marks, one per photograph it names.

    Every line that is not blank and not a `#` comment is `redo NAME # sentence`
    or `note NAME # sentence`, the sentence optional. Forgiving about everything
    else that gets pasted — any run of spaces or tabs, the word in capitals, a
    bare stem, a whole filename, a `_edit.jpg` or a path are all the same photo,
    and rejecting one on a formality helps nobody. The caller resolves keys
    against real files and decides what one that names nothing means.

    **Any other line is an error**, raised with its line number and both forms.
    The grammar this replaced read a bare name as "send it back" and `+NAME` as
    "keep it", and a request written with the wrong one went through as the other
    without a word.
    """
    if not path.exists():
        return []
    raw = path.read_text(encoding="utf-8", errors="replace")

    # The TextEdit trap. Say what happened, not "the file is missing".
    if raw.lstrip().startswith("{\\rtf"):
        raise ValueError(
            f"{path.name} was saved as Rich Text, not plain text.\n"
            "       In TextEdit: Format -> Make Plain Text "
            "(⇧⌘T), save again,\n       and re-run. The file must be plain "
            "text or none of it can be read.")

    marks: "list[Mark]" = []
    bad: "list[tuple[int, str]]" = []
    for n, line in enumerate(raw.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # The comment comes off first — the live bug this fixes: without it,
        # Path(...).stem kept the whole line and the photo was silently never
        # reworked.
        body, _, note = line.partition("#")
        note = note.strip()
        words = body.split(None, 1)
        verb = words[0].lower() if words else ""
        key = words[1].strip() if len(words) > 1 else ""
        if verb not in (REDO, NOTE) or not key:
            bad.append((n, line))
            continue

        opts = {m.group(1).lower(): m.group(2).lower() for m in OPT_RE.finditer(note)}
        if opts:
            # Cutting the token out of the middle of a sentence leaves the
            # punctuation from both sides of it touching: "gone, ink=light.
            # redo it" became "gone, . redo it". Collapse the pair to the first
            # mark, squeeze the whitespace, then tidy the ends.
            note = OPT_RE.sub("", note)
            note = re.sub(r"([,;.·])(?:\s*[,;.·])+", r"\1", note)
            note = re.sub(r"\s{2,}", " ", note).strip(" ·,;.")
        marks.append(Mark(key=key, back=verb == REDO, comment=note, opts=opts))

    if bad:
        shown = "".join(f"\n         line {n}: {text}" for n, text in bad[:6])
        more = f"\n         … and {len(bad) - 6} more" if len(bad) > 6 else ""
        raise ValueError(
            f"{path.name} has {len(bad)} line(s) that are neither form:{shown}{more}\n"
            "       Every line names one photo, one of two ways:\n"
            f"         {REDO} NAME   # what to change — the photo goes back\n"
            f"         {NOTE} NAME   # a remark — the photo stays as it is")
    return marks


# How `picks.txt` joins the frames of a bracket into one photograph, and the lines
# the contact sheet writes above its picks. Both go to the page in its payload:
# `picks()` below is the reader, the sheet is the writer.
BRACKET = "+"
PICKS_HEADER = ("# picks.txt — one scene per line, in gallery order.\n"
                '# A "+" joins the frames of a bracket into one photo.\n'
                '# After a "#" is a comment, and it goes into the job record.\n')


def picks(shoot: Path) -> "tuple[list[list[str]], dict[str, str]]":
    """Read stage 0's `picks.txt` into (scenes, note by first frame).

    The grammar `parse()` cannot serve: a scene is one or more source filenames
    joined by `+` (a bracket collapsing into one photograph), and the statement is
    positive — these 63 of 307 are in. A trailing `#` is a comment, not part of a
    filename; without that split, one sentence on the sheet used to make
    `develop.resolve()` fail to find the file and kill the whole hand-off.

    **Missing or empty is not an error here.** `develop.read_picks()` wraps this
    with the `sys.exit` it needs, because a hand-off with no picks has nothing to
    do; `cull.py` calls it to pre-tick the sheet and a shoot nobody has ticked yet
    is the normal case.
    """
    path = Path(shoot) / PICKS
    if not path.exists():
        return [], {}
    scenes: "list[list[str]]" = []
    notes: "dict[str, str]" = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        body, _, note = line.partition("#")
        frames = [f.strip() for f in body.split(BRACKET) if f.strip()]
        if frames:
            scenes.append(frames)
            if note.strip():
                notes[frames[0]] = note.strip()
    return scenes, notes


def stub(page: str, job: str) -> str:
    """The empty `gate.txt` a run leaves ready to be pasted over."""
    return f"""# {NAME} — {job}
#
# Paste here what the page {page} copied (⌘A ⌘V ⌘S — replace everything).
# One line per photo you have something to say about:
#
#    {REDO} NAME       # why it is going back
#    {NOTE} NAME       # it stays, but record this
#
# Blank lines and lines starting with # are ignored. The script folds this
# file into {RECORD} and deletes it — the record lives there, not here.
"""


def ensure_stub(job_dir: Path, page: str, job: str) -> Path:
    """Create `gate.txt` if it is not there. Never overwrites a pasted one."""
    path = Path(job_dir) / NAME
    if not path.exists():
        path.write_text(stub(page, job), encoding="utf-8")
    return path


# ------------------------------------------------------------ the audit trail
#
# `gate.md` lives at the job's root, one file for every stage: a job's whole run
# of human decisions in order, labelled by stage. `gate.txt`, the page and the
# launcher live in the stage folder they belong to. So every function below takes
# the job root, and the label is one of `paths.STAGES` — never a folder name,
# which is a thing that moves.
#
# Two words in it are read back: a round's heading, `## edit · round 2 · <stamp>`,
# and a row's decision — `redo` for a photo that went back, `ok` for one kept.
ROUND = "round"
KEPT = "ok"


def cell(text: str) -> str:
    """Make free text safe for a markdown table cell.

    `|` becomes U+2223 DIVIDES rather than `\\|`. A backslash escape would need
    an unescape step on the way out, and every reader of these tables would have
    to remember it — so the escape would exist only to be forgotten.
    Substituting a lookalike keeps the file honest at a glance and costs one
    codepoint.
    """
    return " ".join(str(text).replace("|", "∣").split())


def fold(job_dir: Path, stage: str, round_n: int, marks: "list[Mark]",
         approved: int, by: str = "") -> Path:
    """Append one gate pass to `gate.md`, the job's permanent record.

    Called **before** the scratch files are deleted and before the job moves on.
    Until this existed, `approve()` unlinked `review.html` and `rework.txt` and
    then archived — destroying the rejection history at the exact moment it
    became permanent.
    """
    if stage not in paths.STAGES:
        raise ValueError(f"{stage!r} is not a stage label — one of {paths.STAGES}")
    path = Path(job_dir) / RECORD
    if not path.exists():
        path.write_text(
            f"# {Path(job_dir).name} — gate record\n\n"
            "_Every human decision this job has been through, oldest "
            "first.\nWritten by the stage's script when it folds "
            f"`{NAME}`. The pipeline reads this file\nback to count the "
            "rounds and to show on the page what has already been asked of each\n"
            "photo. Edit it freely — it is a record, not a lock._\n",
            encoding="utf-8")

    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    back = [m for m in marks if m.back]
    who = f"{by} · " if by else ""
    out = [f"\n## {stage} · {ROUND} {round_n} · {stamp}", "",
           f"{who}{len(back)} sent back · {approved} approved"]

    if marks:
        out += ["", "| Photo | Decision | Comment |", "|---|---|---|"]
        for m in marks:
            note = cell(m.comment) or "—"
            if m.opts:
                note += " · " + " ".join(f"`{k}={v}`" for k, v in m.opts.items())
            out.append(f"| `{cell(m.key)}` | "
                       f"{REDO if m.back else KEPT} | {note} |")
    else:
        out.append("\n_Approved without comments._")

    with path.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    return path


@dataclass
class Pass:
    """One round already recorded in `gate.md`, read back out of it."""
    stage: str
    round_n: int
    when: str
    rows: "dict[str, tuple[bool, str]]"       # key -> (back, comment)


ROUND_HEAD_RE = re.compile(rf"^## (.+?) · {ROUND} (\d+) · (\S+)\s*$", re.M)
DECISION_RE = re.compile(rf"^\| `([^`]+)` \| ({REDO}|{KEPT}) \| (.*?) \|\s*$", re.M)


def passes(job_dir: Path, stage: str = "") -> "list[Pass]":
    """Every gate round this job has been through, oldest first.

    The complement to `<name>_log.md` on the edit page: a photograph that
    was kept with a note, or one whose retouch *failed*, has a row here and no
    retouch block there. "This is what you asked, and nothing came back" is
    exactly what the page has to be able to say.

    Forgiving by design — `fold()` writes this file telling you to edit it freely
    ("it is a record, not a lock"), so a hand-edited round costs its own rows
    and nothing else. Never raises.
    """
    path = Path(job_dir) / RECORD
    try:
        if not path.exists():
            return []
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []

    heads = list(ROUND_HEAD_RE.finditer(raw))
    out: "list[Pass]" = []
    for i, head in enumerate(heads):
        if stage and head.group(1).strip() != stage:
            continue
        end = heads[i + 1].start() if i + 1 < len(heads) else len(raw)
        rows = {}
        for row in DECISION_RE.finditer(raw[head.start():end]):
            note = row.group(3).strip()
            rows.setdefault(row.group(1), (row.group(2) == REDO,
                                           "" if note == "—" else note))
        out.append(Pass(stage=head.group(1).strip(), round_n=int(head.group(2)),
                        when=head.group(3), rows=rows))
    out.sort(key=lambda p: p.round_n)
    return out


def rounds_so_far(job_dir: Path, stage: str) -> int:
    """How many gate passes this stage has already recorded for this job."""
    path = Path(job_dir) / RECORD
    if not path.exists():
        return 0
    return path.read_text(encoding="utf-8").count(f"\n## {stage} · {ROUND} ")


def repeats(job_dir: Path, stage: str, marks: "list[Mark]") -> "list[str]":
    """Photos going back that have already gone back at this stage before.

    A photo failing the same way twice is not a re-run problem — it is a
    `ENHANCE_PROMPT.md` problem, and the fix applies to every future photo rather than
    to this one. Cheap to detect inside a job; deliberately not tallied across
    jobs, which would be a taxonomy invented before the first real comment.
    """
    path = Path(job_dir) / RECORD
    if not path.exists():
        return []
    seen = path.read_text(encoding="utf-8")
    return [m.key for m in marks
            if m.back and f"| `{m.key}` | {REDO} |" in seen]


# ------------------------------------------------------------------- the page
#
# Each stage writes one `review.html` into its own folder: the stylesheet and the
# script the three gates share (`ui/ui.css`, `ui/ui.js`), the Archivo font, and
# one payload — everything that page shows, as JSON, built by the stage from the
# data it has always used. Nothing else differs between the three pages.
#
# Self-contained on purpose. The server serves the stage folder and nothing above
# it, and a page opened from the disk has to look exactly like a served one, so
# nothing the page needs may live anywhere but inside it.
#
# The files its buttons write are composed in `ui.js`, from tokens in that
# payload: the grammar's two words and the options above, `picks.txt`'s header
# and bracket join below, the catalogue's column positions from `rooms.py`. Each
# token is handed over by the code that reads the file back, so a writer and its
# reader cannot drift apart — and the copy button and the served button call the
# same function, so a pasted file and a saved one are the same bytes.

UI_DIR = paths.SHARED / "ui"
FONTS = ("archivo-latin-var.woff2", "archivo-latin-ext-var.woff2")

# What the header calls each stage. The last one is where a job ends up, which
# the page names as an outcome rather than as a folder.
STAGE_LABELS = {"selection": "Selection", "edit": "Edit",
                "watermark": "Watermark", "delivery": "Delivered"}


def js(value) -> str:
    """A Python value as JSON that is safe inside a <script> element.

    Every `<` becomes `\\u003c`, which JSON reads back as the same character. A
    plain dump would let a file name or a note holding `</script>` end the element
    early, or `<!--` put the parser into a state where the real end tag no longer
    counts; with no `<` left in the text, neither can happen."""
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")


def image_size(path: "Path | None") -> "list[int] | None":
    """`[width, height]` of an image file, read from its header, or None.

    The page lays a photograph out before it has loaded, from these two numbers,
    so a sheet of 300 does not jump about while the proxies arrive."""
    if not path:
        return None
    try:
        from PIL import Image
        with Image.open(path) as im:
            return list(im.size)
    except Exception:                    # noqa: BLE001 — a missing size is a layout detail
        return None


def buttons(actions: "dict", extra: "dict[str, dict]") -> "list[dict]":
    """The page's half of each server action: the contract the server reports
    (`serve.Action.as_json()`), plus how the page names it — its role, and the
    label it wears while it runs and after."""
    return [{**a.as_json(), **extra.get(name, {})} for name, a in actions.items()]


def frame(page: str, folder: Path, *, short: str, number: int, delivery: str,
          job_folder: str, files: dict, commands: dict, tokens: dict,
          actions: "list[dict]") -> dict:
    """The part of a page's payload that is the same on the three gates — and the
    launcher beside the page.

    `commands["open"]` reopens the page served. One string, two users: the band a
    page shows when it was opened from the disk, and `Open.command`, written here
    beside it, which is that band's one-click version — spelled once so the two
    cannot disagree. Where `write_launcher()` writes nothing the payload names no
    launcher, so the band never points at a file that is not there.
    """
    launcher = write_launcher(folder, commands["open"])
    return {
        "page": page,
        "stage": page,
        "stages": [{"id": s, "label": STAGE_LABELS[s]} for s in paths.STAGES],
        "generated": datetime.now().isoformat(timespec="seconds"),
        "job": {"id": short, "number": f"{number:04d}", "delivery": delivery,
                "folder": job_folder},
        "files": {"page": PAGE, "launcher": launcher.name if launcher else None,
                  **files},
        "commands": commands,
        "tokens": {"redo": REDO, "note": NOTE, "opts": list(OPTIONS), **tokens},
        "actions": actions,
    }


def page(payload: dict) -> str:
    """The whole `review.html`: stylesheet, font, payload and script, inlined."""
    css = (UI_DIR / "ui.css").read_text(encoding="utf-8")
    for name in FONTS:
        data = base64.b64encode((UI_DIR / name).read_bytes()).decode("ascii")
        css = css.replace(f"url('{name}')", f"url(data:font/woff2;base64,{data})")
    script = (UI_DIR / "ui.js").read_text(encoding="utf-8")
    # The two sequences that would end an element early. Neither file has a
    # reason to hold one; if an edit ever adds it, this says so instead of
    # shipping a page that stops halfway through its own code.
    for text, tag in ((css, "</style"), (script, "</script")):
        if tag in text.lower():
            raise ValueError(f"{tag}> inside {UI_DIR.name}/ would end the page's "
                             "element early")
    title = (f"Job {payload['job']['number']}, "
             f"{STAGE_LABELS[payload['page']].lower()} review")
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<title>{html.escape(title)}</title>\n<style>\n{css}</style>\n</head>\n"
            "<body>\n<div id=\"app\"></div>\n"
            "<noscript>This page needs JavaScript to draw the review.</noscript>\n"
            f"<script type=\"application/json\" id=\"pe-payload\">{js(payload)}</script>\n"
            f"<script>\n{script}</script>\n</body>\n</html>\n")


def write_page(folder: Path, payload: dict) -> Path:
    """Write `review.html` into the stage folder. Returns its path.

    Through a temporary, like everything else this pipeline writes: the page is
    rewritten while a browser may be asking for it, and half a page renders as a
    job with no photographs rather than as an error."""
    dest = Path(folder) / PAGE
    scratch = dest.with_name(dest.name + ".new")
    try:
        scratch.write_text(page(payload), encoding="utf-8")
        os.replace(scratch, dest)
    finally:
        scratch.unlink(missing_ok=True)
    return dest


def header_line(page: str, job: str) -> str:
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return f"# {NAME} — {job} · copied from {page} at {stamp}"


# ---------------------------------------------------------------- the launcher

def launcher_body(command: str) -> str:
    """The `Open.command` script, verbatim.

    `${0:A:h:h:h:h}` is zsh for "this file's absolute path, up four": the stage
    folder, the job, `jobs/`, the project root. Deriving the root instead of
    baking it means the file survives the whole project being moved or renamed,
    and keeps the command inside it the *relative* one you would type from the
    root — which is `paths.cmd()`, the only speller of a command here.

    A double-click has no terminal standing by to explain itself afterwards, so
    the one failure worth catching — this file copied elsewhere, or the folder
    dragged out of the project — says so on screen and waits for a keypress before
    the window closes. That message carries the command inside a **quoted**
    heredoc: `paths.cmd()` can return single quotes around an argument, and
    `<<'OPEN-END'` is the one construct where none is parsed. A `print` or an
    `echo` here breaks on the first quote.

    `exec` makes `./pe` *be* the process, so the Terminal's Ctrl-C lands straight
    in the page server's KeyboardInterrupt with no shell left over to confuse the
    exit code.

    **With the jobs under `PE_ROOT`, "up four" is the wrong folder** — it lands
    on the data root, which has no `./pe` in it. There the project root is
    written into the file instead, and `PE_ROOT` is exported for the command: a
    double-click starts from Finder's environment, not from the shell that wrote
    this, and without it the page would reopen on whatever data root the
    project has by default. Nothing is lost by baking the paths in that case —
    a launcher that sits outside the project could never have derived them.
    """
    if paths.DATA_ROOT == paths.CODE_ROOT:
        go_home = 'cd "${0:A:h:h:h:h}" || exit 1'
    else:
        go_home = (f"cd {shlex.quote(str(paths.CODE_ROOT))} || exit 1\n"
                   f"export PE_ROOT={shlex.quote(str(paths.DATA_ROOT))}")
    return f"""#!/bin/zsh
# {LAUNCHER} — written beside the review page, every time the page is written.
# Double-click it in Finder: it opens a Terminal at the project root, redraws this
# page from what is already on disk, serves it over http and opens the browser —
# which is what makes the page's one-click buttons work. Ctrl-C there ends it.
#
# Generated. Any edit here is lost the next time.
{go_home}
if [ ! -x "{paths.PE}" ]; then
  cat >&2 <<'OPEN-END'
error: this shortcut did not find the project's ./pe from the folder above.
       It only works from inside the project. If you copied this file somewhere
       else, or dragged the folder out, run this at the project root:

         {command}

OPEN-END
  printf 'Enter to close '
  read -r _
  exit 1
fi
exec {command}
"""


def write_launcher(folder: Path, command: str) -> "Path | None":
    """Write `Open.command` beside the page, executable. Returns its path.

    Only on macOS: a `.command` is what Finder runs on a double-click, and the
    script is zsh. Elsewhere nothing is written and None comes back — the band
    on the page still prints the command, which is the part that works anywhere.

    Through a temporary and `os.replace`, like every other file this pipeline
    writes: a double-click that caught a half-written script would run half a
    command. The `chmod` happens on the temporary, *before* the rename, so the
    file is never visible without its executable bit — Finder offers to open a
    non-executable `.command` in TextEdit, which is a confusing dead end.
    """
    if sys.platform != "darwin":
        return None
    dest = Path(folder) / LAUNCHER
    scratch = dest.with_name(dest.name + ".new")
    try:
        scratch.write_text(launcher_body(command), encoding="utf-8")
        scratch.chmod(0o755)
        os.replace(scratch, dest)
    finally:
        scratch.unlink(missing_ok=True)
    return dest
