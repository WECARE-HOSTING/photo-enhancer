#!/usr/bin/env python3
"""The canonical room vocabulary, and the filename built out of it.

    ./_config/.venv/bin/python "pipeline/0_selection/rooms.py"          # show the list
    ./_config/.venv/bin/python "pipeline/0_selection/rooms.py" "Sala Cobertura"

This module owns one thing: **what a photo is called.** The vocabulary lives in
`../pipeline/0_selection/ROOMS.md`, read fresh on every run; this file turns a
photographer's free text into a slug from that list, numbers the rooms, and reads
and writes the per-job catalogue `rooms.md`, in the job's `0_selection/`.

The name it produces travels untouched from here to `3_delivery/`:

    CODE _ NN _ NNNN .jpg               BEDROOM_02_0001.jpg
    CODE _ NN _ NNNN _edit .jpg         BEDROOM_02_0001_edit.jpg

    CODE      a slug from ROOMS.md — uppercase, no digits
    NN        which physical room of that kind, in walkthrough order
    NNNN      the photo within that room, assigned once the picks are known

Nothing downstream renames it. `pipeline/1_edit/enhance.py` only appends `_edit` and
`pipeline/2_watermark/mark.py` only `_final`.
"""

from __future__ import annotations

import hashlib
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "shared"))
import paths  # noqa: E402

VOCAB_PATH = paths.ROOMS_VOCAB

# Three prompts, three questions, three blocks. Each runs from its own marker to
# the next one in this list; the last runs to PROMPT_END.
#
# They were one block until 2026-08-02, and sharing it was a bug with a name: the
# text opens "photographs of ONE room of ONE property" and "agree unless you can
# see that they are wrong", which is right for confirming a label and false when
# there is no label to confirm. The unlabelled path was handed both premises and
# then told, eleven lines later, not to force the photographs to agree. Measured on
# `WC-00284`: four photographs, three of them of a bed, came back `KITCHEN`.
PROMPT_MARKERS = [
    ("confirm", "===== CONFIRM PROMPT"),   # a label exists — is it right?
    ("name", "===== NAME PROMPT"),         # no label — what is this one photograph?
    ("split", "===== SPLIT PROMPT"),       # which of these are the same room?
]
PROMPT_END = "===== END OF ROOMS"

# A slug is uppercase letters and underscores, never a digit — the digits are what
# separate the name from the numbers that follow it. `[A-Z][A-Z_]*` greedily eats
# `POWDER_ROOM` and stops at the first digit group, which is why the two numeric
# fields can be anchored at the end without ambiguity.
SLUG_RE = re.compile(r"^[A-Z][A-Z_]*$")
NAME_RE = re.compile(r"^(?P<code>[A-Z][A-Z_]*)_(?P<index>\d{2})_(?P<n>\d{4})$")

# This is the only NAME_RE in the project. There used to be three — copies in
# `organize.py` and `review.py`, justified by "a sibling folder whose name has
# spaces cannot be imported", which was never true: every stage already inserts
# a path and imports across. Keeping it that way is a one-line grep:
#     grep -rn "NAME_RE" --include=*.py .

UNKNOWN = "UNIDENTIFIED"
CATALOG_NAME = "rooms.md"

# The catalogue's seven columns, in order. Read back **by position**, never by
# the header's words, so these names are for the person reading the file. The
# contact sheet rewrites three of the cells in place — room, index, source — and
# is handed their positions, the column count, `MANUAL` and `ROOM_RE` in its
# payload rather than typing a copy of any of them.
COLUMNS = ("Room", "Seen", "Index", "Photographer label", "File", "Source", "Note")
COL_ROOM, COL_SEEN, COL_INDEX, COL_LABEL, COL_FILE, COL_SOURCE, COL_NOTE = range(7)
MANUAL = "manual"           # the source of a row a person wrote

# A room as the sheet names it: the slug and its two-digit index, `LIVING_01`.
# Spelled so the same pattern runs in Python and in the page's JavaScript.
ROOM_RE = re.compile(r"^([A-Z][A-Z_]*)_(\d{2})$")

