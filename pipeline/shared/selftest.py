#!/usr/bin/env python3
"""The whole pipeline, end to end, on a delivery nobody photographed.

    ./pe selftest
    ./_config/.venv/bin/python pipeline/shared/selftest.py -v --keep /tmp/pe-sb --snapshot run.json

It builds a sandbox — a data root holding `.pe-sandbox` — paints a
photographer's delivery into its `inbox/` with Pillow, and drives the real
command line, `./pe`, verb by verb, as subprocesses, through all four stages on
the local stand-ins (`PE_FAKE=1`; see "the fake" in `fal.py`, and `vision.ask`).
Each step checks what came out — which files, in which of the job's stage
folders, under which name, how many, what the records say, what `./pe` says is
next — and, where something has to be refused, that it is refused in its own
words with nothing changed. One line per step, `ok` or `FAIL` with the tail of
what the command said; exit 0 when every step held, 1 when one did not.

**It asserts structure, never quality.** The edits it gets back are its own
uploads with a magenta corner. Whether a photograph is good is a question for a
person on the review page, and nothing here pretends to answer it.

## Why it cannot spend money

Every child runs with `PE_ROOT` at the sandbox, `PE_FAKE=1`, `FAL_KEY` removed,
every proxy variable pointed at a port nothing listens on, and a `fal_client.py`
first on `PYTHONPATH` that ends the process the moment anything imports it.
Under the fakes nothing should import it, so one that went around the `fal.py`
choke point dies with exit 97 instead of billing. It exits rather than raising:
the callers catch `Exception` per photo, and would report one failed photo and
carry on. `--no-serve` goes to every verb that serves a page and output is
captured, so no child can sit in a server waiting for a Ctrl-C nobody will press.

The delivery steps run the real rclone, pointed at `drive/`, a folder inside the
sandbox that `DRIVE_REMOTE` names, with `RCLONE_CONFIG` at an empty file of the
test's own and every other `RCLONE_*` variable removed: no remote of the owner's
is ever read, and `deliver.py` refuses anything but a local folder inside a
sandbox anyway.

## The delivery, and what each part of it is for

All of it inside `WC-00123 - Casa Teste/`, the folder a Drive download wraps a
delivery in — and `WC-` plus digits is a WeCare reference, while `wc` really is
a synonym of BATHROOM. Nothing in that name may ever become a room. It is also
the job's name: the job is born as `Job_0029_WC-00123-Casa-Teste`.

- `2_Sala Cobertura_11.JPG` and friends: rooms named the way photographers name
  them, four or more per room, so the delivery profiles as type B and the quota
  and the ranking pass both run. `_11` is 3000px wide, past develop's 2400 and
  the upload's 2048, so both resizes happen; `6_Banheiro_3` is a portrait.
- `2_Sala Cobertura_15.JPG`, the same frame nudged 6px: a near-duplicate pair.
- `4_Suíte 1_*.JPG`: an accent in the filename.
- `Área de Serviço/DSC_0101.JPG`: a folder used as the label, its name stored
  decomposed (NFD), the way a zip made on a Mac carries it.
- `IMG_4821.JPG`: no label at all, sitting directly in the property's folder.

The dark rooms take the white mark and the light ones the black; the tiles
behind the mark in `6_Banheiro_3` are busy enough to turn the glow on.

## The steps

1. `fetch` adopts the inbox and the job is born, numbered after v1's last;
   refused without `--name`, and with nothing left to adopt.
2. At selection, the verbs of the later stages are refused, naming the stage
   the job is at and the command that applies.
3. `select`: classified and ranked through the fake vision.
4. `select --free` after `rooms.md` is edited the way the sheet's 'Save and
   re-cut' writes it — one unlabelled photo and one labelled photo moved into
   rooms that exist, one sent to a second room of the same kind, and one to a
   new room of another kind, which keeps the number the sheet gave it.
5. `picks.txt` exactly as the sheet writes it, one line carrying a note; a full
   `select` reads it back and it outranks the ranking pass.
6. `develop` with a pick that cannot be read: nothing built, no `.partial` left.
7. `develop` builds `1_edit/`; refused again at edit; `--force` rebuilds it
   byte for byte and touches nothing in `0_selection/`.
8. `edit`: every photo gets `_edit.jpg` and `_log.md`.
9. One `_edit.jpg` deleted: `approve` refuses, `develop --force` refuses over
   the paid edits, a re-run does only the missing one.
10. `gate.txt` as the edit page writes it: a mark with no sentence is refused,
    so are `note` lines alone, and so is a line in the grammar before this one,
    by its number; then one retouch, the old edit shelved as `_edit_r1`.
11. `edit --approve` and `mark` are refused; `approve` is refused while
    `gate.txt` sends a photo back; cleared, it opens the watermark stage and
    takes the page and the shelved edits with it.
12. `mark`: every photo marked; `--rework` forces the other ink on one photo
    and touches no other; `--rebrand` re-marks all.
13. `approve` at watermark with no remote configured: every final moves into
    `3_delivery/` and nothing is removed; the approval exits 0 and says loudly
    that the job was not delivered, naming `./pe upload`; the job waits at
    delivery, where the stage verbs are refused.
14. A second delivery that comes up short exits 3 and stays in
    `jobs/.incoming/`, not a job; completed and fetched again it is `Job_0030`,
    and `fetch --job` adds to it — and to no job past selection.
15. `upload`: the job folder is gone, the remote holds it byte for byte minus
    what a delivery regenerates (proxies, pages), `index.md` has the archived
    row, status names `./pe restore`, and the stage verbs say where it went.
16. `restore`: the job is back at watermark, byte for byte the remote's copy,
    its finals in `2_watermark/`; refused while the job is here, and for a job
    the remote does not hold.
17. `approve` again delivers it anew, into its folder on the remote.
18. Restored once more and approved with a stand-in rclone (`PE_RCLONE`) that
    refuses every copy: the approval still exits 0 and the job waits at
    delivery, status naming `./pe upload`; a real remote named inside the
    sandbox is refused untouched; then `./pe upload` with the real rclone
    archives it, the remote's copy identical to the job.
19. `fetch` numbers a new job past a folder only the remote holds, and a remote
    that cannot be read is a warning, never a failure.
20. `check`: the delivery left in `jobs/.incoming/` is flagged; cleared, all is
    clear; an `.unconfirmed-` entry in `jobs/.trash/` and a `*.partial` are
    each flagged.
21. The parsers on awkward input: `gate.parse`, `gate.picks`,
    `rooms.read_catalog`, the label-to-room mapping (the property code, an
    accent in NFC and NFD, an unlabelled `IMG`), develop's filename lookup, the
    job folder's slug, the printed command, and the index row of a job archived
    on Drive, with its folder's link. They run in a child started
    through `./pe selftest --parsers-in DIR`, so they are imported under the
    sandbox's guards like every stage is.

The files it writes in place of a person — `picks.txt`, `rooms.md`, `gate.txt` —
are composed from the review page it just got back, by the rules of that page's
own JavaScript, and written the way `serve.write_file` writes what a page sends:
byte for byte what the button would have produced.

## Options

`-v` prints every child's output. `--keep DIR` builds the sandbox in `DIR`
(which must not exist, or be empty) and leaves it there. `--snapshot FILE`
writes a JSON description of the sandbox at ten checkpoints — after the
selection, the develop, the first edit run, the retouch, the marking with its
forced ink (before `--rebrand` undoes it), the approval at watermark (`end`),
the upload, the restore, the upload that follows the refused copy, and the
numbering fetches: every file's path (a stamp in it made constant), size and
sha256, image dimensions, and for text files the content, with timestamps,
durations and the sandbox, scratch and code paths replaced by placeholders. The
size and hash of a text file are of that
normalised text, and the text itself is kept once, under `texts`, by that hash.
Two runs on one machine produce the same snapshot. `--golden FILE` compares
every photograph in the job's stage folders, at each of the first six
checkpoints (the ones the v1 layout had), with a snapshot taken from the v1
layout, matched by file name — v1's room codes read as the English ones that
replaced them, `SALA_01_0001.jpg` as `LIVING_01_0001.jpg`: each must be
byte-identical to one of the same name there, and a v1 photograph with no match
must be one this layout dropped by design (`developed/`, `originais/`).

## Not covered

RAW files and brackets (the delivery is JPEG only), `fetch`'s links, zips and
rclone remotes, the review pages' JavaScript and the local server behind their
buttons, anything a real model would do, and the real Google Drive remote: its
checksums, folder ids and links are proven on the first real upload, with the
owner. The delivery core's own attacks — lying checks, races, links, names
rclone cannot carry — are `pipeline/3_delivery/test_delivery.py`, run on its own.
"""

import sys
sys.dont_write_bytecode = True          # the venv is shared with the live install

import argparse  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import random  # noqa: E402
import re  # noqa: E402
import shlex  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
import unicodedata  # noqa: E402
import zlib  # noqa: E402
from collections import defaultdict  # noqa: E402
from pathlib import Path, PurePosixPath  # noqa: E402

from PIL import Image, ImageDraw  # noqa: E402

CODE_ROOT = Path(__file__).resolve().parent.parent.parent
PE = "./pe"                                     # run from CODE_ROOT, as documented

# The layout under test, spelled out rather than read from `paths.py`: this
# file checks where things land, and asking the code under test where that is
# would make the check agree with whatever mistake it made.
JOBS, INBOX = "jobs", "inbox"
S0, S1, S2, S3 = "0_selection", "1_edit", "2_watermark", "3_delivery"
SENTINEL = ".pe-sandbox"
DEAD_PROXY = "http://127.0.0.1:9"
REMOTE = "drive"                                # the sandbox's stand-in for Drive
PAGE_FILES = ("review.html", "Open.command", "gate.txt")

# The checkpoints a v1 snapshot has, and so the ones `--golden` compares.
V1_CHECKPOINTS = ("cull", "develop", "edit", "rework", "marked", "end")

SHOOT = "WC-00123 - Casa Teste"
N = "29"                                        # v1 ended at Job_0028
JOB = "Job_0029"
JOB_DIR = "Job_0029_WC-00123-Casa-Teste"
AREA = unicodedata.normalize("NFD", "Área de Serviço")

# --------------------------------------------------------------- the delivery

SIZE, BIG, TALL = (1500, 1000), (3000, 2000), (1000, 1500)

# (label as the photographer wrote it, wall, floor, files inside the wrapper)
ROOMS = (
    ("Sala Cobertura", (226, 220, 205), (150, 110, 80),
     ["2_Sala Cobertura_11.JPG", "2_Sala Cobertura_12.JPG",
      "2_Sala Cobertura_13.JPG", "2_Sala Cobertura_14.JPG",
      "2_Sala Cobertura_15.JPG"]),
    ("Cozinha", (236, 236, 230), (120, 120, 126),
     [f"3_Cozinha_{n}.JPG" for n in range(1, 5)]),
    ("Suíte 1", (190, 200, 216), (160, 130, 100),
     [f"4_Suíte 1_{n}.JPG" for n in range(1, 5)]),
    ("Quarto", (216, 196, 200), (140, 100, 70),
     [f"5_Quarto_{n}.JPG" for n in range(1, 5)]),
    ("Banheiro", (62, 72, 82), (200, 200, 200),
     [f"6_Banheiro_{n}.JPG" for n in range(1, 5)]),
    (AREA, (92, 92, 98), (180, 180, 170),
     [f"{AREA}/DSC_{n:04d}.JPG" for n in range(101, 105)]),
    (None, (200, 210, 190), (100, 140, 90), ["IMG_4821.JPG"]),
)
TWIN = {"2_Sala Cobertura_15.JPG": "2_Sala Cobertura_14.JPG"}   # copy -> original
SIZES = {"2_Sala Cobertura_11.JPG": BIG, "6_Banheiro_3.JPG": TALL}
BUSY = {"6_Banheiro_3.JPG"}

# What the vocabulary must make of each label.
SLUG = {"Sala Cobertura": "LIVING", "Cozinha": "KITCHEN", "Suíte 1": "SUITE",
        "Quarto": "BEDROOM", "Banheiro": "BATHROOM",
        unicodedata.normalize("NFC", AREA): "LAUNDRY"}

# The rooms in the order the photographer walked them: the leading number of
# `2_Sala Cobertura`, `3_Cozinha`, … `6_Banheiro`; a label with no number, and a
# photograph with none, after them, in the order of their codes. The sheet,
# `picks.txt` and the gallery all follow it.
WALK = ["LIVING_01", "KITCHEN_01", "SUITE_01", "BEDROOM_01", "BATHROOM_01", "LAUNDRY_01"]

# What the person does on the pages.
MOVE_TO_ROOM = ("IMG_4821.JPG", "LIVING_01")          # 'the model got this one wrong'
MOVE_TO_NEW = ("5_Quarto_4.JPG", "BEDROOM")          # the sheet's new-room option
MOVE_LABELLED = ("2_Sala Cobertura_13.JPG", "KITCHEN_01")   # a labelled photo, to a room that exists
MOVE_TO_OTHER = ("2_Sala Cobertura_12.JPG", "BATHROOM")       # '+ new BATHROOM': a second one, of another kind
PICK_NOTE = "window light, the best of the five"
PICKS = ["2_Sala Cobertura_11.JPG", "IMG_4821.JPG", "3_Cozinha_2.JPG",
         "4_Suíte 1_1.JPG", "5_Quarto_1.JPG", "5_Quarto_4.JPG",
         "6_Banheiro_3.JPG", "DSC_0101.JPG"]        # + the near-duplicate's second frame
