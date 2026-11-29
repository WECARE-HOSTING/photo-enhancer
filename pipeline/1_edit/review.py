#!/usr/bin/env python3
"""The edit stage's `review.html` — the gate between the edit and the watermark.

Written by `batch.py` at the end of every run. Nothing runs this directly.

A finished run used to archive itself the moment no photo had failed, which
confused two different questions: "did the API answer?" and "is this good enough
to send a client?". Only the first one a script can answer. So a job stops here
and waits, and this page is where the second question gets asked.

Source and result side by side, grouped by room, with a box under each for what
to change. The contact sheet's thumbnails are right there and wrong here: that
page compares fifty photographs to each other, this one compares exactly two, and
a subtly wrong edit does not survive a thumbnail. A photograph with no result yet
is on the page too, with an empty pane: it cannot be sent back, and it keeps
Approve off until a re-run gives it one.

**The A/B flip is the point of this page.** Side by side answers "did it change";
it does not answer "did it change *correctly*", because the eye cannot carry a 3°
wall lean or an invented chair across a gap. The review mode fills the window with
one photograph and flips it in place with `a` / `b`, at identical scale and
position, or wipes one over the other. A wrong edit that survives a side-by-side
does not survive a flip.

**A photograph that has been retouched shows three panes and asks a second
question.** The original, the edit a retouch replaced and the retouch, flipped
with `a` / `c` / `b`, and beside them the sentences you wrote, newest in the open
and older ones folded.
The question stops being "is this good" and becomes "is this what I asked for" —
which nobody can answer from memory after eight requests in one round. The
sentences come from each photograph's `<stem>_log.md` and from `gate.md`, through
`retouch.history()` and `gate.passes()`; a request whose retouch failed has a row
in the second and no block in the first, and says so on the page.

    tick a photo           ->  it goes back in the queue
    write what to change   ->  a note in gate.md AND the whole prompt of the retouch
    Redo marked photos     ->  writes gate.txt and runs --rework, right on the page
    the copy button        ->  the same text, for you to paste and run by hand
    Approve edits          ->  the job goes on to the watermark

**The box is not a note, it is the prompt.** Phase 3 sends what is written there
and nothing else — `ENHANCE_PROMPT.md` is not read — against the edit as it is
now, with the original alongside it for reference. So it may ask for what phase 1
forbids: put the person back, shift the angle. A photo ticked with an empty box
has nothing to send, and `--rework` refuses rather than guessing.

**This page composes the text and decides nothing.** It is drawn by the shared
`ui.js` from a payload built here (`gate.frame()` and the fields below), and where
its text goes has two routes and one producer: your clipboard, or
`pipeline/shared/serve.py` when a server is behind it, which writes the same bytes
into the same file — the served button calls the very function the copy button
calls, so the two cannot drift. The one-click buttons are the served route and
appear only there; opened from the disk the page says so in a band at the top and
falls back to copy-and-paste.

What this module *does* write beside the page are the two files that exist only in
order to act on it: `gate.txt`, the paste target, and `Open.command`, which
reopens the page served. Both are rewritten from scratch on every run, so neither
can become a second source of truth able to disagree with the photographs.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "shared"))
import gate  # noqa: E402
import jobs  # noqa: E402
import paths  # noqa: E402

# The one stage that imports across a sibling folder, and it goes through
# paths.py like everything else — a folder literal here would be the sixth
# hardcoded stage path, in the file least likely to be grepped.
sys.path.insert(0, str(paths.SELECTION_CODE_DIR))
import rooms  # noqa: E402  — the single owner of NAME_RE

sys.path.insert(0, str(paths.EDIT_CODE_DIR))
import retouch  # noqa: E402  — history(): what was asked of each photograph

NAME = gate.PAGE
STAGE = "edit"          # its label in gate.md — never a folder name


def parts(stem: str) -> "tuple[str, str]":
    """(room code, room) for grouping. Unparseable names get their own heading
    rather than being hidden — they still have to be reviewable."""
    got = rooms.parse_name(stem)
    if not got:
        return "NO_ROOM", "—"
    code, index, _ = got
    return code, f"{code}_{index:02d}"


def sort_key(stem: str) -> tuple:
    got = rooms.parse_name(stem)
    return (0, *got) if got else (1, stem, 0, 0)


# --------------------------------------------------------- what you asked for

@dataclass
class Ask:
    """One thing a human asked of one photograph, and what came of it."""
    label: str          # "retouch 1" · "round 2" — what to call it on the page
    text: str           # the sentence, verbatim
    when: str = ""
    previous: str = ""  # the edit that request replaced, if it produced one
    kind: str = "done"  # "done" | "failed" | "kept"


def merge(job: Path, logs: "dict[str, list]", rounds: "list") -> "dict[str, list[Ask]]":
    """Per photograph, everything that has been asked of it, oldest first.

    Two sources, because neither answers alone. `<stem>_log.md` (`logs`) knows
    what was actually sent and which `_edit_rN.jpg` it displaced — but a
    photograph whose retouch *failed*, or one kept with a note, has no block
    there at all. `gate.md` (`rounds`) has a row for both. Pairing them by the
    sentence is exact: the same string is written to both files, through
    `gate.cell()` on each side.
    """
    out: "dict[str, list[Ask]]" = {}

    for stem, history in logs.items():
        out[stem] = [Ask(label=f"retouch {r.n}", text=r.instruction, when=r.when,
                         previous=r.previous)
                     for r in history if r.instruction]

    for a_pass in rounds:
        for key, (back, note) in a_pass.rows.items():
            if not note:
                continue
            asks = out.setdefault(key, [])
            if any(a.text == note for a in asks):
                continue            # the retouch it produced is already listed
            asks.append(Ask(label=f"round {a_pass.round_n}", text=note,
                            when=a_pass.when,
                            kind="failed" if back else "kept"))
    return out


def gather(job: Path, folder: Path,
           pairs: "list[tuple[Path, Path]]") -> "dict[str, list[Ask]]":
    """`merge()` over a whole job: the logs in its edit folder, the rounds in its
    `gate.md`. Kept here so `batch.py` stays one line."""
    logs = {src.stem: retouch.history(folder / f"{src.stem}_log.md")
            for src, _ in pairs}
    return merge(job, logs, gate.passes(job, STAGE))


def shelved_edit(job: Path, stem: str, asks: "list[Ask]") -> str:
    """The newest `_edit_rN.jpg` for this photograph in the edit folder `job` —
    the third pane.

    The log names it, but the disk is what can actually be displayed, so the
    disk wins: the approval deletes these, and a log outlives the file it names.
    """
    def number(p: Path) -> int:
        tail = p.stem.rsplit("_r", 1)[-1]
        return int(tail) if tail.isdigit() else 0

    found = sorted(job.glob(f"{stem}_edit_r*.jpg"), key=number)
    if found:
        return found[-1].name
    named = [a.previous for a in asks if a.previous]
    return named[-1] if named and (job / named[-1]).exists() else ""


def picture(path: "Path | None") -> "dict | None":
    """An image beside the page, as the page lays it out: its name and size."""
    if not path:
        return None
    w, h = gate.image_size(path) or (3, 2)
    return {"src": path.name, "w": w, "h": h}


def request(folder: Path, a: Ask) -> dict:
    """One thing asked of a photograph, as the page lists it. The edit it replaced
    is offered only while its file is still on disk to be shown."""
    shelved = folder / a.previous if a.previous else None
    return {"label": a.label, "text": a.text, "at": a.when,
            "status": "note" if a.kind == "kept" else a.kind,
            "shelved": picture(shelved) if shelved and shelved.exists() else None}


# How the page names each server action, and the part each plays on it. A count
# in a label is filled in by the page: "Redo 3 photos".
PAGE_ACTIONS = {
    "save_gate": {"role": "save", "doing": "Saving marks", "done": "Marks saved"},
    "rework": {"role": "rework", "label": "Redo {n} {photo|photos}",
               "idle": "Redo marked photos", "doing": "Redoing {n} {photo|photos}",
               "done": "Redone", "count": True, "paid": True},
    "approve": {"role": "forward", "doing": "Approving edits", "done": "Edits approved"},
}


def write(job: Path, folder: Path, pairs: "list[tuple[Path, Path]]", model: str,
          wall: str, missing: "list[str]", marks: "list | None" = None,
          history: "dict[str, list[Ask]] | None" = None,
          actions: "dict | None" = None) -> Path:
    """One page for the whole job, into its edit folder. `pairs` is (source,
    edit), already on disk there; `missing` the stems with no edit yet, shown with
    an empty pane. `marks` pre-fill the page from `gate.txt`, `actions` are the
    server's buttons (`batch.gate_actions`)."""
    history = history or {}
    edits = {src.stem: edit for src, edit in pairs}
    sources = {src.stem: src for src, _ in pairs}
    sources.update({p.stem: p for p in jobs.photos_in(folder)
                    if p.stem in set(missing)})

    items, rooms_seen = [], {}
    for stem in sorted(sources, key=sort_key):
        src = sources[stem]
        code, room = parts(stem)
        if room not in rooms_seen:
            rooms_seen[room] = {"id": room, "kind": code, "photos": 0}
        rooms_seen[room]["photos"] += 1
        asks = history.get(stem, [])
        # The pane between them only exists once a retouch has replaced an edit.
        # With it, "before / after" is the wrong pair of words — all three are a
        # before and an after of something.
        c = shelved_edit(folder, stem, asks)
        last = next((x for x in reversed(asks) if x.previous), None)
        items.append({
            "name": stem, "room": room, "file": src.name,
            "a": picture(src), "b": picture(edits.get(stem)),
            "c": picture(folder / c) if c else None,
            "cAsk": last.text if last and c else "",
            "requests": [request(folder, a) for a in asks],
        })

    n = jobs.number(job)
    payload = gate.frame(
        STAGE, folder, short=jobs.short(job), number=n,
        delivery=jobs.delivery_name(job), job_folder=job.name,
        files={"gate": gate.NAME},
        commands={"open": paths.cmd("open", n), "approve": paths.cmd("approve", n),
                  "retry": paths.cmd("edit", n), "rework": paths.cmd("edit", n, "--rework")},
        tokens={}, actions=gate.buttons(actions or {}, PAGE_ACTIONS))
    payload.update({
        "run": {"model": model, "wall": wall},
        "gateHeader": gate.header_line(NAME, job.name),
        "rooms": list(rooms_seen.values()),
        "items": items,
        "prefill": prefill(marks),
    })
    return gate.write_page(folder, payload)


def prefill(marks: "list | None") -> "list[dict]":
    """`gate.txt`'s marks as the page restores them: ticked or not, the sentence,
    and the one option a photo can carry, as the whole token the page writes back
    (`ink=light`, not `light`)."""
    out = []
    for m in marks or []:
        key = next((o for o in gate.OPTIONS if m.opts.get(o)), None)
        out.append({"name": m.key, "redo": m.back, "text": m.comment,
                    "opt": f"{key}={m.opts[key]}" if key else ""})
    return out