# Suffixes a result carries, longest first so `_edit_1` is tried before `_edit`.
# Kept in step with `pipeline/shared/jobs.py`'s RESULT_MARKERS: a stem this fails to
# strip returns None from parse_name, and every such photo collapses into one
# unnamed section on the gate page.
RESULT_SUFFIX_RE = re.compile(r"(_edit|_final|_enhanced)(_\d+)?$")

# A property-code row in ROOMS.md, written the way a person describes the
# format rather than as a regex: `WC-N`, where `N` stands for the digits. Two
# cells, so the vocabulary loop above — which wants three — skips these rows and
# this one skips the vocabulary's.
CODE_ROW_RE = re.compile(r"^`(?P<prefix>[A-Za-z][A-Za-z_]{0,7})(?P<sep>[-_ ]?)N+`$")


class RoomsError(Exception):
    """ROOMS.md is missing or unusable. Fatal — there is no safe default."""


def fold(s: str) -> str:
    """Lowercase and strip accents, so `Terraço` matches the keyword `terraco`.

    For **keywords**, where losing the accent is the point. Also the key used by
    `Rules.category()` in `cull.py`, which imports it from here so there is one copy.
    Never use it on a filename — that is `fold_name`.
    """
    return "".join(c for c in unicodedata.normalize("NFD", s.lower())
                   if unicodedata.category(c) != "Mn")


def fold_name(name: str) -> str:
    """Compare **filenames**: compose the accents, ignore case and stray space.

    A different job from `fold` above and deliberately weaker: it keeps `Suíte`
    distinct from `Suite`, because those could be two real files, and only fixes
    the one difference that is never meaningful — macOS stores `í` decomposed while
    a browser, a clipboard or a person types it composed. Getting this wrong broke
    three separate comparisons, so the project has one answer to it and this is
    it: `vision.py` and `develop.py` fold filenames the same way.
    """
    return unicodedata.normalize("NFC", name).casefold().strip()


def parse_name(stem: str) -> "tuple[str, int, int] | None":
    """`BEDROOM_02_0001` -> `("BEDROOM", 2, 1)`. None when it is not one of ours.

    Tolerates any result suffix, so a caller can ask what room an enhanced or
    watermarked file belongs to without stripping it first. This used to know
    about `_edit` only; a `_final.jpg` returned None and the gate page put every
    photo in one section headed `—`.
    """
    stem = RESULT_SUFFIX_RE.sub("", stem)
    if m := NAME_RE.match(stem):
        return m.group("code"), int(m.group("index")), int(m.group("n"))
    return None


def format_name(code: str, index: int, n: int) -> str:
    """`("BEDROOM", 2, 1)` -> `BEDROOM_02_0001`. No extension."""
    return f"{code}_{index:02d}_{n:04d}"


# ------------------------------------------------------------- the vocabulary