UNREADABLE = "3_Cozinha_2.JPG"                      # broken on purpose in step 6
ASK = "the side-table lamp vanished — put it back, lit"
KEEP_NOTE = "the counter got a little brighter, but it passes"
INK_NOTE = "the mark disappears against the ceiling"

POISON = '''\
# Planted by pipeline/shared/selftest.py ahead of the real package. Under PE_FAKE nothing
# imports fal_client, so whatever did has gone around pipeline/shared/fal.py and must die
# here rather than reach the network. os._exit and not an exception: the callers
# catch Exception per photo and would carry on.
import os
os.write(2, b"selftest: fal_client was imported - the fal.py choke point leaked\\n")
os._exit(97)
'''


def plan() -> "list[dict]":
    """Every file of the delivery, in the order the photographer shot it."""
    out = []
    for label, wall, floor, names in ROOMS:
        for name in names:
            orig = TWIN.get(name, name)
            out.append({"rel": name, "label": label, "wall": wall, "floor": floor,
                        "layout": names.index(orig), "seed": zlib.crc32(orig.encode()),
                        "shift": 6 if name in TWIN else 0,
                        "size": SIZES.get(name, SIZE), "busy": name in BUSY})
    return out


def shade(rgb, d):
    return tuple(max(0, min(255, c + d)) for c in rgb)


