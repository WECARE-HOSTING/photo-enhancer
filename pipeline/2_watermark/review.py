#!/usr/bin/env python3
"""The watermark stage's `review.html` — the gate before `3_delivery/`.

Written by `batch.py`. This is the last look before a photograph reaches a
client, and it asks one question the other two pages cannot: **is the mark
legible where it landed?**

That question does not survive a thumbnail. The mark is 166×205 px on a 2048 px
photo — under 1% of the frame — so the primary view here is the **top-left corner
at true pixels**: one image pixel is one screen pixel, the whole photograph beside
it for context.

The corner is a window, not a file: the photograph itself, unscaled, inside a box
the size of the mark plus a margin's worth of wall on each side (`CROP_PAD`), so
nothing is resampled at any point. Writing 60 crop files per job would have cost
3.6 MB in every archive forever — and, worse, a `<stem>_crop.jpg` carries no
result marker, so `photos_in()` would have read each one as a source photograph
and sent it to the paid API.

Each photo also carries the measurement that produced its ink — background
luminance, contrast against each colourway, whether the glow fired and why — so
an override is an informed decision rather than a guess. Those numbers are
measured fresh, not read out of `watermark.md`: no script in this project reads a log
to decide anything.

    tick a photo             ->  it is marked again (free, no API)
    auto / dark / light      ->  forces the ink on that photo
    the copy button          ->  paste into gate.txt, then ./pe mark <job> --rework

The page is drawn by the shared `ui.js` from the payload built here; see
`gate.frame()`.
"""

from __future__ import annotations

import sys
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mark  # noqa: E402  — the owner of the ink names the ink buttons write

NAME = gate.PAGE
STAGE = "watermark"

# How much of the photo around the mark the 1:1 crop shows, as a multiple of the
# margin. 2 gives roughly a mark's-worth of wall on each side — enough to judge
# it against its background without scrolling a 2048px image.
CROP_PAD = 2


def parts(stem: str) -> "tuple[str, str]":
    got = rooms.parse_name(stem)
    if not got:
        return "NO_ROOM", "—"
    code, index, _ = got
    return code, f"{code}_{index:02d}"


def sort_key(stem: str) -> tuple:
    got = rooms.parse_name(stem)
    return (0, *got) if got else (1, stem, 0, 0)


# How the page names each server action, and the part each plays on it.
PAGE_ACTIONS = {
    "save_gate": {"role": "save", "doing": "Saving marks", "done": "Marks saved"},
    "rework": {"role": "rework", "label": "Re-mark {n} {photo|photos}",
               "idle": "Re-mark marked photos",
               "doing": "Re-marking {n} {photo|photos}", "done": "Re-marked",
               "count": True},
    "rebrand": {"role": "rebrand", "doing": "Re-marking all", "done": "All re-marked"},
    "approve": {"role": "forward", "doing": "Approving and archiving",
                "done": "Approved and archived"},
}


def write(job: Path, folder: Path, trios: "list[tuple[Path, Path, dict]]",
          wall: str, missing: "list[str]", marks: "list | None" = None,
          actions: "dict | None" = None) -> Path:
    """`trios` is (edit, final, facts) for every photo that has a mark. The page
    goes into the watermark folder, beside the finals it shows. `missing` are the
    stems with no mark yet, named in a warning; `marks` pre-fill the page from
    `gate.txt`; `actions` are the server's buttons (`batch.gate_actions`)."""
    items, rooms_seen = [], {}
    for edit, final, f in sorted(trios, key=lambda t: sort_key(t[0].stem)):
        stem = f["stem"]
        code, room = parts(stem)
        if room not in rooms_seen:
            rooms_seen[room] = {"id": room, "kind": code, "photos": 0}
        rooms_seen[room]["photos"] += 1
        mx, my, lw, lh = f["box"]
        w, h = f["size"]
        items.append({
            "name": stem, "room": room, "file": final.name, "src": final.name,
            "w": w, "h": h,
            "ink": f["ink"], "inkWhy": f["why"], "contrast": round(f["contrast"], 2),
            "glow": bool(f["glow"]), "glowWhy": f["reason"],
            "lum": round(f["L"], 3), "spread": round(f["std"], 3),
            "cDark": round(f["c_dark"], 2), "cLight": round(f["c_light"], 2),
            "box": [mx, my, lw, lh],
            # The window onto the corner: the mark plus `CROP_PAD` margins of
            # wall around it, at true pixels.
            "crop": [lw + mx * CROP_PAD, lh + my * CROP_PAD],
        })

    n = jobs.number(job)
    ink, glow = gate.OPTIONS
    payload = gate.frame(
        STAGE, folder, short=jobs.short(job), number=n,
        delivery=jobs.delivery_name(job), job_folder=job.name,
        files={"gate": gate.NAME},
        commands={"open": paths.cmd("open", n), "approve": paths.cmd("approve", n),
                  "retry": paths.cmd("mark", n), "rework": paths.cmd("mark", n, "--rework")},
        # The tokens the ink buttons write, in the stage's own words: the inks are
        # `mark.py`'s, the option names `gate.parse`'s.
        tokens={"inkDark": f"{ink}={mark.DARK}", "inkLight": f"{ink}={mark.LIGHT}",
                "glowOn": f"{glow}=on"},
        actions=gate.buttons(actions or {}, PAGE_ACTIONS))
    payload.update({
        "run": {"wall": wall},
        "inks": {"dark": mark.DARK, "light": mark.LIGHT},
        "gateHeader": gate.header_line(NAME, job.name),
        "rooms": list(rooms_seen.values()),
        "items": items,
        "missing": list(missing),
        "prefill": prefill(marks),
    })
    return gate.write_page(folder, payload)


def prefill(marks: "list | None") -> "list[dict]":
    """`gate.txt`'s marks as the page restores them, the forced ink as the whole
    token the page writes back (`ink=light`, not `light`) — restored from the bare
    value it matched nothing, and a forced ink silently reverted to auto on the
    next copy."""
    out = []
    for m in marks or []:
        key = next((o for o in gate.OPTIONS if m.opts.get(o)), None)
        out.append({"name": m.key, "redo": m.back, "text": m.comment,
                    "opt": f"{key}={m.opts[key]}" if key else ""})
    return out