@dataclass
class Vocabulary:
    """ROOMS.md, parsed. `synonyms` is (folded keyword, slug), longest first."""
    order: "list[str]" = field(default_factory=list)
    categories: "dict[str, str]" = field(default_factory=dict)
    synonyms: "list[tuple[str, str]]" = field(default_factory=list)
    codes: "list[re.Pattern]" = field(default_factory=list)
    # One per block in PROMPT_MARKERS: confirm | name | split. Never merged into a
    # single `prompt` again — see the comment on PROMPT_MARKERS for what that cost.
    prompts: "dict[str, str]" = field(default_factory=dict)
    fingerprint: str = ""

    @property
    def confirm_prompt(self) -> str:
        """"Is this the room the photographer's label says?" A whole room at once."""
        return self.prompts["confirm"]

    @property
    def name_prompt(self) -> str:
        """"What room is this?" One photograph, no label, no premise to defend."""
        return self.prompts["name"]

    @property
    def split_prompt(self) -> str:
        """"Which of these bedrooms are the same bedroom?" One room code at a time."""
        return self.prompts["split"]

    def is_valid(self, slug: "str | None") -> bool:
        return bool(slug) and slug in self.categories

    def category(self, slug: "str | None") -> str:
        return self.categories.get(slug or "", "default")

    def strip_codes(self, label: "str | None") -> str:
        """Remove every property reference from a label. Folded, ready to match.

        A property code is not a room, but it can look exactly like one: WeCare
        writes `WC-00660`, and `wc` is a perfectly good synonym of `BATHROOM`. The
        collision is resolved by shape — a room word followed by a hyphen and
        digits is a reference — and it is resolved *here*, once, so that every
        caller that turns a label into a room code is protected rather than only
        the one that was being debugged.
        """
        out = fold(label or "")
        for rx in self.codes:
            out = rx.sub(" ", out)
        return out.strip(" -_")

    def has_code(self, label: "str | None") -> bool:
        """True when a property reference appears anywhere in the label.

        Which makes it the delivery's own wrapper folder — `WC-00660 - Casa MAD
        Alter` — and not a room. The rest of that name is the property's name,
        which is no more a room than the code is. A photographer does not put the
        reference on a bedroom folder; it sits on the one folder wrapping
        everything, which is precisely the one `parse_labels` would otherwise
        mistake for a room when the filenames offer none.
        """
        folded = fold(label or "")
        return any(rx.search(folded) for rx in self.codes)

    def slug_for(self, label: "str | None") -> "tuple[str | None, str | None]":
        """Free text -> (slug, the keyword that matched). (None, None) if nothing.

        Matched by **where** the keyword appears, not by how long it is, and this
        is load-bearing rather than incidental. Room labels put the noun first and
        the qualifier after — `Sala Cobertura` is a living room *in* the penthouse,
        `Lavabo Cobertura` is a cloakroom *in* it — so the keyword nearest the
        start is the one that says what the room actually is. Preferring the
        longest keyword, which is the obvious first instinct, files both of those
        as roof terraces because `cobertura` is longer than `sala` and `lavabo`.

        Ties on position are broken by the longer keyword, which is what lets
        `suíte 1` beat `suíte` and keeps the master suite out of the spare-bedroom
        pile. Same rule, same reasoning, as `Rules.category()` in `cull.py`.

        Property references are removed first — see `strip_codes`. Positions are
        measured on what is left, which is the point: `wc` in `WC-00660` must not
        beat a real room word later in the same label.
        """
        if not label:
            return None, None
        needle = self.strip_codes(label)
        best = None
        for kw, slug in self.synonyms:
            at = needle.find(kw)
            if at < 0:
                continue
            rank = (at, -len(kw))
            if best is None or rank < best[0]:
                best = (rank, slug, kw)
        return (best[1], best[2]) if best else (None, None)

    def list_for_prompt(self) -> str:
        """The valid answers, as the model sees them. Built from the table, never
        written into the prompt by hand, so adding a row is all it takes."""
        return "\n".join(f"- {slug}" for slug in self.order)


def load(path: "Path | None" = None) -> Vocabulary:
    """Parse ROOMS.md. Raises RoomsError with something actionable in it."""
    path = path or VOCAB_PATH
    if not path.exists():
        raise RoomsError(
            f"no vocabulary file at {_rel(path)} — the canonical room names and the "
            "classification prompt both live there")
    raw = path.read_text(encoding="utf-8")

    v = Vocabulary(prompts=_prompts(raw, path),
                   fingerprint=hashlib.sha256(raw.encode()).hexdigest()[:8])

    for cells in _table_rows(raw):
        # `WC-N` -> `wc-\d+`. Written with `N` for the digits because this row is
        # edited by whoever knows the client's reference format, not by whoever
        # knows regex. One or more digits, never a fixed width: a shorter legacy
        # reference slipping past a strict pattern is read as a room, which is the
        # failure the table exists to stop.
        if len(cells) == 2 and (m := CODE_ROW_RE.match(cells[0])):
            v.codes.append(re.compile(
                re.escape(fold(m.group("prefix") + m.group("sep"))) + r"\d+"))
            continue
        if len(cells) != 3:
            continue
        slug, category, synonyms = cells
        # The header row says "Room", which is not all-caps, so the shape of a
        # slug is enough to tell data from decoration.
        if not SLUG_RE.match(slug):
            continue
        if slug in v.categories:
            raise RoomsError(f"{_rel(path)} lists `{slug}` twice — one row per "
                             "room, or its category is ambiguous")
        v.order.append(slug)
        v.categories[slug] = category
        for kw in synonyms.split(","):
            kw = fold(kw.strip().strip("*_()"))
            if kw and "nothing matched" not in kw:
                v.synonyms.append((kw, slug))

    if not v.order:
        raise RoomsError(
            f"{_rel(path)} has no room rows — the vocabulary table needs "
            "`| CODE | category | synonyms |` lines with the code in caps")
    if UNKNOWN not in v.categories:
        raise RoomsError(f"{_rel(path)} has no `{UNKNOWN}` row — it is what an "
                         "unrecognised room falls back to, so it has to exist")
    # Longest first, so a specific keyword is reached before the general one it
    # contains when the positions tie.
    v.synonyms.sort(key=lambda t: -len(t[0]))
    return v