def paint(dest: Path, f: dict, minute: int) -> None:
    """A room: two walls meeting at a corner, a floor, a window, some furniture.

    Laid out from a fixed table per position in the room, so no two photographs
    of one room hash alike by accident, and from a seed, so every run paints the
    same bytes. The near-duplicate is its original redrawn 6px to the right.
    """
    rnd = random.Random(f["seed"])
    w, h = f["size"]
    u, dx = min(w, h) / 1000, f["shift"]
    corner = int(w * (0.28, 0.72, 0.5, 0.36, 0.64)[f["layout"] % 5]) + dx
    horizon = int(h * (0.62, 0.76, 0.69, 0.8, 0.58)[f["layout"] % 5])
    im = Image.new("RGB", (w, h), f["wall"])
    d = ImageDraw.Draw(im)
    d.rectangle([corner, 0, w, horizon], fill=shade(f["wall"], -30))
    d.rectangle([0, horizon, w, h], fill=f["floor"])
    d.line([corner, 0, corner, horizon], fill=shade(f["wall"], -90), width=max(2, int(4 * u)))
    wx = int(w * rnd.uniform(0.1, 0.65)) + dx
    wy, ww, wh = int(h * rnd.uniform(0.12, 0.22)), int(w * 0.22), int(h * 0.3)
    d.rectangle([wx, wy, wx + ww, wy + wh], fill=(246, 246, 238))
    for k in (1, 2):
        d.line([wx + ww * k // 3, wy, wx + ww * k // 3, wy + wh],
               fill=shade(f["wall"], -60), width=max(2, int(3 * u)))
    for _ in range(rnd.randint(3, 6)):
        bw, bh = int(w * rnd.uniform(0.08, 0.25)), int(h * rnd.uniform(0.1, 0.3))
        bx = int(rnd.uniform(0, w - bw)) + dx
        by = horizon - int(bh * rnd.uniform(0.3, 0.9))
        d.rectangle([bx, by, bx + bw, by + bh],
                    fill=tuple(rnd.randrange(30, 230) for _ in range(3)))
    if f["busy"]:
        s = max(8, int(28 * u))
        for y in range(0, int(h * 0.3), s):
            for x in range(0, int(w * 0.5), s):
                if (x // s + y // s) % 2:
                    d.rectangle([x, y, x + s - 1, y + s - 1], fill=(235, 235, 235))
    exif = Image.Exif()
    exif[0x0132] = f"2026:11:20 {10 + minute // 60:02d}:{minute % 60:02d}:00"  # DateTime
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest, "JPEG", quality=90, exif=exif)


def delivery(inbox: Path) -> "list[dict]":
    files = plan()
    for minute, f in enumerate(files):
        paint(inbox / SHOOT / f["rel"], f, minute)
    return files


# ------------------------------------------------------------------ the pages
#
# What a person does on a review page ends up as a file, and the page's own
# JavaScript is what composes it. These read the page that was just written,
# the way that JavaScript reads it, and compose the same bytes.

def payload_of(path: Path) -> "tuple[str, dict]":
    """A review page's text, and the payload `ui.js` draws it from — the one
    JSON element the generator writes into it."""
    text = path.read_text(encoding="utf-8")
    m = re.search(r'<script type="application/json" id="pe-payload">(.*?)</script>', text, re.S)
    return text, (json.loads(m.group(1)) if m else {})


class Sheet:
    """The contact sheet's `review.html`, read the way `ui.js` reads its payload:
    the photographs in page order, each with the name `picksText()` writes for it,
    its room and its tick; the room headings; the notes under the photographs."""

    def __init__(self, path: Path):
        self.html, self.payload = payload_of(path)
        items = self.payload.get("items", [])
        join = self.payload.get("tokens", {}).get("bracketJoin", "+")
        names = [join.join(it.get("bracket") or [it["file"]]) for it in items]
        self.boxes = [{"pick": name, "room": it["room"], "checked": bool(it["picked"]),
                       "best": bool(it["best"])} for name, it in zip(names, items)]
        self.selects = [{"room": it["room"], "files": name} for name, it in zip(names, items)]
        self.rooms = [r["id"] for r in self.payload.get("rooms", [])]
        self.notes = {name: it.get("note") or "" for name, it in zip(names, items)}

    def ticked(self) -> "set[str]":
        return {b["pick"] for b in self.boxes if b["checked"]}


class GatePage:
    """The edit and watermark `review.html`, read from its payload: the photographs
    in page order — what `markLines()` in `ui.js` walks — the ink tokens it
    offers, the header, and the two words of the grammar it was handed."""

    def __init__(self, path: Path):
        self.html, self.payload = payload_of(path)
        tok = self.payload.get("tokens", {})
        self.keys = [it["name"] for it in self.payload.get("items", [])]
        self.inks = [tok[k] for k in ("inkDark", "inkLight", "glowOn") if k in tok]
        self.header = self.payload.get("gateHeader")
        self.redo, self.note = tok.get("redo"), tok.get("note")

    def item(self, name: str) -> dict:
        return next((it for it in self.payload.get("items", []) if it["name"] == name), {})


PICKS_HEADER = ('# picks.txt — one scene per line, in gallery order.\n'
                '# A "+" joins the frames of a bracket into one photo.\n'
                '# After a "#" is a comment, and it goes into the job record.\n')


def picks_text(sheet: Sheet, chosen: "set[str]", notes: "dict[str, str]") -> str:
    """`picksText()`: the ticked tiles in page order, `name   # note`."""
    lines = []
    for b in sheet.boxes:
        if b["pick"] in chosen:
            note = re.sub(r"\s+", " ", notes.get(b["pick"], "")).strip()
            lines.append(f"{b['pick']}   # {note}" if note else b["pick"])
    return PICKS_HEADER + "\n".join(lines) + "\n"


def next_free(code: str, rooms: "list[str]", room_re: str) -> str:
    """`nextFree()`: the lowest index this kind of room does not use yet, by the
    room pattern the page was handed."""
    used = {int(m.group(2)) for r in rooms
            if (m := re.search(room_re, r)) and m.group(1) == code}
    i = 1
    while i in used:
        i += 1
    return f"{code}_{i:02d}"


def catalog_text(pay: dict, want: "dict[str, str]") -> "tuple[str, int]":
    """`catalogText()`: the catalogue the page was handed, with the cells of every
    photograph now under a different room rewritten in place — by the shape the
    page was handed with it: the column count, the cells' positions, the source
    it writes and the room pattern."""
    tok = pay["tokens"]
    col, changed, out = tok["col"], 0, []
    for line in pay["catalog"].split("\n"):
        if not (line.startswith("|") and line.endswith("|")):
            out.append(line)
            continue
        cells = line[1:-1].split("|")
        if len(cells) != tok["columns"] or all(re.fullmatch(r"[-: ]*", c) for c in cells):
            out.append(line)
            continue
        to = want.get(re.sub(r"^`|`$", "", cells[col["file"]].strip()))
        m = re.search(tok["roomRe"], to or "")
        if not to or not m or (cells[col["room"]].strip() == m.group(1)
                               and cells[col["index"]].strip() == m.group(2)):
            out.append(line)
            continue

        def put(i, v):
            cells[i] = " " + v.ljust(max(len(cells[i]) - 2, len(v))) + " "
        put(col["room"], m.group(1))
        put(col["index"], m.group(2))
        put(col["source"], tok["manual"])
        changed += 1
        out.append("|" + "|".join(cells) + "|")
    return "\n".join(out), changed


def gate_text(page: GatePage, marks: "dict[str, tuple[bool, str, str]]") -> str:
    """`gateText()` in `ui.js`: the header, then one line per photograph,
    in page order, that is ticked or has something written under it — `redo` or
    `note`, in the words the page was handed.
    `marks` is key -> (ticked, what is in the box, the ink token chosen)."""
    unknown = set(marks) - set(page.keys)
    if unknown:
        raise Fail(f"the page has no photo {sorted(unknown)} to mark")
    if not (page.redo and page.note):
        raise Fail("the page was not handed the gate.txt grammar")
    out = []
    for k in page.keys:
        ticked, note, opt = marks.get(k, (False, "", ""))
        note = re.sub(r"\s+", " ", note).strip()
        if opt:
            note = (note + " " if note else "") + opt
        if not ticked and not note:
            continue
        name = (page.redo if ticked else page.note) + " " + k
        out.append(name.ljust(33) + "# " + note if note else name)
    return page.header + "\n" + "\n".join(out) + "\n"


def write_like_server(path: Path, text: str) -> None:
    """What `serve.write_file` does with what a page sends: LF line ends, one
    final newline, UTF-8."""
    body = text.replace("\r\n", "\n").replace("\r", "\n")
    if body and not body.endswith("\n"):
        body += "\n"
    path.write_text(body, encoding="utf-8")


# ---------------------------------------------------------------- the records

def table_rows(text: str, width: int) -> "list[list[str]]":
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not (line.startswith("|") and line.endswith("|")):
            continue
        cells = [c.strip() for c in line[1:-1].split("|")]
        if len(cells) == width and not all(set(c) <= set("-: ") for c in cells):
            rows.append(cells)
    return rows


def catalog(sel: Path) -> "dict[str, dict]":
    """`rooms.md`, by filename."""
    out = {}
    for c in table_rows((sel / "rooms.md").read_text(encoding="utf-8"), 7):
        if c[4] != "File":
            out[c[4].strip("`")] = {"code": c[0], "seen": c[1], "index": c[2],
                                    "label": c[3], "source": c[5], "note": c[6]}
    return out


def selection_picks(path: Path) -> "set[str]":
    return set(re.findall(r"^\| \d+ \| `([^`]+)` \|", path.read_text(encoding="utf-8"), re.M))


def inks_of(path: Path) -> "dict[str, str]":
    return dict(re.findall(r"^\| `([^`]+)` \| (dark|light) \|",
                           path.read_text(encoding="utf-8"), re.M))


def live_lines(path: Path) -> "list[str]":
    return [l for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.strip().startswith("#")]


def mtimes(folder: Path, pattern: str) -> "dict[str, int]":
    return {p.name: p.stat().st_mtime_ns for p in folder.glob(pattern)}


def size_of(path: Path) -> "tuple[int, int]":
    with Image.open(path) as im:
        return im.size


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


# ----------------------------------------------------------------- snapshot

TEXT_EXTS = {".md", ".txt", ".html", ".command"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

ISO_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\+00:00)?")
STAMP_RE = re.compile(r"\b\d{8}T\d{6}Z\b")
LOCAL_RE = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
DAY_MONTH_RE = re.compile(r"\b\d{2}/\d{2} \d{2}:\d{2}\b")
DURATION_RE = re.compile(r"(?<![\w.])\d+(?:\.\d+)?s\b")


def normalise(text: str, sandbox: Path, scratch: "Path | None" = None) -> str:
    """The parts of a text file that change from run to run, made constant.

    The sandbox first: it may sit inside the code root, or inside the scratch
    folder, and replacing the outer path first would leave the inner one
    unrecognisable. The scratch folder is where a delivery fetched from a path
    lives, and `fetch.md` and `job.md` name that path. Each root also in the form
    `shlex.quote` gives it on its own — `Open.command` exports `PE_ROOT` that way
    — so a root with a space in it reads like one without."""
    roots = [(sandbox, "<SANDBOX>")] + ([(scratch, "<SCRATCH>")] if scratch else [])
    for root, mark in roots + [(CODE_ROOT, "<CODE>")]:
        text = text.replace(shlex.quote(str(root)), mark).replace(str(root), mark)
    text = ISO_RE.sub("<ISO>", text)
    text = STAMP_RE.sub("<STAMP>", text)
    text = LOCAL_RE.sub("<LOCAL>", text)
    text = DATE_RE.sub("<DATE>", text)
    text = DAY_MONTH_RE.sub("<DAY>", text)
    return DURATION_RE.sub("<DUR>", text)


def describe(sandbox: Path, texts: "dict[str, str]",
             scratch: "Path | None" = None) -> "dict[str, dict]":
    files = {}
    for p in sorted(sandbox.rglob("*")):
        if not p.is_file():
            continue
        raw = p.read_bytes()
        if p.suffix.lower() in TEXT_EXTS or p.name == SENTINEL:
            text = normalise(raw.decode("utf-8"), sandbox, scratch)
            data = text.encode("utf-8")
            digest = hashlib.sha256(data).hexdigest()
            texts[digest] = text
            entry = {"size": len(data), "sha256": digest, "text": True}
        else:
            entry = {"size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
            if p.suffix.lower() in IMAGE_EXTS:
                entry["image"] = list(size_of(p))
        if p.stat().st_mode & 0o111:
            entry["exec"] = True
        # A folder name can carry a stamp too: a delivery left in
        # `jobs/.incoming/` is `<name>-<stamp>/`.
        rel = p.relative_to(sandbox).as_posix()
        key = STAMP_RE.sub("<STAMP>", rel)
        files[key if key not in files else rel] = entry
    return files


def photographs(sandbox: Path) -> "dict[str, str]":
    """Every image under `jobs/`, by path, with the sha256 of its bytes."""
    root = sandbox / JOBS
    return {p.relative_to(sandbox).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*"))
            if p.is_file() and p.suffix.lower() in IMAGE_EXTS}


# What the v1 layout held that this one does not, on purpose: the unpicked
# photographs developed at 2400px, and the archive's copy of the whole delivery.
# The camera originals travel with the job instead.
BY_DESIGN = ("/developed/", "/originais/")

# The room codes v1 named its files with, and the ones this layout names the same
# photographs with. A golden photograph's name differs from its twin's here by
# its code and by nothing else; the codes the two share are not listed.
V1_CODES = {
    "FACHADA": "FACADE", "VISTA": "VIEW", "PISCINA": "POOL", "TERRACO": "TERRACE",
    "JARDIM": "GARDEN", "CHURRASQUEIRA": "BARBECUE", "SALA": "LIVING",
    "JANTAR": "DINING", "COZINHA": "KITCHEN", "QUARTO": "BEDROOM",
    "BANHEIRO": "BATHROOM", "LAVABO": "POWDER_ROOM", "VARANDA": "BALCONY",
    "ESCRITORIO": "OFFICE", "GARAGEM": "GARAGE", "DESPENSA": "PANTRY",
    "AREA_SERVICO": "LAUNDRY", "ESCADA": "STAIRS", "ACADEMIA": "GYM",
    "SALAO_FESTAS": "PARTY_ROOM", "PORTARIA": "LOBBY", "DETALHE": "DETAIL",
    "NAO_IDENTIFICADO": "UNIDENTIFIED",
}
# A photograph named by a room — `SALA_01_0001.jpg`, `_edit`, `_final`, `_edit_r1`
# — split into its code and the rest. A camera file or a proxy does not match.
V1_NAME_RE = re.compile(r"^([A-Z][A-Z_]*?)(_\d{2}_\d{4}(?:_[^.]*)?\.\w+)$")


def renamed(v1_name: str) -> str:
    """What this layout calls the photograph v1 named `v1_name`."""
    m = V1_NAME_RE.match(v1_name)
    return V1_CODES.get(m.group(1), m.group(1)) + m.group(2) if m else v1_name


def against_golden(golden: dict, captured: "dict[str, dict[str, str]]"
                   ) -> "tuple[list[str], int, int]":
    """(problems, photographs matched, v1 photographs dropped by design).

    By file name, because job numbers and folders differ by design: each
    photograph here must be byte-identical to one of the same name in the golden
    checkpoint of the same name — the v1 name read through `renamed()`, since the
    room codes are English now — and each golden photograph must be matched here
    or sit in a folder this layout dropped. `.fake-fal/` is the fakes' own
    scratch, not a photograph of the job, and is left out on both sides."""
    problems, matched, dropped = [], 0, 0
    theirs_by_cp = {c["name"]: c["files"] for c in golden["checkpoints"]}
    for cp, mine in captured.items():
        if cp not in theirs_by_cp:
            problems.append(f"[{cp}] the golden has no such checkpoint")
            continue
        theirs = {path: e["sha256"] for path, e in theirs_by_cp[cp].items()
                  if "image" in e and not path.startswith(".fake-fal/")}
        have, want = defaultdict(set), defaultdict(set)
        for path, h in mine.items():
            have[PurePosixPath(path).name].add(h)
        for path, h in theirs.items():
            want[renamed(PurePosixPath(path).name)].add(h)
        for path, h in mine.items():
            name = PurePosixPath(path).name
            if h in want.get(name, ()):
                matched += 1
            else:
                problems.append(f"[{cp}] {path}: "
                                + ("differs from v1" if name in want else "not in v1"))
        for path, h in theirs.items():
            if h in have.get(renamed(PurePosixPath(path).name), ()):
                continue
            if any(d in "/" + path for d in BY_DESIGN):
                dropped += 1
            else:
                problems.append(f"[{cp}] {path}: in v1, not here")
    return problems, matched, dropped


# ------------------------------------------------------------------ running

class Fail(Exception):
    """One step did not hold. The message says what, in one line."""


def check(cond, why: str) -> None:
    if not cond:
        raise Fail(why)


def next_line(p) -> str:
    """The `next:` the last status in a `./pe` run's output names, or ""."""
    found = re.findall(r"^  next: (.+?)   (\S+) · ", p.stdout, re.M)
    return found[-1][0] if found else ""


def hashes(folder: Path) -> "dict[str, str]":
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def by_nfc(tree: "dict[str, str]") -> "dict[str, str]":
    """The same tree keyed by NFC paths: rclone takes `Área` decomposed and
    composed for one name, and so does a comparison of what it copied."""
    return {nfc(k): v for k, v in tree.items()}


def regenerated(rel: str) -> bool:
    """What a delivery removes before its upload, spelled out here rather than
    read from `deliver.py`: the proxies; the page files and half-written
    downloads at the top of a stage folder; `.DS_Store` anywhere, and
    `__pycache__` anywhere but the photographer's own `source/`."""
    parts = rel.split("/")
    if rel.startswith(f"{S0}/proxies/") or parts[-1] == ".DS_Store":
        return True
    if rel.startswith(f"{S0}/source/"):
        return False
    return "__pycache__" in parts[:-1] or (
        len(parts) == 2 and parts[0] in (S0, S1, S2, S3)
        and (parts[1] in PAGE_FILES or parts[1].endswith(".part")))


def index_rows(t: "Test") -> "list[str]":
    return [l for l in (t.sb / JOBS / "index.md").read_text(encoding="utf-8").splitlines()
            if l.startswith(f"| {JOB} |")]


def trash(t: "Test") -> "list[str]":
    folder = t.sb / JOBS / ".trash"
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []


class Test:
    def __init__(self, sandbox: Path, scratch: Path, verbose: bool, snapshot: bool,
                 golden: bool):
        self.sb = sandbox
        self.scratch = scratch
        self.verbose = verbose
        self.job = sandbox / JOBS / JOB_DIR
        self.sel, self.edit, self.wm, self.dl = (self.job / s for s in (S0, S1, S2, S3))
        self.remote = sandbox / REMOTE
        self.remote.mkdir()
        self.copy = self.remote / JOB_DIR             # the job, once delivered
        self.state: dict = {}
        self.last = None
        self.checkpoints: "list[dict]" = []
        self.texts: "dict[str, str]" = {}
        self.snapshot = snapshot
        self.golden = golden
        self.photos: "dict[str, dict[str, str]]" = {}
        poison = scratch / "poison"
        poison.mkdir()
        (poison / "fal_client.py").write_text(POISON, encoding="utf-8")
        drop = {"FAL_KEY", "PE_ROOT", "PE_FAKE", "PYTHONPATH", "PYTHONHOME",
                "PYTHONSTARTUP", "PHOTO_ENHANCER_CHILD", "NO_PROXY", "no_proxy",
                "PE_HOST", "PE_PORT", "DRIVE_REMOTE", "PE_RCLONE"}
        self.env = {k: v for k, v in os.environ.items()
                    if k not in drop and not k.startswith("RCLONE_")}
        self.env.update(PE_ROOT=str(sandbox), PE_FAKE="1", PYTHONPATH=str(poison),
                        PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                  "http_proxy", "https_proxy", "all_proxy"):
            self.env[k] = DEAD_PROXY
        # The remote is a folder in the sandbox, and rclone reads an empty config
        # of ours: nothing here can name, or read, a remote of the owner's.
        conf = scratch / "rclone.conf"
        conf.write_text("", encoding="utf-8")
        self.env.update(DRIVE_REMOTE=str(self.remote), RCLONE_CONFIG=str(conf))

    def pe(self, verb: str, *args: str, code: "int | None" = 0,
           env: "dict[str, str | None] | None" = None):
        """`./pe <verb> <args>` from the project root, as a person types it.
        `env` changes the child's environment for this one run; None unsets."""
        argv = [PE, verb, *args]
        child = dict(self.env)
        for k, v in (env or {}).items():
            if v is None:
                child.pop(k, None)
            else:
                child[k] = v
        p = subprocess.run(argv, cwd=CODE_ROOT, env=child, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=300)
        self.last = (argv, p)
        if self.verbose:
            print(f"    $ {self.show(' '.join(argv))}   -> exit {p.returncode}")
            for line in (p.stdout + p.stderr).rstrip().splitlines():
                print("      " + self.show(line))
        if p.returncode == 97 or "fal.py choke point leaked" in p.stderr:
            raise Fail(f"./pe {verb} imported fal_client — a call went around fal.py")
        if code is not None and p.returncode != code:
            raise Fail(f"./pe {verb} {' '.join(args)} exited {p.returncode}, expected {code}")
        return p

    def refused(self, verb: str, *args: str, code: int, says: str,
                env: "dict[str, str | None] | None" = None):
        """A verb that must be refused: its exit, its words, and nothing changed
        anywhere in the job."""
        before = hashes(self.job)
        p = self.pe(verb, *args, code=code, env=env)
        check(says in p.stderr, f"./pe {verb} {' '.join(args)} was not refused with {says!r}")
        check(f"FAILED {verb} {JOB} (exit {code})" in p.stdout,
              f"./pe {verb} did not end with its FAILED line")
        check(hashes(self.job) == before, f"the refused ./pe {verb} changed the job")
        return p

    def show(self, text: str) -> str:
        return text.replace(str(self.sb), "<sandbox>")

    def tail(self, n: int = 15) -> str:
        if not self.last:
            return ""
        argv, p = self.last
        lines = (p.stdout + p.stderr).rstrip().splitlines()[-n:]
        return "\n".join([f"    $ {self.show(' '.join(argv))}   -> exit {p.returncode}"]
                         + ["      " + self.show(l) for l in lines])

    def checkpoint(self, name: str) -> None:
        if self.snapshot:
            self.checkpoints.append({"name": name,
                                     "files": describe(self.sb, self.texts, self.scratch)})
        if self.golden and name in V1_CHECKPOINTS:
            self.photos[name] = photographs(self.sb)

    def stage_folders(self) -> "list[str]":
        """The stage folders the job has reached; the others exist, holding only
        the hidden marker (`jobs.scaffold()`)."""
        return sorted(p.name for p in self.job.iterdir()
                      if p.is_dir() and not (p / ".not_reached").exists())

    def all_stage_folders(self) -> "list[str]":
        return sorted(p.name for p in self.job.iterdir()
                      if p.is_dir() and not p.name.endswith(".partial"))


# -------------------------------------------------------------------- steps

def step_fetch(t: Test) -> None:
    inbox = t.sb / INBOX
    p = t.pe("fetch", code=1)
    check("--name is required when taking the inbox or a link" in p.stderr,
          "fetch took the inbox with no --name")
    check((inbox / SHOOT).is_dir(), "the refused fetch touched the inbox")
    check(not (t.sb / JOBS).exists() or not any((t.sb / JOBS).iterdir()),
          "the refused fetch left something in jobs/")

    p = t.pe("fetch", "--name", SHOOT)
    n = len(t.state["files"])
    check(f"  adopted   {SHOOT}" in p.stdout, "the inbox was not adopted")
    check(f"photos      {n}  (0 raw, {n} jpeg/tiff)" in p.stdout,
          f"fetch did not count {n} photos")
    check(f"DONE fetch {JOB}" in p.stdout, f"fetch did not end with DONE fetch {JOB}")
    jobs_here = sorted(x.name for x in (t.sb / JOBS).iterdir() if not x.name.startswith("."))
    check(jobs_here == [JOB_DIR, "index.md"], f"jobs/ holds {jobs_here}, not {JOB_DIR} alone")
    check(not [x for x in (t.sb / JOBS / ".incoming").iterdir()],
          "jobs/.incoming still holds something after the job was born")
    check(not [x for x in inbox.iterdir() if not x.name.startswith(".")],
          "inbox/ still holds something after the adoption")
    check(t.stage_folders() == [S0], f"the new job holds {t.stage_folders()}")
    check(t.all_stage_folders() == [S0, S1, S2, S3],
          f"the new job does not show every stage folder: {t.all_stage_folders()}")
    src = t.sel / "source" / SHOOT
    got = sorted(x.relative_to(src).as_posix() for x in src.rglob("*") if x.is_file())
    check(got == sorted(f["rel"] for f in t.state["files"]),
          "0_selection/source/ does not hold exactly the delivery")
    report = (t.sel / "fetch.md").read_text(encoding="utf-8")
    check(report.startswith(f"# {SHOOT} — Fetch report"), "fetch.md is not titled by the delivery")
    check("| Asked for | everything in `inbox/` |" in report and "None" not in report,
          "fetch.md does not say it took the inbox")
    check(f"./pe fetch --job {N} --expect" in p.stdout and "None" not in p.stdout,
          "fetch's re-check command is not ./pe fetch --job N")
    card = (t.job / "job.md").read_text(encoding="utf-8")
    check(card.startswith(f"# {JOB} — {SHOOT}\n\n**Delivery:** {SHOOT}\n**Born:** ")
          and f"**Source:** from `inbox/`: `{SHOOT}`\n" in card
          and "\n## Entered selection " in card, f"job.md reads {card[:200]!r}")
    rows = [l for l in (t.sb / JOBS / "index.md").read_text(encoding="utf-8").splitlines()
            if l.startswith(f"| {JOB} |")]
    check(len(rows) == 1 and f"| {SHOOT} |" in rows[0] and "| selection | 26 |" in rows[0]
          and f"]({JOB_DIR}/) |" in rows[0], f"index.md has {rows}")
    check(next_line(p) == f"./pe select {N}", f"fetch's next is {next_line(p)!r}")

    p = t.pe("fetch", "--name", SHOOT, code=1)
    check("nothing to do." in p.stderr, "fetch with an empty inbox was not refused")


def step_refusals_at_selection(t: Test) -> None:
    says = f"error: {JOB} is at selection, not edit; the command for that stage is ./pe select {N}"
    t.refused("edit", N, "--no-serve", code=2, says=says)
    t.refused("mark", N, "--no-serve", code=2, says=f"error: {JOB} is at selection, not watermark;")
    t.refused("approve", N, code=2,
              says=f"error: {JOB} is at selection — approve applies at edit or watermark;")
    p = t.pe("status", N)
    check(p.stdout.startswith(f"{JOB} · {SHOOT} · selection\n  26 camera files\n")
          and next_line(p) == f"./pe select {N}", f"./pe status {N} reads {p.stdout!r}")


def step_select(t: Test) -> None:
    files = t.state["files"]
    n = len(files)
    p = t.pe("select", N, "--no-serve")
    check("type        B — JPEG, rooms named in the filenames" in p.stdout,
          "the delivery did not profile as type B")
    check(f"scenes      {n}\n" in p.stdout, f"select did not see {n} scenes")
    check(f"angles      {n - 1} distinct  (biggest cluster 2 scenes" in p.stdout,
          "the near-duplicate pair did not collapse into one angle, alone")
    proxies = sorted(x.name for x in (t.sel / "proxies").iterdir())
    check(proxies == sorted(Path(f["rel"]).stem + ".jpg" for f in files),
          "0_selection/proxies/ is not one proxy per photo")
    check((t.sel / "profile.md").read_text(encoding="utf-8").startswith(
        f"# {SHOOT} — delivery profile"), "no profile.md titled by the delivery")

    cat = catalog(t.sel)
    check(len(cat) == n, f"rooms.md has {len(cat)} rows, not {n}")
    for f in files:
        row = cat.get(Path(f["rel"]).name)
        check(row is not None, f"{f['rel']} has no row in rooms.md")
        if f["label"]:
            want = SLUG[nfc(f["label"])]
            check((row["code"], row["seen"], row["source"]) == (want, want, "filename"),
                  f"{f['rel']}: {row['code']}/{row['seen']}/{row['source']}, "
                  f"not {want} confirmed from the filename")
            check(nfc(row["label"]) == nfc(f["label"]), f"{f['rel']}: label {row['label']!r}")
    img = cat["IMG_4821.JPG"]
    check(img["label"] == "—" and img["source"] == "vision",
          f"the unlabelled photo is {img['label']}/{img['source']}, not named from the picture")
    check(img["code"] not in ("BATHROOM", "UNIDENTIFIED"),
          f"the unlabelled photo came back {img['code']}")
    bath = sorted(k for k, r in cat.items() if r["code"] == "BATHROOM")
    check(bath == [f"6_Banheiro_{i}.JPG" for i in range(1, 5)],
          "something besides the bathroom was filed as BATHROOM — WC- read as a room?")
    check(not any("WC" in r["label"] for r in cat.values()),
          "the property's folder was taken as a room label")
    check((t.sel / "rooms.md").read_text(encoding="utf-8").startswith(f"# {SHOOT} — Rooms"),
          "rooms.md is not titled by the delivery")

    sel = t.sel / "selection.md"
    check(sel.is_file(), "select wrote no selection.md")
    chosen = selection_picks(sel)
    sheet = Sheet(t.sel / "review.html")
    check(len(sheet.boxes) == n, "the sheet does not show every photo")
    check(chosen and sheet.ticked() == chosen,
          "the sheet's ticks are not the ranking pass's picks")
    check(f"vision      {len(chosen)} pre-ticked" in p.stdout, "no vision summary line")
    t.state["standin"] = img["code"]
    check(sheet.rooms == WALK[:-1] + sorted(WALK[-1:] + [f"{img['code']}_01"]),
          f"the sheet's rooms are not in walkthrough order: {sheet.rooms}")
    pair = [b for b in sheet.boxes if b["pick"] in TWIN or b["pick"] in TWIN.values()]
    seconds = [b["pick"] for b in pair if not b["best"]]
    check(len(pair) == 2 and len(seconds) == 1, "the near-duplicate pair is not one tile plus its second")
    check(seconds[0] not in chosen, "the ranking pass was offered a near-duplicate's second frame")
    t.state["second"] = seconds[0]

    launcher = t.sel / "Open.command"
    check(launcher.is_file() and os.access(launcher, os.X_OK), "no executable Open.command")
    body = launcher.read_text(encoding="utf-8")
    check(f"exec ./pe open {N}\n" in body and f"export PE_ROOT={shlex.quote(str(t.sb))}" in body
          and f"cd {shlex.quote(str(CODE_ROOT))} || exit 1" in body,
          "Open.command does not reopen the page with ./pe open on this data root")
    check(f"./pe open {N}" in sheet.html, "the sheet does not name ./pe open")
    check(next_line(p) == f"./pe open {N}", f"select's next is {next_line(p)!r}")


def step_select_free(t: Test) -> None:
    sheet = Sheet(t.sel / "review.html")
    rooms = [s["room"] for s in sheet.selects]
    groups = [[x.strip() for x in s["files"].split("+")] for s in sheet.selects]

    def move(name: str, to: str) -> str:
        i = next(i for i, g in enumerate(groups) if name in g)
        if to.startswith("new:"):
            to = next_free(to[4:], sheet.rooms + [r for r in rooms if r not in sheet.rooms],
                           sheet.payload["tokens"]["roomRe"])
        rooms[i] = to
        return to

    move(MOVE_TO_ROOM[0], MOVE_TO_ROOM[1])
    new = move(MOVE_TO_NEW[0], "new:" + MOVE_TO_NEW[1])
    check(new == f"{MOVE_TO_NEW[1]}_02", f"a new {MOVE_TO_NEW[1]} would make {new}")
    move(MOVE_LABELLED[0], MOVE_LABELLED[1])
    other = move(MOVE_TO_OTHER[0], "new:" + MOVE_TO_OTHER[1])
    check(other == f"{MOVE_TO_OTHER[1]}_02", f"a new {MOVE_TO_OTHER[1]} would make {other}")
    want = {f: room for g, room in zip(groups, rooms) for f in g}
    text, changed = catalog_text(sheet.payload, want)
    check(changed == 4, f"the page would rewrite {changed} row(s), not 4")
    write_like_server(t.sel / "rooms.md", text)

    p = t.pe("select", N, "--free", "--no-serve")
    n = len(t.state["files"])
    check(f"{n} name(s) kept from rooms.md" in p.stdout,
          "the free re-run did not take the catalogue")
    cat = catalog(t.sel)
    img, q = cat[MOVE_TO_ROOM[0]], cat[MOVE_TO_NEW[0]]
    check((img["code"], img["seen"], img["index"], img["source"])
          == ("LIVING", t.state["standin"], "01", "manual"),
          f"the moved photo reads {img}")
    check((q["code"], q["seen"], q["index"], q["source"])
          == ("BEDROOM", "BEDROOM", "02", "manual"), f"the split photo reads {q}")
    check(all(cat[f"5_Quarto_{i}.JPG"]["index"] == "01" for i in (1, 2, 3)),
          "the rest of the bedroom left BEDROOM_01")
    # A photograph you move joins the room you name, whatever its file says: its
    # label is the photographer's word for where it was taken, not a second room.
    moved = cat[MOVE_LABELLED[0]]
    check((moved["code"], moved["seen"], moved["index"], moved["source"])
          == ("KITCHEN", "LIVING", "01", "manual"), f"the moved labelled photo reads {moved}")
    check(all(cat[f"3_Cozinha_{i}.JPG"]["index"] == "01" for i in range(1, 5)),
          "moving a labelled photo into the kitchen renumbered the kitchen")
    # Sent to a new room of another kind, it keeps the number the sheet gave it:
    # the row says the room, the index and `manual` together, and the catalogue
    # honours all three — it used to keep the room and drop the number, and the
    # photo joined BATHROOM_01.
    away = cat[MOVE_TO_OTHER[0]]
    check((away["code"], away["seen"], away["index"], away["source"])
          == ("BATHROOM", "LIVING", "02", "manual"),
          f"the photo sent to a new {MOVE_TO_OTHER[1]} reads {away}")
    check(all(cat[f"6_Banheiro_{i}.JPG"]["index"] == "01" for i in range(1, 5)),
          "the new bathroom took the bathroom's photos with it")
    check("> **Not verified.**" in (t.sel / "rooms.md").read_text(encoding="utf-8"),
          "a --free catalogue does not say it is unverified")
    sheet = Sheet(t.sel / "review.html")
    by = {b["pick"]: b for b in sheet.boxes}
    check("BEDROOM_02" in sheet.rooms and f"{t.state['standin']}_01" not in sheet.rooms,
          f"the sheet's rooms are {sorted(sheet.rooms)}")
    check(by[MOVE_TO_ROOM[0]]["room"] == "LIVING_01" and by[MOVE_TO_NEW[0]]["room"] == "BEDROOM_02"
          and by[MOVE_LABELLED[0]]["room"] == "KITCHEN_01"
          and by[MOVE_TO_OTHER[0]]["room"] == "BATHROOM_02",
          "the four corrected photos are not under their new rooms")
    check("KITCHEN_02" not in sheet.rooms, "the moved labelled photo made a KITCHEN_02 of its own")
    check([b["pick"] for b in sheet.boxes if b["room"] == "BATHROOM_02"] == [MOVE_TO_OTHER[0]],
          "BATHROOM_02 does not hold exactly the photo sent there")
    walk = WALK[:4] + ["BEDROOM_02"] + WALK[4:-1] + ["BATHROOM_02"] + WALK[-1:]
    check(sheet.rooms == walk, f"the sheet's rooms are not in walkthrough order: {sheet.rooms}")
    check(not sheet.ticked(), "the free re-run ticked something")
    check(next_line(p) == f"./pe open {N}", f"select --free's next is {next_line(p)!r}")


def step_picks(t: Test) -> None:
    sheet = Sheet(t.sel / "review.html")
    chosen = set(PICKS) | {t.state["second"]}
    check(chosen <= {b["pick"] for b in sheet.boxes}, "a pick is not on the sheet")
    check(sheet.payload.get("picksHeader") == PICKS_HEADER,
          f"the sheet writes the header {sheet.payload.get('picksHeader')!r}")
    check("note ? name + '   # ' + note : name" in sheet.html,
          "the sheet no longer writes a note as `name   # note`")
    text = picks_text(sheet, chosen, {PICKS[0]: PICK_NOTE})
    path = t.sel / "picks.txt"
    write_like_server(path, text)
    before = path.read_bytes()

    # A full select — the rooms checked again and the ranking pass run again —
    # so that the file has something fresh to outrank.
    p = t.pe("select", N, "--no-serve")
    check(f"picks       {len(chosen)} tick(s) restored from picks.txt — the file decides"
          in p.stdout, "the re-run did not say it restored the picks")
    sheet = Sheet(t.sel / "review.html")
    check(sheet.ticked() == chosen, "the sheet's ticks are not exactly picks.txt")
    check(sheet.notes.get(PICKS[0]) == PICK_NOTE, "the note did not come back under its photo")
    vision = selection_picks(t.sel / "selection.md")
    check(vision - chosen, "the ranking pass took nothing the file left out — nothing shows the noes win")
    check(chosen - vision, "the file picked nothing the ranking pass did not — nothing shows the yeses win")
    check(path.read_bytes() == before, "select rewrote picks.txt")
    order = [l.split("   # ")[0] for l in text.splitlines() if not l.startswith("#")]
    by_room = {b["pick"]: b["room"] for b in sheet.boxes}
    seen = [r for i, r in enumerate(by_room[f] for f in order)
            if i == 0 or r != by_room[order[i - 1]]]
    check(seen == WALK[:4] + ["BEDROOM_02"] + WALK[4:],
          f"picks.txt does not follow the walkthrough: {seen}")
    cat = catalog(t.sel)
    check(all((cat[f]["code"], cat[f]["index"]) == (room[:-3], room[-2:]) for f, room in
              (MOVE_TO_ROOM, (MOVE_TO_NEW[0], "BEDROOM_02"), MOVE_LABELLED,
               (MOVE_TO_OTHER[0], "BATHROOM_02")))
          and all(cat[f"3_Cozinha_{i}.JPG"]["index"] == "01" for i in range(1, 5)),
          "checking the rooms again undid a correction")
    check(next_line(p) == f"./pe develop {N}", f"with picks, select's next is {next_line(p)!r}")
    t.state["order"] = [l.split("   # ")[0] for l in text.splitlines() if not l.startswith("#")]


def step_develop_fails(t: Test) -> None:
    victim = t.sel / "source" / SHOOT / UNREADABLE
    good = victim.read_bytes()
    victim.write_bytes(b"not a photograph")
    try:
        card = (t.job / "job.md").read_bytes()
        p = t.pe("develop", N, code=1)
        check(f"=== 8 developed · 1 failed" in p.stdout, "develop did not fail exactly one pick")
        check("so nothing was built" in p.stderr, "develop did not say nothing was built")
        check(t.stage_folders() == [S0], f"the failed develop left {t.stage_folders()}")
        check(not (t.job / f"{S1}.partial").exists(), "the failed develop left 1_edit.partial/")
        check(not (t.job / "gate.md").exists(), "the failed develop recorded a selection round")
        check((t.job / "job.md").read_bytes() == card, "the failed develop wrote into job.md")
        check(f"FAILED develop {JOB} (exit 1)" in p.stdout
              and next_line(p) == f"./pe develop {N}", "after the failure, develop is not next")
    finally:
        victim.write_bytes(good)


def step_develop(t: Test) -> None:
    selection_before = hashes(t.sel)
    p = t.pe("develop", N)
    check("=== 9 developed · 0 failed" in p.stdout, "develop did not develop 9")
    check(t.stage_folders() == [S0, S1], f"the job holds {t.stage_folders()}")
    check(not (t.job / f"{S1}.partial").exists(), "1_edit.partial/ is still there")
    cat = catalog(t.sel)
    expected, counters = {}, {}
    for src in t.state["order"]:
        r = cat[src]
        key = (r["code"], int(r["index"]))
        counters[key] = counters.get(key, 0) + 1
        expected[f"{key[0]}_{key[1]:02d}_{counters[key]:04d}.jpg"] = src
    got = sorted(x.name for x in t.edit.iterdir())
    check(got == sorted(expected), f"1_edit/ holds {got}")
    for name, src in (("BEDROOM_02_0001.jpg", MOVE_TO_NEW[0]), ("LIVING_01_0003.jpg", MOVE_TO_ROOM[0]),
                      ("SUITE_01_0001.jpg", "4_Suíte 1_1.JPG"),
                      ("LAUNDRY_01_0001.jpg", "DSC_0101.JPG")):
        check(expected.get(name) == src, f"{name} is not {src}")
    sizes = {"2_Sala Cobertura_11.JPG": (2400, 1600), "6_Banheiro_3.JPG": TALL}
    for name, src in expected.items():
        check(size_of(t.edit / name) == sizes.get(src, SIZE), f"{name} is {size_of(t.edit / name)}")

    card = (t.job / "job.md").read_text(encoding="utf-8")
    check(card.startswith(f"# {JOB} — {SHOOT}\n\n**Delivery:** {SHOOT}\n"),
          "develop rewrote job.md's header")
    check(f"\n## Developed " in card
          and f"9 photo(s) of {len(t.state['files'])} delivered" in card,
          "job.md has no Developed block")
    for name, src in expected.items():
        check(f"| `{name}` | `{src}` |" in card, f"job.md does not say {name} came from {src}")
    check(card.index("## Developed ") < card.index("## Entered edit "),
          "job.md does not record the develop before the advance")
    record = (t.job / "gate.md").read_text(encoding="utf-8")
    check("## selection · round 1 · " in record and f"| `{PICKS[0]}` | ok | {PICK_NOTE} |" in record,
          "gate.md does not record the selection with its note")
    check(hashes(t.sel) == selection_before, "develop changed something in 0_selection/")
    check(next_line(p) == f"./pe edit {N}", f"develop's next is {next_line(p)!r}")
    t.state["names"] = expected

    t.refused("develop", N, code=2, says=f"error: {JOB} is at edit, not selection;")

    # `--force` with no paid edit yet: the stage is built again, byte for byte,
    # and the only thing it removes is the stage it replaces.
    photos = hashes(t.edit)
    p = t.pe("develop", N, "--force")
    check(hashes(t.edit) == photos, "develop --force did not rebuild 1_edit/ byte for byte")
    check(hashes(t.sel) == selection_before, "develop --force changed something in 0_selection/")
    check(t.stage_folders() == [S0, S1], f"after --force the job holds {t.stage_folders()}")
    record = (t.job / "gate.md").read_text(encoding="utf-8")
    check("## selection · round 2 · " in record, "develop --force recorded no second selection round")
    check((t.job / "job.md").read_text(encoding="utf-8").count("\n## Developed ") == 2,
          "job.md does not record both develops")


def edit_size(name: str, src: str) -> "tuple[int, int]":
    return {"2_Sala Cobertura_11.JPG": (2048, 1365), "6_Banheiro_3.JPG": TALL}.get(src, SIZE)


def step_edit(t: Test) -> None:
    # What the selection page's Confirm button runs: develop, then the edit,
    # chained. `--force` because step 7 left the job at edit with no paid edit.
    p = t.pe("develop", N, "--force", "--then-edit")
    check(f"DONE develop {JOB}" in p.stdout and f"DONE edit {JOB}" in p.stdout,
          "develop --then-edit did not develop and then edit")
    check(f"=== {JOB}: 9 ok · 0 failed" in p.stdout, "the edit run did not do 9")
    check("opening in a Terminal window" not in p.stdout,
          "the self-test opened a Terminal window (PE_FAKE must stop serve.hand_over)")
    for name, src in t.state["names"].items():
        stem = Path(name).stem
        edit, log = t.edit / f"{stem}_edit.jpg", t.edit / f"{stem}_log.md"
        check(edit.is_file() and log.is_file(), f"{stem} has no _edit.jpg or _log.md")
        check(size_of(edit) == edit_size(name, src), f"{edit.name} is {size_of(edit)}")
        text = log.read_text(encoding="utf-8")
        check(f"| Source | `{name}` ·" in text and "| Uploaded source | fake://" in text,
              f"{log.name} does not record its source and upload")
    for f in ("review.html", "gate.txt", "Open.command"):
        check((t.edit / f).is_file(), f"no 1_edit/{f}")
    check(not live_lines(t.edit / "gate.txt"), "gate.txt is not the empty stub")
    check("- Phase: 1 — edit" in (t.job / "job.md").read_text(encoding="utf-8"),
          "job.md has no phase-1 run block")
    check(t.stage_folders() == [S0, S1], "the edit run made a stage folder")
    check(next_line(p) == f"./pe approve {N}", f"edit's next is {next_line(p)!r}")

    # What `Open.command` runs: the page redrawn, and nothing processed or sent.
    edits, sent = mtimes(t.edit, "*_edit.jpg"), sorted((t.sb / ".fake-fal").iterdir())
    p = t.pe("open", N, "--no-serve")
    check(f"DONE open {JOB}" in p.stdout and (t.edit / "review.html").is_file(),
          "./pe open did not redraw the edit page")
    check(mtimes(t.edit, "*_edit.jpg") == edits and sorted((t.sb / ".fake-fal").iterdir()) == sent,
          "./pe open edited or uploaded something")


def step_missing_edit(t: Test) -> None:
    victim = "KITCHEN_01_0001"
    (t.edit / f"{victim}_edit.jpg").unlink()
    p = t.pe("approve", N, code=1)
    check(f"error: 1 photo(s) of {JOB} have no result:" in p.stderr and victim in p.stderr,
          "approve did not refuse a job with a missing edit")
    check(t.stage_folders() == [S0, S1], "the refused approve moved the job on")
    check(next_line(p) == f"./pe edit {N}", f"with an edit missing, next is {next_line(p)!r}")

    paid = hashes(t.edit)
    p = t.pe("develop", N, "--force", code=1)
    check("already holds 8 paid result(s)" in p.stderr, "develop --force did not refuse over paid edits")
    check(hashes(t.edit) == paid, "the refused develop --force touched 1_edit/")

    before = mtimes(t.edit, "*_edit.jpg")
    p = t.pe("edit", N, "--no-serve")
    check(f"{JOB} · edit · 1 photo(s) (8 already done, skipped)" in p.stdout,
          "the re-run did not do exactly the missing one")
    check((t.edit / f"{victim}_edit.jpg").is_file(), f"{victim} still has no edit")
    check(mtimes(t.edit, "*_edit.jpg").items() >= before.items(), "the re-run rewrote another edit")


def step_rework(t: Test) -> None:
    target, kept = "LIVING_01_0001", "KITCHEN_01_0001"
    gate, record = t.edit / "gate.txt", t.job / "gate.md"
    page = GatePage(t.edit / "review.html")

    def refused(text, says):
        write_like_server(gate, text)
        snap = gate.read_bytes(), record.read_bytes()
        p = t.pe("edit", N, "--rework", "--no-serve", code=1)
        check(says in p.stderr, f"--rework was not refused with {says!r}")
        check((gate.read_bytes(), record.read_bytes()) == snap,
              "a refused --rework changed gate.txt or gate.md")
        check(not list(t.edit.glob("*_edit_r*.jpg")), "a refused --rework shelved an edit")
        return p

    p = refused(gate_text(page, {target: (True, "", ""), kept: (False, KEEP_NOTE, "")}),
                "error: 1 photo(s) marked with no comment:")
    check(target in p.stderr, "the refusal does not name the silent photo")
    refused(gate_text(page, {kept: (False, KEEP_NOTE, "")}), "has only `note` lines")
    # A request in the grammar before this one, a bare name: an error naming the
    # line, never a photo quietly read the wrong way round.
    refused(f"{page.header}\n{target}   # {ASK}\n", f"line 2: {target}   # {ASK}")

    old = (t.edit / f"{target}_edit.jpg").read_bytes()
    others = {k: v for k, v in mtimes(t.edit, "*_edit.jpg").items() if not k.startswith(target)}
    write_like_server(gate, gate_text(page, {target: (True, ASK, ""), kept: (False, KEEP_NOTE, "")}))
    p = t.pe("status", N)
    check(next_line(p) == f"./pe edit {N} --rework",
          f"with a photo sent back, status says {next_line(p)!r}")
    p = t.pe("edit", N, "--rework", "--no-serve")
    check(f"retouch     1 photo(s) back: {target}" in p.stdout
          and f"{JOB} · retouch · 1 photo(s)" in p.stdout, "--rework did not retouch just the one")
    shelved = t.edit / f"{target}_edit_r1.jpg"
    check(shelved.is_file() and shelved.read_bytes() == old, "the old edit was not shelved as _edit_r1")
    check((t.edit / f"{target}_edit.jpg").read_bytes() != old, "the edit did not change")
    log = (t.edit / f"{target}_log.md").read_text(encoding="utf-8")
    check("## Retouch 1 — " in log and f"| Human instruction | {ASK} |" in log
          and f"| Previous edit | `{target}_edit_r1.jpg` |" in log
          and "reused from the log" in log, "the retouch was not appended to the log")
    check({k: v for k, v in mtimes(t.edit, "*_edit.jpg").items() if not k.startswith(target)} == others,
          "the retouch touched another photo")
    rec = record.read_text(encoding="utf-8")
    check("## edit · round 1 · " in rec and f"| `{target}` | redo | {ASK} |" in rec
          and f"| `{kept}` | ok | {KEEP_NOTE} |" in rec, "gate.md does not record the round")
    check(not live_lines(gate), "gate.txt was not reset after the retouch")
    check("- Phase: 3 — retouch" in (t.job / "job.md").read_text(encoding="utf-8"),
          "job.md has no phase-3 run block")
    third = GatePage(t.edit / "review.html").item(target).get("c") or {}
    check(third.get("src") == f"{target}_edit_r1.jpg",
          "the page does not show the replaced edit as a third pane")
    check(next_line(p) == f"./pe approve {N}", f"after the retouch, next is {next_line(p)!r}")


def step_edit_approve(t: Test) -> None:
    kept = "KITCHEN_01_0001"
    t.refused("edit", N, "--approve", code=2, says=f"use ./pe approve {N}")
    t.refused("mark", N, "--no-serve", code=2, says=f"error: {JOB} is at edit, not watermark;")
    page = GatePage(t.edit / "review.html")
    write_like_server(t.edit / "gate.txt", gate_text(page, {"LIVING_01_0002": (True, "", "")}))
    p = t.pe("approve", N, code=1)
    check("error: gate.txt still marks 1 photo(s) to redo:" in p.stderr
          and "LIVING_01_0002" in p.stderr, "approve did not refuse a photo marked to go back")
    check(t.stage_folders() == [S0, S1], "the refused approve moved the job on")

    # Clearing takes the ticks off; what is written in a box stays, as a note.
    write_like_server(t.edit / "gate.txt", gate_text(page, {kept: (False, KEEP_NOTE, "")}))
    p = t.pe("approve", N)
    check("discarded   1 earlier retouch version(s)" in p.stdout
          and f"approved    {JOB} · 9 photo(s)" in p.stdout, "approve did not say what it did")
    check(t.stage_folders() == [S0, S1, S2], f"the job holds {t.stage_folders()}")
    check(not any(t.wm.iterdir()), "2_watermark/ was born holding something")
    for f in ("review.html", "gate.txt", "Open.command"):
        check(not (t.edit / f).exists(), f"1_edit/{f} outlived the approval")
    check(not list(t.edit.glob("*_edit_r*.jpg")), "the shelved edit outlived the approval")
    for name in t.state["names"]:
        stem = Path(name).stem
        check(all((t.edit / f).is_file() for f in (name, f"{stem}_edit.jpg", f"{stem}_log.md")),
              f"{stem} is no longer whole in 1_edit/")
    rec = (t.job / "gate.md").read_text(encoding="utf-8")
    check("## edit · round 2 · " in rec and "0 sent back · 9 approved" in rec
          and rec.count(f"| `{kept}` | ok | {KEEP_NOTE} |") == 2, "gate.md does not record the approval")
    check("\n## Entered watermark " in (t.job / "job.md").read_text(encoding="utf-8"),
          "job.md does not record the advance")
    check(next_line(p) == f"./pe mark {N}", f"approve's next is {next_line(p)!r}")


def step_mark(t: Test) -> None:
    p = t.pe("mark", N, "--no-serve")
    check(f"=== {JOB}: 9 marked" in p.stdout, "the mark was not put on 9")
    for name, src in t.state["names"].items():
        final = t.wm / f"{Path(name).stem}_final.jpg"
        check(final.is_file() and size_of(final) == edit_size(name, src), f"{final.name} missing or resized")
    check(not list(t.edit.glob("*_final*")), "a _final landed in 1_edit/")
    inks = inks_of(t.wm / "watermark.md")
    check(len(inks) == 9, "watermark.md does not have a row per photo")
    check(set(inks.values()) == {"dark", "light"}, "the delivery did not exercise both inks")
    for f in ("review.html", "gate.txt", "Open.command"):
        check((t.wm / f).is_file(), f"no 2_watermark/{f}")
    check(next_line(p) == f"./pe approve {N}", f"mark's next is {next_line(p)!r}")

    target = "BATHROOM_01_0001"
    auto = inks[target]
    force = "light" if auto == "dark" else "dark"
    page = GatePage(t.wm / "review.html")
    check(target in page.keys and f"ink={force}" in page.inks, "the page offers no such ink")
    write_like_server(t.wm / "gate.txt",
                      gate_text(page, {target: (True, INK_NOTE, f"ink={force}")}))
    before = mtimes(t.wm, "*_final.jpg")
    p = t.pe("mark", N, "--rework", "--no-serve")
    check("rework      1 photo(s), 1 file(s) deleted" in p.stdout
          and f"{JOB} · 1 photo(s) (8 already marked) · no API, no cost" in p.stdout,
          "--rework did not re-mark just the one")
    after = mtimes(t.wm, "*_final.jpg")
    mine = f"{target}_final.jpg"
    check(after[mine] != before[mine], f"{mine} was not re-marked")
    check({k: v for k, v in after.items() if k != mine} == {k: v for k, v in before.items() if k != mine},
          "--rework touched another photo")
    inks2 = inks_of(t.wm / "watermark.md")
    check(inks2[target] == force and all(inks2[k] == v for k, v in inks.items() if k != target),
          "watermark.md does not show the forced ink on that photo alone")
    check(f"| `{target}` | redo | {INK_NOTE} · `ink={force}` |"
          in (t.job / "gate.md").read_text(encoding="utf-8"), "gate.md does not record the forced ink")
    t.checkpoint("marked")

    before = mtimes(t.wm, "*_final.jpg")
    p = t.pe("mark", N, "--rebrand", "--no-serve")
    check(f"{JOB} · 9 photo(s) · no API, no cost" in p.stdout, "--rebrand did not re-mark all")
    after = mtimes(t.wm, "*_final.jpg")
    check(all(after[k] != v for k, v in before.items()), "--rebrand left a photo unmarked")
    # v1: a forced ink lasts one run — `--rebrand` puts the measured one back.
    check(inks_of(t.wm / "watermark.md")[target] == auto, "--rebrand kept the forced ink")


def step_deliver(t: Test) -> None:
    names = t.state["names"]
    finals = hashes(t.wm)
    # No remote configured — DRIVE_REMOTE set, and empty, so no `.env` can fill it.
    p = t.pe("approve", N, env={"DRIVE_REMOTE": ""})
    check(f"approved    {JOB} · 9 photo(s)" in p.stdout, "the mark's approval did not say so")
    check(f"!! NOT DELIVERED  {JOB} stays on this disk, approved, at delivery; nothing "
          "was removed." in p.stderr and "DRIVE_REMOTE is not set" in p.stderr
          and f"!! When that is fixed: ./pe upload {N}" in p.stderr,
          "the approval did not say loudly that the job was not delivered, and how to")
    check(f"DONE approve {JOB}" in p.stdout, "the approval did not end DONE")
    check((t.sel / "proxies").is_dir() and (t.sel / "review.html").is_file(),
          "a delivery that never started removed something")
    check(t.stage_folders() == [S0, S1, S2, S3], f"the job holds {t.stage_folders()}")
    got = sorted(x.name for x in t.dl.iterdir())
    check(got == sorted(f"{Path(n).stem}_final.jpg" for n in names),
          f"3_delivery/ holds {got}, not the nine finals")
    check(all(hashes(t.dl)[f] == finals[f] for f in got), "a final changed on its way to 3_delivery/")
    check(sorted(x.name for x in t.wm.iterdir()) == ["watermark.md"],
          f"2_watermark/ still holds {sorted(x.name for x in t.wm.iterdir())}")
    check(not [x for x in t.job.iterdir() if x.name.endswith(".partial")],
          "a .partial folder outlived the approval")
    rec = (t.job / "gate.md").read_text(encoding="utf-8")
    check("## watermark · round 2 · " in rec, "gate.md does not record the approval of the mark")
    check("\n## Entered delivery " in (t.job / "job.md").read_text(encoding="utf-8"),
          "job.md does not record the advance")
    check(next_line(p) == f"./pe upload {N}", f"after approval, status says {next_line(p)!r}")
    rows = index_rows(t)
    check(len(rows) == 1 and "| delivery | 9 |" in rows[0], f"index.md has {rows}")

    t.refused("mark", N, "--no-serve", code=2,
              says=f"error: {JOB} is at delivery, not watermark; the command for that "
                   f"stage is ./pe upload {N}")
    t.refused("approve", N, code=2, says=f"error: {JOB} is at delivery — approve applies")
    t.refused("open", N, "--no-serve", code=2, says="there is no page to open there")
    p = t.pe("status")
    check(p.stdout.startswith(f"{JOB} · {SHOOT} · delivery\n"
                              "  26 camera files · 9 picks · 9 photos · 9 edits · 9 finals\n"
                              f"  next: ./pe upload {N}   free · "),
          f"./pe status reads {p.stdout!r}")
    check(not any((t.sb / JOBS / ".incoming").iterdir()), "jobs/.incoming is not empty")
    t.state["finals"] = hashes(t.dl)


SECOND = "WC-00124 - Casa Dois"


def step_fetch_short(t: Test) -> None:
    """After the flow, so no checkpoint carries it: a delivery that came up
    short is not made a job; completed and fetched again it is, numbered on;
    `--job` adds to it while it is at selection, and to no job past that."""
    inbox, incoming = t.sb / INBOX, t.sb / JOBS / ".incoming"
    room = [f for f in plan() if f["rel"].startswith("3_Cozinha_")]
    for minute, f in enumerate(room[:2]):
        paint(inbox / SECOND / f["rel"], f, minute)
    index = (t.sb / JOBS / "index.md").read_bytes()
    p = t.pe("fetch", "--name", SECOND, "--expect", "3", code=3)
    left = sorted(incoming.iterdir())
    check(len(left) == 1 and left[0].name.startswith("WC-00124-Casa-Dois-")
          and f"left        {left[0]}" in p.stdout,
          "the short delivery was not left in jobs/.incoming/, named")
    check("!! 1 photo(s) MISSING — 2 arrived, 3 expected." in p.stdout
          and "FAILED fetch (exit 3)" in p.stdout, "fetch did not say the delivery was short")
    check(sorted(x.name for x in (t.sb / JOBS).iterdir() if not x.name.startswith("."))
          == [JOB_DIR, "index.md"] and (t.sb / JOBS / "index.md").read_bytes() == index,
          "a short delivery was made a job")
    p = t.pe("status")
    check("holds 1 delivery(ies) that never became a job" in p.stdout,
          "./pe status does not mention what is left in jobs/.incoming/")

    paint(left[0] / SECOND / room[2]["rel"], room[2], 2)
    p = t.pe("fetch", str(left[0]), "--name", SECOND, "--expect", "3")
    second = t.sb / JOBS / "Job_0030_WC-00124-Casa-Dois"
    check("DONE fetch Job_0030" in p.stdout and second.is_dir(),
          "the completed delivery did not become Job_0030")
    src = second / S0 / "source" / SECOND
    check(sorted(x.name for x in src.iterdir()) == [f["rel"] for f in room[:3]],
          "Job_0030's source/ is not the completed delivery")
    check(sorted(incoming.iterdir()) == left,
          "the folder it was fetched from is not left as it was in jobs/.incoming/")

    extra = t.scratch / "extra"                  # the photographer re-sends the folder
    paint(extra / SECOND / room[3]["rel"], room[3], 3)
    p = t.pe("fetch", "--job", "30", str(extra), "--expect", "4")
    check("added       1 file(s)" in p.stdout and "DONE fetch Job_0030" in p.stdout,
          "--job did not add the file to Job_0030")
    check(sorted(x.name for x in src.iterdir()) == [f["rel"] for f in room],
          "Job_0030's source/ does not hold the four photos")
    check("\n## Topped up " in (second / "job.md").read_text(encoding="utf-8"),
          "job.md does not record the top-up")
    t.refused("fetch", "--job", N, str(extra), code=2,
              says=f"error: {JOB} is at delivery, not selection;")


def archived(t: Test, p) -> None:
    """What every verified delivery leaves: no job folder, nothing in the trash,
    the archived row, and status naming the restore."""
    check(not t.job.exists(), "the job is still on this disk after a verified upload")
    check(not trash(t), f"jobs/.trash/ holds {trash(t)}")
    check(not list((t.sb / JOBS).glob(".incoming-restore-*")), "a restore folder is left")
    rows = index_rows(t)
    check(len(rows) == 1 and "| archived | 9 | " in rows[0] and rows[0].endswith(f"`{t.copy}` |"),
          f"index.md has {rows}")
    check(next_line(p) == f"./pe restore {N}", f"after the upload, status says {next_line(p)!r}")


def step_upload(t: Test) -> None:
    before = hashes(t.job)
    gone = sorted(k for k in before if regenerated(k))
    check(any(k.startswith(f"{S0}/proxies/") for k in gone) and f"{S0}/review.html" in gone,
          f"the job holds nothing a delivery regenerates: {gone}")
    p = t.pe("upload", N)
    check(f"archived    {JOB} · " in p.stdout and f"DONE upload {JOB}" in p.stdout,
          "upload did not say it archived the job")
    archived(t, p)
    check(by_nfc(hashes(t.copy)) == by_nfc({k: v for k, v in before.items() if k not in gone}),
          "the remote's copy is not the job, byte for byte, minus what is regenerated")
    p = t.pe("status")
    check(f"{JOB} · {SHOOT} · archived\n  9 photos · on the remote: {t.copy}\n"
          f"  next: ./pe restore {N}   HUMAN · " in p.stdout, f"./pe status reads {p.stdout!r}")
    p = t.pe("status", N)
    check(p.stdout.startswith(f"{JOB} · {SHOOT} · archived\n"), f"./pe status {N} reads {p.stdout!r}")
    # Not on this disk any more: a stage verb says where it went, and how back.
    for verb, args in (("mark", (N, "--no-serve")), ("upload", (N,))):
        p = t.pe(verb, *args, code=1)
        check(f"error: {JOB} is archived — on the remote, not on this disk: {t.copy}" in p.stderr
              and f"to work on it again: ./pe restore {N}   (HUMAN ONLY)" in p.stderr,
              f"./pe {verb} on the archived job said {p.stderr.strip()[:200]!r}")
    t.state["copy"] = hashes(t.copy)


def step_restore(t: Test) -> None:
    copy = t.state["copy"]
    card = (t.copy / "job.md").read_text(encoding="utf-8")
    p = t.pe("restore", N)
    check(f"restored    {JOB} · {len(copy)} file(s)" in p.stdout and f"DONE restore {JOB}" in p.stdout,
          "restore did not say it restored the job")
    check(t.stage_folders() == [S0, S1, S2], f"the restored job holds {t.stage_folders()}")
    want = {(f"{S2}/" + k[len(S3) + 1:] if k.startswith(f"{S3}/") else k): v
            for k, v in copy.items() if k != "job.md"}
    marker = f"{S3}/.not_reached"
    check(marker in hashes(t.job), f"the restored job does not show {S3}/ as a stage not reached")
    got = {k: v for k, v in hashes(t.job).items() if k not in ("job.md", marker)}
    check(by_nfc(got) == by_nfc(want), "the restored job is not the remote's copy, finals moved back")
    check({k: hashes(t.wm)[k] for k in t.state["finals"]} == t.state["finals"],
          "2_watermark/ does not hold the approved finals")
    mine = (t.job / "job.md").read_text(encoding="utf-8")
    check(mine.startswith(card) and "\n## Restored " in mine[len(card):]
          and "- 9 final(s) moved back from 3_delivery/ to 2_watermark/" in mine,
          "job.md does not record the restore")
    check(not list((t.sb / JOBS).glob(".incoming-restore-*")), "the restore's folder is left")
    rows = index_rows(t)
    check(len(rows) == 1 and "| watermark | 9 |" in rows[0] and f"]({JOB_DIR}/) |" in rows[0],
          f"index.md has {rows}")
    check(next_line(p) == f"./pe approve {N}", f"after the restore, status says {next_line(p)!r}")
    check(hashes(t.copy) == copy, "the restore changed the remote's copy")
    t.refused("restore", N, code=2, says=f"error: {JOB} is on this disk, at watermark")
    p = t.pe("restore", "77", code=1)
    check(f"error: Job_0077 is not on the remote {t.remote}" in p.stderr
          and "FAILED restore Job_0077 (exit 1)" in p.stdout,
          f"restore of a job the remote does not hold said {p.stderr.strip()[:200]!r}")


def step_reapprove(t: Test) -> None:
    p = t.pe("approve", N)
    check(f"approved    {JOB} · 9 photo(s)" in p.stdout and f"archived    {JOB} · " in p.stdout,
          "the second approval did not archive the job")
    archived(t, p)
    copy = hashes(t.copy)
    check({k[len(S3) + 1:]: v for k, v in copy.items() if k.startswith(f"{S3}/")}
          == t.state["finals"], "the remote's 3_delivery/ does not hold the approved finals")
    card = (t.copy / "job.md").read_text(encoding="utf-8")
    check(card.count("\n## Entered delivery ") == 2 and "\n## Restored " in card,
          "the remote's job.md does not carry the restore and the second approval")
    check("## watermark · round 3 · " in (t.copy / "gate.md").read_text(encoding="utf-8"),
          "the remote's gate.md does not record the second approval")
    t.state["copy"] = copy


def stand_in(t: Test) -> Path:
    """An rclone that refuses every copy and is the real one for the rest."""
    real = shutil.which("rclone") or next(
        (c for c in ("/opt/homebrew/bin/rclone", "/usr/local/bin/rclone")
         if os.access(c, os.X_OK)), None)
    check(real is not None, "rclone is not installed (brew install rclone): the delivery "
                            "steps run it")
    path = t.scratch / "rclone-refuses-copy"
    path.write_text("#!/bin/sh\n"
                    "# The self-test's stand-in: every copy fails; the rest is rclone.\n"
                    'if [ "$1" = copy ]; then\n'
                    '  echo "ERROR : the self-test\'s stand-in refuses every copy" >&2\n'
                    "  exit 1\n"
                    "fi\n"
                    f'exec {shlex.quote(real)} "$@"\n', encoding="utf-8")
    path.chmod(0o755)
    return path


def step_upload_fails(t: Test) -> None:
    t.pe("restore", N)
    p = t.pe("approve", N, env={"PE_RCLONE": str(stand_in(t))})
    check(f"approved    {JOB} · 9 photo(s)" in p.stdout and f"DONE approve {JOB}" in p.stdout,
          "the approval did not stand when the upload failed")
    check(f"!! NOT DELIVERED  {JOB} stays on this disk, approved, at delivery;" in p.stderr
          and "rclone copy exited 1" in p.stderr
          and f"!! When that is fixed: ./pe upload {N}" in p.stderr,
          "the failed upload was not said loudly, with ./pe upload")
    check(t.stage_folders() == [S0, S1, S2, S3], f"the job holds {t.stage_folders()}")
    check(next_line(p) == f"./pe upload {N}", f"after the failed upload, status says {next_line(p)!r}")
    rows = index_rows(t)
    check(len(rows) == 1 and "| delivery | 9 |" in rows[0], f"index.md has {rows}")
    check(hashes(t.copy) == t.state["copy"], "the refused copy changed the remote's copy")
    t.refused("upload", N, code=1, says="is a sandbox (.pe-sandbox), and a sandbox never "
              "reaches a real remote", env={"DRIVE_REMOTE": "pe-drive:"})

    before = hashes(t.job)
    p = t.pe("upload", N)
    check(f"archived    {JOB} · " in p.stdout, "upload did not archive the job")
    archived(t, p)
    check(by_nfc(hashes(t.copy)) == by_nfc(before), "the remote's copy is not the job, byte for byte")


THIRD, FOURTH = "WC-00125 - Casa Tres", "WC-00126 - Casa Quatro"


def step_fetch_numbers(t: Test) -> None:
    """A number never names two deliveries: a folder only the remote holds — a job
    archived from another machine, or an index lost — counts too."""
    room = [f for f in plan() if f["rel"].startswith("3_Cozinha_")]
    there = t.remote / "Job_0040_Arquivado-Noutra-Maquina"
    there.mkdir()
    paint(t.sb / INBOX / THIRD / room[0]["rel"], room[0], 0)
    p = t.pe("fetch", "--name", THIRD)
    check("DONE fetch Job_0041" in p.stdout and (t.sb / JOBS / "Job_0041_WC-00125-Casa-Tres").is_dir(),
          "the new job was not numbered past the remote's Job_0040")
    there.rmdir()
    paint(t.sb / INBOX / FOURTH / room[1]["rel"], room[1], 1)
    p = t.pe("fetch", "--name", FOURTH, env={"DRIVE_REMOTE": str(t.sb / "no such drive")})
    check("warning: the remote's folders could not be read, so the new job is numbered from "
          "this disk alone" in p.stderr and "DONE fetch Job_0042" in p.stdout,
          "a remote that cannot be read was not a warning, or stopped the fetch")


def step_check(t: Test) -> None:
    left = sorted(x for x in (t.sb / JOBS / ".incoming").iterdir() if not x.name.startswith("."))
    p = t.pe("check", code=1)
    check(len(left) == 1 and f"FAIL  {left[0]} — a delivery that never became a job" in p.stdout
          and "FAILED check (exit 1)" in p.stdout,
          "check did not flag the delivery left in jobs/.incoming/")
    shutil.rmtree(left[0])
    p = t.pe("check")
    check("\nall clear\n" in p.stdout and "ok    ENHANCE_PROMPT.md: prompt #" in p.stdout
          and "ok    ROOMS.md: " in p.stdout and "ok    3 job folder(s)" in p.stdout
          and f"ok    the remote {t.remote} lists, 1 job folder(s)" in p.stdout,
          "check did not pass a clean sandbox")
    held = t.sb / JOBS / ".trash" / f"{JOB_DIR}.unconfirmed-0123456789abcdef"
    held.mkdir(parents=True)
    (held / "job.md").write_text("moved, never confirmed\n", encoding="utf-8")
    p = t.pe("check", code=1)
    check(f"FAIL  {held} — moved to the trash and never confirmed against the remote: a "
          "person decides." in p.stdout, "check did not flag the .unconfirmed- trash entry")
    shutil.rmtree(held)
    partial = t.sb / JOBS / "Job_0030_WC-00124-Casa-Dois" / f"{S1}.partial"
    partial.mkdir()
    p = t.pe("check", code=1)
    check("FAIL  Job_0030_WC-00124-Casa-Dois: 1_edit.partial/ — an interrupted develop"
          in p.stdout, "check did not flag the .partial")
    partial.rmdir()
    t.pe("check")


def step_parsers(t: Test) -> None:
    out = t.scratch / "parsers"
    out.mkdir()
    p = t.pe("selftest", "--parsers-in", str(out), code=None)
    fails = [l for l in p.stdout.splitlines() if l.startswith("FAIL")]
    check(p.returncode == 0 and not fails and "DONE selftest" in p.stdout,
          (fails[0][5:] if fails else f"the parser child exited {p.returncode}")
          + (f" (+{len(fails) - 1} more)" if len(fails) > 1 else ""))


STEPS = (
    ("1 fetch: the inbox adopted, the job born as Job_0029_WC-00123-Casa-Teste",
     step_fetch, None),
    ("2 at selection: edit, mark and approve refused, status names select", step_refusals_at_selection, None),
    ("3 select: classified and ranked through the fake vision", step_select, None),
    ("4 select --free: two photos moved into rooms that exist, a second BEDROOM, a new BATHROOM_02, as the sheet writes it",
     step_select_free, None),
    ("5 picks.txt as the sheet writes it, read back over a fresh ranking pass", step_picks, "cull"),
    ("6 develop with an unreadable pick: nothing built, no .partial, still at selection",
     step_develop_fails, None),
    ("7 develop -> 1_edit/; refused at edit; --force rebuilds it byte for byte",
     step_develop, "develop"),
    ("8 develop --then-edit: every photo has _edit.jpg and _log.md", step_edit, "edit"),
    ("9 a missing _edit blocks approve, develop --force refuses over paid edits, a re-run does only it",
     step_missing_edit, None),
    ("10 edit --rework: silent, note-only and old-grammar marks refused, one retouch shelved",
     step_rework, "rework"),
    ("11 approve at edit: refused while marked, then 2_watermark/", step_edit_approve, None),
    ("12 mark: every photo marked, forced ink by --rework, --rebrand", step_mark, None),
    ("13 approve at watermark, no remote: the finals in 3_delivery/, the job waits at delivery",
     step_deliver, "end"),
    ("14 fetch a short delivery: exit 3, left in .incoming; completed it is Job_0030; --job tops up",
     step_fetch_short, None),
    ("15 upload: the job gone, on the remote byte for byte minus the regenerated, archived row",
     step_upload, "archived"),
    ("16 restore: back at watermark, finals in 2_watermark/; refused when here or not there",
     step_restore, "restored"),
    ("17 approve again: delivered anew into its folder on the remote", step_reapprove, None),
    ("18 a copy that fails: approve exits 0, the job waits for ./pe upload, which then archives it",
     step_upload_fails, "delivered"),
    ("19 fetch numbers past a folder only the remote holds; an unreadable remote is a warning",
     step_fetch_numbers, "numbered"),
    ("20 check: clean sandbox all clear; .incoming, .unconfirmed- and .partial flagged",
     step_check, None),
)


# ------------------------------------------------------------------ parsers
#
# The child half of step 21, started by the parent through `./pe selftest
# --parsers-in DIR` in the sandbox's environment. One `FAIL` line per check that
# did not hold.

def parsers(scratch: Path) -> int:
    sys.path.insert(0, str(CODE_ROOT / "pipeline" / "shared"))
    sys.path.insert(0, str(CODE_ROOT / "pipeline" / S0))
    import rooms  # noqa: E402
    import cull  # noqa: E402
    import develop  # noqa: E402
    import gate  # noqa: E402
    import jobs  # noqa: E402
    import paths  # noqa: E402

    NFC = lambda s: unicodedata.normalize("NFC", s)     # noqa: E731
    NFD = lambda s: unicodedata.normalize("NFD", s)     # noqa: E731
    fails, count = [], 0

    def eq(what, got, want):
        nonlocal count
        count += 1
        if got != want:
            fails.append(f"{what}: got {got!r}, want {want!r}")

    # gate.parse — a Windows paste, a note with a `#` in it, a path, a suffix,
    # an indented comment, the word in capitals and spaced with a tab, and the
    # two options a comment can carry.
    p = scratch / "gate.txt"
    p.write_bytes((
        "# gate.txt — Job_0029_WC-00123-Casa-Teste · copied from review.html at 2026-11-29T10:00:00+00:00\r\n"
        "\r\n"
        "redo LIVING_01_0001                # the sofa came out plastic, redo it\r\n"
        "note KITCHEN_01_0001             # the counter got brighter, but it passes\r\n"
        "redo BEDROOM_01_0001_edit.jpg\r\n"
        "REDO\tjobs/Job_0029_X/1_edit/SUITE_01_0001.jpg   # photo #2 came out dark\r\n"
        "   # only a note, no name\r\n"
        "note   BATHROOM_01_0001          # gone, ink=light. redo it\r\n"
        "redo LIVING_01_0002 # glow=on\r\n").encode("utf-8"))
    marks = gate.parse(p)
    eq("gate.parse", [(m.key, m.back, m.comment, m.opts) for m in marks], [
        ("LIVING_01_0001", True, "the sofa came out plastic, redo it", {}),
        ("KITCHEN_01_0001", False, "the counter got brighter, but it passes", {}),
        ("BEDROOM_01_0001_edit.jpg", True, "", {}),
        ("jobs/Job_0029_X/1_edit/SUITE_01_0001.jpg", True, "photo #2 came out dark", {}),
        ("BATHROOM_01_0001", False, "gone, redo it", {"ink": "light"}),
        ("LIVING_01_0002", True, "", {"glow": "on"})])
    eq("gate.parse missing file", gate.parse(scratch / "absent.txt"), [])
    # The grammar before this one — a bare name, a `+` — and a verb with no name:
    # each refused by its line number, with both forms shown. The good line is
    # not named.
    p.write_text("# copied\nLIVING_01_0001   # the old way\n+KITCHEN_01_0001\nredo\n"
                 "note BEDROOM_01_0001\n", encoding="utf-8")
    try:
        gate.parse(p)
        eq("gate.parse old grammar", "accepted", "ValueError")
    except ValueError as e:
        eq("gate.parse names each bad line, and only those",
           [x in str(e) for x in ("line 2: LIVING_01_0001   # the old way",
                                  "line 3: +KITCHEN_01_0001", "line 4: redo", "line 5")],
           [True, True, True, False])
        eq("gate.parse shows both forms",
           ("redo NAME   #" in str(e), "note NAME   #" in str(e)), (True, True))
    p.write_text("{\\rtf1\\ansi\\deff0 LIVING_01_0001}", encoding="utf-8")
    try:
        gate.parse(p)
        eq("gate.parse RTF", "accepted", "ValueError")
    except ValueError as e:
        eq("gate.parse RTF names the trap", "Rich Text" in str(e), True)
    eq("jobs.strip_result", [jobs.strip_result(Path(m.key).stem) for m in marks[2:4]],
       ["BEDROOM_01_0001", "SUITE_01_0001"])

    # gate.picks — a bracket with untidy `+`, a decomposed name kept as written,
    # an empty comment.
    shoot = scratch / "shoot"
    shoot.mkdir()
    (shoot / "picks.txt").write_bytes((
        "# picks.txt — one scene per line, in gallery order.\r\n"
        "2_Sala Cobertura_11.JPG   # window light, the best\r\n"
        "\r\n"
        "DSC_0001.NEF+DSC_0002.NEF + DSC_0003.NEF\r\n"
        f"  {NFD('4_Suíte 1_1.JPG')}  \r\n"
        "IMG_4821.JPG #\r\n").encode("utf-8"))
    scenes, notes = gate.picks(shoot)
    eq("gate.picks scenes", scenes, [["2_Sala Cobertura_11.JPG"],
                                     ["DSC_0001.NEF", "DSC_0002.NEF", "DSC_0003.NEF"],
                                     [NFD("4_Suíte 1_1.JPG")], ["IMG_4821.JPG"]])
    eq("gate.picks notes", notes, {"2_Sala Cobertura_11.JPG": "window light, the best"})
    eq("gate.picks missing file", gate.picks(scratch / "nobody"), ([], {}))

    # rooms.read_catalog — a hand-edited catalogue: an edit, a split, a typo,
    # a decomposed name, a row with no file, a row with a cell too many.
    cat = scratch / "catalog"
    cat.mkdir()
    (cat / "rooms.md").write_text("\n".join([
        "# x — Rooms", "",
        "| Room | Seen | Index | Photographer label | File | Source | Note |",
        "|---|---|---|---|---|---|---|",
        "| LIVING | LIVING | 01 | Sala Cobertura | `2_Sala Cobertura_11.JPG` | filename | — |",
        "| KITCHEN | LIVING | 01 | Sala Cobertura | `2_Sala Cobertura_13.JPG` | manual | — |",
        "| BATHROOM | LIVING | 02 | Sala Cobertura | `2_Sala Cobertura_14.JPG` | vision | — |",
        "| BEDROOM   | BEDROOM | 02 | Quarto | `5_Quarto_4.JPG` | manual | — |",
        "| bedroom | BEDROOM | 01 | Quarto | `5_Quarto_3.JPG` | filename | — |",
        f"| SUITE | — | x1 | {NFD('Suíte 1')} | `{NFD('4_Suíte 1_1.JPG')}` | keyword | check it |",
        "| BATHROOM | BATHROOM | 01 | — | — | filename | — |",
        "| LIVING | LIVING | 01 | a | `b.JPG` | filename | — | one too many |", ""]), encoding="utf-8")
    rows = rooms.read_catalog(cat)
    fold = rooms.fold_name
    eq("read_catalog keys", sorted(rows), sorted(fold(n) for n in (
        "2_Sala Cobertura_11.JPG", "2_Sala Cobertura_13.JPG", "2_Sala Cobertura_14.JPG",
        "5_Quarto_4.JPG", NFC("4_Suíte 1_1.JPG"))))
    r = rows.get(fold("2_Sala Cobertura_13.JPG"))
    eq("read_catalog edit", r and (r.code, r.seen, r.index, r.edited), ("KITCHEN", "LIVING", 1, True))
    # An edit that says `manual` keeps its number, the way the sheet writes a
    # move; one typed over another source leaves its number behind.
    eq("read_catalog manual edit keeps its index", r and r.keeps_index, True)
    r = rows.get(fold("2_Sala Cobertura_14.JPG"))
    eq("read_catalog hand edit drops its index", r and (r.edited, r.keeps_index), (True, False))
    r = rows.get(fold("5_Quarto_4.JPG"))
    eq("read_catalog split", r and (r.code, r.index, r.edited, r.source), ("BEDROOM", 2, False, "manual"))
    r = rows.get(fold(NFC("4_Suíte 1_1.JPG")))
    eq("read_catalog NFD row by NFC key", r and (r.seen, r.index, r.label, r.note, r.filename),
       ("", 1, NFD("Suíte 1"), "check it", NFD("4_Suíte 1_1.JPG")))
    eq("fold_name NFC == NFD", fold(NFD("4_Suíte 1_1.JPG")), fold(NFC("4_Suíte 1_1.JPG")))
    eq("read_catalog no catalogue", rooms.read_catalog(scratch / "nobody"), {})

    # The label-to-room mapping.
    vocab = rooms.load()
    for label, want in (("Sala Cobertura", "LIVING"), ("Lavabo Cobertura", "POWDER_ROOM"),
                        (NFC("Suíte 1"), "SUITE"), (NFD("Suíte 1"), "SUITE"),
                        ("Suite Master", "SUITE"), ("Quarto", "BEDROOM"), ("WC 2", "BATHROOM"),
                        (NFC("Área de Serviço"), "LAUNDRY"),
                        (NFD("Área de Serviço"), "LAUNDRY"),
                        (SHOOT, None), ("WC-00123", None), ("IMG_4821", None)):
        eq(f"slug_for({label!r})", vocab.slug_for(label)[0], want)
    eq("has_code", [vocab.has_code(x) for x in (SHOOT, "wc-660", "WC 2")], [True, True, False])

    src = Path("/delivery/source")
    wrap = src / SHOOT
    for path, want in (
            (wrap / "2_Sala Cobertura_11.JPG", ("Sala Cobertura", 2, "11", None, None)),
            (wrap / "IMG_4821.JPG", (None, None, None, None, None)),
            (wrap / NFD("Área de Serviço") / "DSC_0101.JPG",
             (NFD("Área de Serviço"), None, None, None, None)),
            (wrap / "WC-00123-07.JPG", (None, None, None, None, None)),
            (src / "1_Imóvel" / "3_Cozinha_2.JPG", ("Cozinha", 3, "2", "Imóvel", 1)),
            (src / "1_Imóvel" / "Varanda" / "DSC_0042.JPG", ("Varanda", None, None, "Imóvel", 1)),
            (src / "Cozinha 2.jpg", ("Cozinha", None, "2", None, None)),
            (src / NFD("4_Suíte 1_1.JPG"), (NFD("Suíte 1"), 4, "1", None, None))):
        eq(f"parse_labels({path.relative_to(src)})", cull.parse_labels(path, src, vocab), want)

    # develop's lookup: what came back through a browser finds what macOS stored.
    lib = scratch / "source" / "sub"
    lib.mkdir(parents=True)
    for n in (NFD("4_Suíte 1_1.JPG"), "IMG_4821.JPG"):
        (lib / n).write_bytes(b"")
    index = develop.index_source(scratch / "source")
    eq("develop.resolve NFC -> NFD file", develop.resolve([NFC("4_Suíte 1_1.JPG")], index),
       [lib / NFD("4_Suíte 1_1.JPG")])
    eq("develop.resolve by stem, case, path",
       develop.resolve(["IMG_4821", "img_4821.jpg", "sub/IMG_4821.JPG"], index),
       [lib / "IMG_4821.JPG"] * 3)
    try:
        develop.resolve(["nope.JPG"], index)
        eq("develop.resolve unknown", "found", "DevelopError")
    except develop.DevelopError as e:
        eq("develop.resolve unknown", str(e), "no such file in source/: nope.JPG")

    eq("parse_name", [rooms.parse_name(s) for s in
                      ("BEDROOM_02_0001_edit", "LAUNDRY_01_0003_final", "LIVING_1_0001")],
       [("BEDROOM", 2, 1), ("LAUNDRY", 1, 3), None])
    eq("format_name", rooms.format_name("BEDROOM", 2, 1), "BEDROOM_02_0001")


    # The job's folder, and the command every script prints.
    for name, want in ((SHOOT, "WC-00123-Casa-Teste"),
                       ("WC-00660 - Casa MAD Alter", "WC-00660-Casa-MAD-Alter"),
                       (NFD("Suíte Máster / Área"), "Suite-Master-Area"),
                       ("  --Casa  d'Água--  ", "Casa-d-Agua"), ("???", "job"),
                       ("x" * 70, "x" * 60), ("v1.2 final", "v1.2-final")):
        eq(f"jobs.slug({name!r})", jobs.slug(name), want)
    eq("jobs.JOB_RE", [bool(jobs.JOB_RE.match(n)) for n in
                       (JOB_DIR, "Job_0029", "Job_29_x", "Job_12345_x")], [True, False, False, True])
    eq("paths.cmd", [paths.cmd("edit", 29, "--rework"),
                     paths.cmd("fetch", "--name", SHOOT)],
       ["./pe edit 29 --rework", "./pe fetch --name 'WC-00123 - Casa Teste'"])
    eq("paths.argv", paths.argv("approve", 29)[1:],
       [str(CODE_ROOT / "pipeline" / "shared" / "cli.py"), "approve", "29"])
    eq("paths.stage_dir", paths.stage_dir(Path("/j"), "watermark"), Path("/j/2_watermark"))

    # What the index remembers of a job with no folder here. The flow's remote is
    # a folder, which has no folder id; Drive's link is this form.
    link = "https://drive.google.com/drive/folders/1X2-jGl9W5tzfke68eVIv8imVMxPkQoU6"
    card = scratch / "index" / JOB_DIR
    (card / S1).mkdir(parents=True)
    (card / S1 / "LIVING_01_0001.jpg").write_bytes(b"")
    (card / "job.md").write_text(f"# {JOB} — {SHOOT}\n\n**Delivery:** {SHOOT}\n"
                                 "**Born:** 2026-12-01T10:00:00+00:00\n", encoding="utf-8")
    eq("jobs.archived_row link", jobs.archived_row(card, link),
       f"| {JOB} | {SHOOT} | 2026-12-01T10:00:00+00:00 | archived | 1 | [{JOB_DIR}]({link}) |")
    eq("jobs.archived_row place",
       jobs.archived_row(card, f"pe-drive:{JOB_DIR}").endswith(f"| 1 | `pe-drive:{JOB_DIR}` |"),
       True)
    cells = [JOB, SHOOT, "2026-12-01T10:00:00+00:00", "archived", "9", f"[{JOB_DIR}]({link})"]
    st = jobs.away({"number": 29, "cells": cells, "line": ""})
    eq("jobs.away archived", (st["short"], st["stage"], st["next"], st["tag"], st["counts"]),
       (JOB, "archived", "./pe restore 29", "HUMAN", {"photos": 9, "on the remote": link}))
    st = jobs.away({"number": 29, "cells": cells[:3] + ["edit", "9", "[on disk](x/)"], "line": ""})
    eq("jobs.away gone", (st["next"], "moved or deleted by hand" in st["say"]), ("", True))
    eq("jobs.where", [jobs.where(c) for c in (f"[{JOB_DIR}]({link})", f"`pe-drive:{JOB_DIR}`",
                                              "plain")], [link, f"pe-drive:{JOB_DIR}", "plain"])
    eq("jobs.token_number", [jobs.token_number(x) for x in (
        "29", "0029", JOB, JOB_DIR, f"jobs/{JOB_DIR}", "Casa", "Job_29x")],
       [29, 29, 29, 29, 29, None, None])

    for f in fails:
        print(f"FAIL {f}")
    print(f"{count} parser check(s), {len(fails)} failed")
    return 1 if fails else 0


# ---------------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-v", "--verbose", action="store_true", help="print every child's output")
    ap.add_argument("--keep", metavar="DIR", type=Path,
                    help="build the sandbox in DIR (new or empty) and leave it there")
    ap.add_argument("--snapshot", metavar="FILE", type=Path,
                    help="write a JSON description of the sandbox at each checkpoint")
    ap.add_argument("--golden", metavar="FILE", type=Path,
                    help="compare every photograph with a snapshot of the v1 layout, "
                         "matched by file name")
    ap.add_argument("--parsers-in", metavar="DIR", type=Path, help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.parsers_in:
        return parsers(args.parsers_in)

    golden = None
    if args.golden:
        try:
            golden = json.loads(args.golden.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"error: cannot read the golden snapshot {args.golden}: {e}")
            return 1

    t0 = time.time()
    scratch = Path(tempfile.mkdtemp(prefix="pe-selftest-")).resolve()
    try:
        if args.keep:
            sb = args.keep.expanduser().resolve()
            if sb.exists() and (not sb.is_dir() or any(sb.iterdir())):
                print(f"error: --keep wants a new or empty folder, and {sb} is not one")
                return 1
            sb.mkdir(parents=True, exist_ok=True)
        else:
            sb = scratch / "sandbox"
            sb.mkdir()
        (sb / SENTINEL).write_text("", encoding="utf-8")
        t = Test(sb, scratch, args.verbose, bool(args.snapshot), golden is not None)
        t.state["files"] = delivery(sb / INBOX)

        ok = True
        for title, step, mark in STEPS:
            try:
                step(t)
                if mark:
                    t.checkpoint(mark)
                print(f"ok   {title}", flush=True)
            except Fail as e:
                print(f"FAIL {title}: {e}\n{t.tail()}", flush=True)
                ok = False
                break
        # Independent of the flow, so it runs even after a failure there.
        title = ("21 parsers: gate.parse, gate.picks, read_catalog, labels, "
                 "develop.resolve, slug, cmd, archived rows")
        try:
            step_parsers(t)
            print(f"ok   {title}", flush=True)
        except Fail as e:
            print(f"FAIL {title}: {e}\n{t.tail(40)}", flush=True)
            ok = False

        if golden is not None and ok:
            problems, matched, dropped = against_golden(golden, t.photos)
            title = (f"22 golden: {matched} photograph(s) byte-identical to "
                     f"{args.golden.name}, by name; {dropped} v1 photograph(s) in "
                     "developed/ and originais/, dropped by design")
            if problems:
                print(f"FAIL {title}: {len(problems)} problem(s)", flush=True)
                for line in problems[:40]:
                    print(f"      {line}")
                ok = False
            else:
                print(f"ok   {title}", flush=True)

        if args.snapshot:
            args.snapshot.write_text(json.dumps(
                {"format": "pe-selftest-snapshot/1", "layout": "v2",
                 "checkpoints": t.checkpoints, "texts": t.texts},
                ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"\n{'all green' if ok else 'FAILED'} · {time.time() - t0:.0f}s"
              + (f" · sandbox kept in {sb}" if args.keep else "")
              + (f" · snapshot {args.snapshot}" if args.snapshot else ""))
        return 0 if ok else 1
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