def _prompts(raw: str, path: Path) -> "dict[str, str]":
    """Cut ROOMS.md into its three prompt blocks. Raises on a bad edit.

    Every marker has to be present and they have to appear in the order they are
    declared, because each block is delimited by the *next* one: a `SPLIT` block
    accidentally moved above `NAME` would otherwise be silently swallowed into its
    neighbour and sent to the model as part of the wrong question.

    Refusing to run is the right failure. The alternative — falling back to one
    block, or to an empty prompt — sends either this file's documentation or
    nothing at all to a model whose answer becomes a client's filename.
    """
    def marker_at(marker: str) -> "int | None":
        """Where `marker` begins its own line, or None.

        A plain `raw.index` is wrong here and quietly so: the documentation at the
        foot of this file names every marker in backticks, so a *deleted* marker is
        still "found" — in the prose, below `PROMPT_END` — and the block it opens
        comes back empty instead of the guard firing. Anchoring to the start of a
        line separates the marker from every mention of it.
        """
        at = 0
        for line in raw.splitlines(keepends=True):
            if line.startswith(marker):
                return at
            at += len(line)
        return None

    found = [(key, marker, marker_at(marker)) for key, marker in PROMPT_MARKERS]
    end_at = marker_at(PROMPT_END)
    missing = [m for _, m, at in found if at is None]
    if missing or end_at is None:
        missing += [PROMPT_END] if end_at is None else []
        raise RoomsError(
            f"{_rel(path)} is missing its marker line(s): {', '.join(missing)}. "
            "A marker has to start its own line — naming one in prose is not the "
            "same thing. Without them the documentation around them would be sent "
            "to the model as part of a prompt. Put them back before running.")

    starts = [(key, at) for key, _, at in found]
    if [at for _, at in starts] != sorted(at for _, at in starts) or \
            starts[-1][1] > end_at:
        raise RoomsError(
            f"{_rel(path)} has its prompt blocks out of order. They must appear as "
            + " then ".join(m for _, m in PROMPT_MARKERS)
            + f", then {PROMPT_END}, because each one ends where the next begins.")
    ends = [at for _, at in starts[1:]] + [end_at]

    out: "dict[str, str]" = {}
    for (key, at), end in zip(starts, ends):
        # From the end of the marker's own line, so the marker text itself — which
        # says "everything below IS sent to the model" — is not sent to the model.
        body = raw[raw.index("\n", at) + 1:end].strip()
        if len(body) < 200:
            raise RoomsError(
                f"{_rel(path)} has only {len(body)} characters in its `{key}` prompt "
                "block — that looks like a bad edit, not a prompt")
        out[key] = body
    return out


def _table_rows(raw: str) -> "list[list[str]]":
    """Every markdown table row in the text, as stripped cells. Skips separators."""
    out = []
    for line in raw.splitlines():
        line = line.strip()
        if not line.startswith("|") or not line.endswith("|"):
            continue
        cells = [c.strip() for c in line[1:-1].split("|")]
        if all(set(c) <= set("-: ") for c in cells):
            continue
        out.append(cells)
    return out


# ---------------------------------------------------------------- numbering

def number_rooms(groups: "list") -> None:
    """Set `room_index` on each group: which physical room of its kind this is.

    Groups arrive in walkthrough order — the photographer numbered their files as
    they walked the property, which beats anything inferred — so the first bedroom
    they entered is `BEDROOM_01`. Mutates the groups; returns nothing.
    """
    seen: "dict[str, int]" = {}
    for g in groups:
        slug = g.code or UNKNOWN
        seen[slug] = seen.get(slug, 0) + 1
        g.room_index = seen[slug]


# ------------------------------------------------------------- the catalogue

@dataclass
class Row:
    """One photo in a job's `rooms.md`."""
    code: str           # the answer in force — the `Room` column you edit
    seen: str           # what the last run's check actually saw
    index: int          # which room of that kind — the `Index` column
    label: str          # what the photographer called the room, verbatim
    filename: str       # the source file, as it sits in source/
    source: str         # keyword | filename | vision | manual
    note: str = ""

    @property
    def edited(self) -> bool:
        """True when a person changed `Room` away from what the check saw.

        The two columns exist for exactly this question, and one column cannot
        answer it. A run always writes `Seen` to whatever it just computed, so the
        two agree unless a human pulled them apart — which means a difference is
        proof of an edit, and not, as a single column would suggest, merely proof
        that this run disagreed with the last one. Per-photo classification of an
        unlabelled folder is not deterministic and does disagree with itself
        occasionally; without this, that drift would be recorded as your decision.
        """
        return bool(self.seen) and self.code != self.seen

    @property
    def keeps_index(self) -> bool:
        """True when `Index` is a number to honour, not a leftover.

        A number only means something inside the kind of room it was handed out
        in, so changing `Room` by hand discards it: a photograph moved in this
        file from `BEDROOM_02` to `LIVING` joins `LIVING_01` rather than conjuring
        a `LIVING_02`. A row that also says `manual` is the exception. That is
        what the contact sheet writes when you move a photograph — the room, the
        index and `manual` together — and `+ new BATHROOM` there means
        `BATHROOM_02`. A run that honours an edit writes `manual` back with the
        index it settled on, so the number stays put on the run after.
        """
        return not self.edited or self.source == MANUAL


HEADER = """# {delivery} — Rooms

_Written by `pipeline/0_selection/cull.py` on {stamp}. Vocabulary `ROOMS.md` \
`#{fingerprint}`._

Which room every photograph in this shoot is of, and where that answer came from.
The name each picked photo is delivered under is built from this: `LIVING` + index
`01` becomes `LIVING_01_0001.jpg`.

**`Room` and `Index` are yours to correct.** Edit either, re-cut with
`./pe select <job> --free`, and your value wins. Easier than editing this file by hand: change the room of a
photograph in `review.html` and press **Save rooms** — or, on a page opened from
the disk, **Copy rooms.md** and paste it back over this one. Either way you get
this whole file with the changed cells already rewritten.

- `Room` is *what kind of room* it is. Correcting it turns `Source` to
  `manual`, and that room is then never sent to the model again.
- `Index` is *which room of that kind* — the `02` in `BEDROOM_02_0001.jpg`. Change
  it to split one room into two, which is the only way to say that two bedrooms
  photographing alike are different bedrooms. Each half then gets its own quota.
  A number you do not touch is recomputed from the grouping, and numbering stays
  dense: write `05` into a shoot with two bedrooms and you get `BEDROOM_02`.

  Changing `Room` discards that row's `Index`, because an index only means
  something inside the kind of room it was handed out in — a photograph moved from
  `BEDROOM_02` to `LIVING` joins `LIVING_01`, rather than inventing a `LIVING_02`.
  Unless the row also says `manual`: that is how the page writes a move — room,
  index and `manual` together — and then the number is yours too, so `+ new
  LIVING` on the page becomes `LIVING_02`. Write `manual` with both cells to mean
  the same here.

`Seen` is output, not input, and editing it does nothing useful. It is what the
last run's check actually saw, and it is how your `Room` edit is recognised: a
run always writes `Seen` to whatever it just computed, so the two columns agree
unless *you* pulled them apart. Leave it alone and the difference keeps your
correction alive; overwrite it to match `Room` and the next run will treat the
room as unsettled again, which is how you undo a correction.

The photo number is deliberately not here. The room and its index are facts
about the photograph and are settled now; the number can only be handed out once
the picks are known, or it would arrive full of gaps where the unpicked photos
were. `develop.py` assigns it.

| Source | Meaning |
|---|---|
| `filename` | The photographer's own label, mapped to the vocabulary and confirmed |
| `vision` | The model disagreed with the label, or there was no label to read |
| `manual` | You wrote it in this file |
| `keyword` | Mapped from the label, **not** confirmed — the vision pass did not run |

{summary}
"""


def write_catalog(shoot: Path, rows: "list[Row]", fingerprint: str,
                  verified: bool, stamp: str, delivery: str) -> Path:
    """Write `rooms.md` into the selection folder `shoot`, titled with the
    delivery's name. Returns the path."""
    counts: "dict[str, int]" = {}
    for r in rows:
        counts[r.source] = counts.get(r.source, 0) + 1
    parts = [f"{n} `{src}`" for src, n in sorted(counts.items(), key=lambda kv: -kv[1])]
    summary = f"{len(rows)} photo(s) — " + " · ".join(parts)
    if not verified:
        summary += ("\n\n> **Not verified.** The vision pass did not run, so every "
                    "room below is a keyword guess from the filename. Re-run "
                    "`cull.py` with a `FAL_KEY` in `_config/.env` to have them "
                    "checked against the pictures.")

    head = list(COLUMNS)
    body = [[r.code, r.seen or "—", f"{r.index:02d}", r.label or "—",
             f"`{r.filename}`", r.source, r.note or "—"] for r in rows]
    width = [max(len(c) for c in (h, *(b[i] for b in body)))
             for i, h in enumerate(head)] if body else [len(h) for h in head]

    def line(cells: "list[str]") -> str:
        return "| " + " | ".join(c.ljust(w) for c, w in zip(cells, width)) + " |"

    lines = [HEADER.format(delivery=delivery, stamp=stamp,
                           fingerprint=fingerprint, summary=summary), "",
             line(head), "|" + "|".join("-" * (w + 2) for w in width) + "|"]
    lines += [line(b) for b in body]
    lines.append("")

    dest = shoot / CATALOG_NAME
    dest.write_text("\n".join(lines), encoding="utf-8")
    return dest


def read_catalog(shoot: Path) -> "dict[str, Row]":
    """Read the selection folder's `rooms.md` back, keyed by `fold_name` of the
    filename.

    Returns `{}` when there is no catalogue yet — the first run has nothing to
    honour. Rows whose `Room` cannot be a slug are dropped with the rest of
    the file's prose rather than failing the run: this file is edited by hand, and
    a typo in it should cost one photo's override, not the whole shoot.
    """
    path = shoot / CATALOG_NAME
    if not path.exists():
        return {}
    out: "dict[str, Row]" = {}
    for cells in _table_rows(path.read_text(encoding="utf-8")):
        if len(cells) != len(COLUMNS):
            continue
        code, seen, index, label, filename, source, note = cells
        if not SLUG_RE.match(code):
            continue
        filename = filename.strip("`")
        if not filename or filename == "—":
            continue
        out[fold_name(filename)] = Row(
            code=code, seen="" if seen == "—" else seen,
            index=int(index) if index.isdigit() else 1,
            label="" if label == "—" else label, filename=filename,
            source=source, note="" if note == "—" else note)
    return out


def _rel(p: Path) -> str:
    try:
        return str(p.relative_to(paths.CODE_ROOT))
    except ValueError:
        return str(p)


# ----------------------------------------------------------------------- main

def main() -> None:
    """Show the vocabulary, or test what a label maps to."""
    try:
        v = load()
    except RoomsError as e:
        sys.exit(f"error: {e}")

    labels = sys.argv[1:]
    if not labels:
        print(f"{len(v.order)} room code(s) · ROOMS.md #{v.fingerprint}\n")
        by_cat: "dict[str, list[str]]" = {}
        for slug in v.order:
            by_cat.setdefault(v.category(slug), []).append(slug)
        for cat, slugs in by_cat.items():
            print(f"  {cat:<14} {', '.join(slugs)}")
        print(f"\n{len(v.synonyms)} synonym(s). Try a label:\n"
              '  ./_config/.venv/bin/python "pipeline/0_selection/rooms.py" '
              '"Sala Cobertura" "Lavabo" "IMG_5501"')
        return

    for label in labels:
        slug, kw = v.slug_for(label)
        if slug:
            print(f"  {label:<28} -> {slug:<18} {v.category(slug):<14} "
                  f'(matched "{kw}")')
        else:
            print(f"  {label:<28} -> {UNKNOWN:<18} default        "
                  "(no keyword matched — the vision pass would decide)")


if __name__ == "__main__":
    main()
