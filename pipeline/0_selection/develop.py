#!/usr/bin/env python3
"""Turn `picks.txt` into the job's edit stage.

    ./pe develop 29
    ./pe develop 29 --force      # build 1_edit/ again, while it holds no paid edit

**Your picks are final here.** This script does not re-apply the quota, drop a
flagged frame, or reconsider anything — `cull.py` had its say on the contact
sheet and lost the argument the moment you edited the list. All that happens now
is mechanical: raw files get developed, brackets get merged, and everything gets
numbered in the order you listed it.

Three shapes come in and one goes out:

- **JPEG** → resized, nothing else touched.
- **RAW** → developed through libraw at the camera's own white balance.
- **A bracket** (`a.NEF+b.NEF+c.NEF` on one line) → aligned and fused into a
  single frame with real detail in the windows.

That last one is fidelity, not polish. The project's one rule is *enhance the
real photo, never recreate it*. Send `gpt-image-2` the middle frame of a bracket
and the window is a white rectangle, so the model **invents** the view — a
different building, a different sky. Fuse the bracket first and it is given the
view that was actually there.

The picks land in the job's `1_edit/` under the name they keep for the rest of
their lives — `LIVING_01_0002.jpg`. The room and its index were settled by
`cull.py` and are read from `rooms.md`; the only thing decided here is the
number, because only here is it known which photographs were actually picked.
Numbering earlier would leave gaps where the unpicked ones were.

    rooms.md          LIVING / room 01   <- cull.py decided this
    picks.txt         2_Sala Cobertura_11.JPG, 2_Sala Cobertura_23.JPG
    ->                LIVING_01_0001.jpg, LIVING_01_0002.jpg

**The stage appears whole or not at all.** Everything is built in
`1_edit.partial/` and renamed to `1_edit/` only when every pick worked — the
rename is what moves the job to its next stage, and a half-built stage can never
look like one. On any failure only that folder is removed. Nothing here ever
deletes the job folder: it holds the camera originals, in `0_selection/source/`,
and they travel with the job to the end.

Nothing downstream renames anything: `enhance.py` only appends `_edit` and
`mark.py` only `_final`.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

# Same reason as ingest.py: Pillow cannot open a phone's .heic without this,
# and it must be registered before the first Image.open().
register_heif_opener()

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "shared"))
import rooms  # noqa: E402
import gate  # noqa: E402
import paths  # noqa: E402
import jobs  # noqa: E402

STAGE = "selection"     # the gate this closes: its label in gate.md, never a folder

RAW_EXTS = {
    ".nef", ".nrw", ".cr2", ".cr3", ".crw", ".arw", ".srf", ".sr2", ".raf",
    ".orf", ".rw2", ".pef", ".dng", ".srw", ".3fr", ".fff", ".iiq", ".erf",
    ".mos", ".mrw", ".x3f",
}
PHOTO_EXTS = RAW_EXTS | {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff",
                         ".heic", ".heif"}

# The whole pipeline tops out at 2048px: `enhance.py` downscales its upload to
# that and the model renders there too. A little headroom above it costs nothing
# and leaves room for a crop, but there is no point carrying a 6000px file
# through a stage that will throw the pixels away.
DEVELOP_LONG_EDGE = 2400
DEVELOP_JPEG_QUALITY = 94

WORKERS = 4


class DevelopError(Exception):
    """One pick failed. Raised so the rest of the list still gets done."""


def rel(p: Path) -> str:
    if paths.is_data(p):                # never shortened — see `paths.is_data`
        return str(p)
    try:
        return str(p.relative_to(paths.CODE_ROOT))
    except ValueError:
        return str(p)


# Third place in this project where matching a filename matters, and the reason it
# does here: `picks.txt` came back through a browser and a clipboard, either of
# which may have composed the accents that macOS stores decomposed, so `Suíte`
# typed by a person and `Suíte` on disk are different strings for the same file.
# One owner for the answer — see `rooms.fold_name`.
fold = rooms.fold_name


# ------------------------------------------------------------------- the picks

def read_picks(shoot: Path) -> "tuple[list[list[str]], dict[str, str]]":
    """Parse `picks.txt` into scenes, plus whatever you wrote about each.

    Returns (scenes, comments-by-first-frame).

    The grammar itself lives in `gate.picks()`, which `cull.py` also calls to
    pre-tick the sheet from the same file — one parser, so a sheet cannot read the
    picks differently from the hand-off that acts on them. What belongs *here* is
    the pair of exits: a hand-off with no picks has nothing to do, while a shoot
    nobody has ticked yet is the contact sheet's normal case.
    """
    path = shoot / gate.PICKS
    if not path.exists():
        sys.exit(f"error: no {rel(path)}.\n"
                 f"       Open {gate.PAGE}, tick your choices, "
                 "press 'Save picks' —\n"
                 f"       or copy the picks and paste them into {rel(path)}.")
    scenes, notes = gate.picks(shoot)
    if not scenes:
        sys.exit(f"error: {rel(path)} lists no photos")
    return scenes, notes


def index_source(source: Path) -> "dict[str, Path]":
    by_name: "dict[str, Path]" = {}
    for p in source.rglob("*"):
        if p.is_file() and p.suffix.lower() in PHOTO_EXTS:
            by_name.setdefault(fold(p.name), p)
            by_name.setdefault(fold(p.stem), p)
    return by_name


def resolve(frames: "list[str]", index: "dict[str, Path]") -> "list[Path]":
    out = []
    for name in frames:
        hit = index.get(fold(name)) or index.get(fold(Path(name).name)) \
            or index.get(fold(Path(name).stem))
        if hit is None:
            raise DevelopError(f"no such file in source/: {name}")
        out.append(hit)
    return out


# ------------------------------------------------------------------ developing

def load_raw(path: Path) -> np.ndarray:
    """Develop one raw file to RGB, camera white balance, no auto-brightening.

    `half_size` halves each dimension, which on a 24MP body still lands near
    3000px — above the pipeline's ceiling — and is roughly four times faster than
    a full demosaic. Auto-brightness stays off because `ENHANCE_PROMPT.md` is what decides
    how the photograph is lit, and a libraw guess here would fight it.
    """
    import rawpy
    try:
        with rawpy.imread(str(path)) as raw:
            return raw.postprocess(half_size=True, use_camera_wb=True,
                                   no_auto_bright=True, output_bps=8)
    except Exception as e:                       # noqa: BLE001
        raise DevelopError(f"libraw could not develop it: {type(e).__name__}: {e}")


def load_frame(path: Path) -> np.ndarray:
    """One frame as an RGB array, honouring EXIF orientation."""
    if path.suffix.lower() in RAW_EXTS:
        return load_raw(path)
    try:
        with Image.open(path) as im:
            return np.asarray(ImageOps.exif_transpose(im).convert("RGB"))
    except Exception as e:                       # noqa: BLE001
        raise DevelopError(f"could not read it: {type(e).__name__}: {e}")


def fuse_bracket(paths: "list[Path]") -> np.ndarray:
    """Align and fuse an exposure bracket into one frame.

    Mertens exposure fusion rather than an HDR tone-map: it picks the
    best-exposed, best-contrasted, most-saturated pixels from across the stack
    and blends them, which yields a normal-looking photograph instead of the
    flat, grey, obviously-processed HDR look. Nothing to tone-map afterwards, and
    nothing that reads as "an HDR".

    Alignment runs first because even a tripod drifts between frames, and a
    misaligned fusion ghosts along every edge. On a truly static stack it is a
    no-op that costs a second.
    """
    import cv2

    frames = [load_frame(p) for p in paths]
    shapes = {f.shape for f in frames}
    if len(shapes) != 1:
        # A stack whose frames disagree on size is not a bracket — most likely
        # `picks.txt` joined two unrelated photographs with a `+`.
        raise DevelopError(
            "these frames are different sizes, so they are not one bracket: "
            + ", ".join(f"{p.name} {f.shape[1]}x{f.shape[0]}"
                        for p, f in zip(paths, frames)))

    bgr = [f[:, :, ::-1].copy() for f in frames]
    try:
        cv2.createAlignMTB().process(bgr, bgr)
    except Exception:                            # noqa: BLE001 — alignment is optional
        pass
    fused = cv2.createMergeMertens().process(bgr)
    out = np.clip(fused * 255.0, 0, 255).astype(np.uint8)
    return out[:, :, ::-1]                       # back to RGB


def write_output(rgb: np.ndarray, dest: Path) -> "tuple[int, int]":
    im = Image.fromarray(rgb)
    im.thumbnail((DEVELOP_LONG_EDGE, DEVELOP_LONG_EDGE), Image.LANCZOS)
    im.save(dest, "JPEG", quality=DEVELOP_JPEG_QUALITY, optimize=True,
            subsampling=0)
    return im.size


def assign_names(resolved: "list[list[Path]]",
                 catalog: "dict[str, rooms.Row]"
                 ) -> "tuple[list[str], list[str]]":
    """Name every pick `CODE_NN_NNNN.jpg`. Returns (names, problems).

    The room and its index come from `rooms.md` and are not second-guessed
    here — `cull.py` decided them, with a model's help and possibly with yours, and
    this script's whole contract is that it does not reconsider. All that is added
    is the counter, restarted per room and following the order of `picks.txt`,
    which is the order of the contact sheet.

    A pick that is not in the catalogue is a problem, not a fallback name. Guessing
    would produce a file whose name claims a room nobody verified, and that name
    then travels to a client — so it is reported and the run writes nothing, the
    same way an unresolvable filename already behaves.
    """
    counters: "dict[tuple[str, int], int]" = {}
    names: "list[str]" = []
    problems: "list[str]" = []
    for paths in resolved:
        row = next((catalog[k] for k in (fold(p.name) for p in paths)
                    if k in catalog), None)
        if row is None:
            problems.append(f"not in {rooms.CATALOG_NAME}: "
                            f"{'+'.join(p.name for p in paths)}")
            names.append("")
            continue
        key = (row.code, row.index)
        counters[key] = counters.get(key, 0) + 1
        names.append(rooms.format_name(row.code, row.index,
                                           counters[key]) + ".jpg")
    return names, problems


def develop_one(n: int, name: str, paths: "list[Path]",
                out_dir: Path) -> "tuple[int, str, list[str]]":
    """Develop one pick. Returns (n, status, log lines). Runs in a worker."""
    lines: "list[str]" = []
    t0 = time.time()
    try:
        dest = out_dir / name
        if len(paths) > 1:
            rgb = fuse_bracket(paths)
            how = f"fused {len(paths)} frames"
        else:
            rgb = load_frame(paths[0])
            how = "developed raw" if paths[0].suffix.lower() in RAW_EXTS else "resized"
        w, h = write_output(rgb, dest)
        lines.append(f"{dest.name:<44s} {how}, {w}x{h}, {time.time() - t0:.1f}s")
        return n, "ok", lines
    except DevelopError as e:
        lines.append(f"{'+'.join(p.name for p in paths):<44s} FAILED — {e}")
        return n, "failed", lines
    except Exception as e:                       # noqa: BLE001 — one bad pick must not stop the rest
        lines.append(f"{'+'.join(p.name for p in paths):<44s} FAILED — "
                     f"{type(e).__name__}: {e}")
        return n, "failed", lines


# ------------------------------------------------------------------- the job

def record(job: Path, scenes: "list[list[str]]", notes: "dict[str, str]",
           resolved: "list[list[Path]]", names: "list[str]", total: int) -> None:
    """The selection round into `gate.md`, the photo table into `job.md`.

    `job.md` is appended to and never rewritten: it was born at intake with the
    delivery's name, and it holds every run since. The table is the one record of
    which camera file became which name — with the originals in the job, the
    trail from a delivered photograph back to the photographer's file.
    """
    marks = [gate.Mark(key=frames[0], back=False, comment=notes.get(frames[0], ""))
             for frames in scenes if notes.get(frames[0])]
    n = gate.rounds_so_far(job, STAGE) + 1
    gate.fold(job, STAGE, n, marks, approved=len(scenes))
    rows = [f"| `{name}` | `{'+'.join(p.name for p in paths_)}` |"
            for name, paths_ in zip(names, resolved)]
    jobs.log(job, "Developed", [
        f"{len(names)} photo(s) of {total} delivered, developed by "
        f"`pipeline/0_selection/develop.py` at {DEVELOP_LONG_EDGE}px into "
        f"`{paths.STAGE_FOLDERS['edit']}/` · `{gate.RECORD}` {STAGE} round {n}.",
        "", "| Photo | Came from |", "|---|---|", *rows])


# ----------------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("job", help="the job: 29, Job_0029 or its folder's name")
    ap.add_argument("--workers", type=int, default=WORKERS,
                    help=f"picks developed at once (default {WORKERS})")
    ap.add_argument("--force", action="store_true",
                    help=f"build {paths.STAGE_FOLDERS['edit']}/ again when the job is "
                         "already at edit. Refuses once it holds a paid result, and "
                         "removes nothing but that folder.")
    args = ap.parse_args()

    job = jobs.resolve(args.job)
    edit_dir = paths.stage_dir(job, "edit")
    at = jobs.stage_of(job)
    if args.force and at == "edit":
        paid = sorted(edit_dir.glob("*_edit*.jpg"))
        if paid:
            sys.exit(
                f"error: {rel(edit_dir)} already holds {len(paid)} paid result(s) "
                "from fal.ai.\n       --force would delete them, the "
                "logs that say which prompt made them, and\n       the review page. "
                "Delete the folder by hand if that is really what you want.")
    else:
        jobs.require_stage(job, STAGE)
    shoot = paths.stage_dir(job, STAGE)
    source = shoot / "source"
    if not source.is_dir():
        sys.exit(f"error: {rel(shoot)} has no source/ — nothing was fetched into it")

    scenes, notes = read_picks(shoot)
    index = index_source(source)

    resolved, missing = [], []
    for frames in scenes:
        try:
            resolved.append(resolve(frames, index))
        except DevelopError as e:
            missing.append(str(e))

    brackets = sum(1 for r in resolved if len(r) > 1)
    raws = sum(1 for r in resolved if r[0].suffix.lower() in RAW_EXTS)

    print(f"\n{jobs.delivery_name(job)} · {len(resolved)} pick(s) from picks.txt"
          f"{f', {len(missing)} unresolved' if missing else ''}")
    for m in missing:
        print(f"  !! {m}")
    if missing:
        print("\n   Those names are not in source/. Fix the lines in picks.txt and\n"
              "   run this again — nothing has been written yet.")
        sys.exit(1)

    catalog = rooms.read_catalog(shoot)
    if not catalog:
        sys.exit(f"error: no {rel(shoot / rooms.CATALOG_NAME)}.\n"
                 "       That file is where the room names live, and the delivered "
                 "filenames are\n       built from it. Build the contact sheet "
                 f"first:\n         {paths.cmd('select', jobs.number(job))}")
    names, unnamed = assign_names(resolved, catalog)
    for u in unnamed:
        print(f"  !! {u}")
    if unnamed:
        print(f"\n   {len(unnamed)} pick(s) have no room in "
              f"{rel(shoot / rooms.CATALOG_NAME)}, so they cannot be\n"
              "   named. Rebuild the catalogue — nothing has been written yet:\n"
              f"     {paths.cmd('select', jobs.number(job), '--free')}")
        sys.exit(1)

    # Built beside the stage folder, never in it. A leftover here is a run that
    # was killed mid-build: it holds developed copies and nothing else.
    build = job / (paths.STAGE_FOLDERS["edit"] + jobs.PARTIAL)
    if build.exists():
        shutil.rmtree(build)
        print(f"removed     {rel(build)} — left by a run that did not finish")
    build.mkdir()

    print(f"shapes      {len(resolved) - brackets - raws} jpeg · {raws} raw · "
          f"{brackets} bracket(s)")
    room_names = sorted({n.rsplit("_", 1)[0] for n in names})
    print(f"rooms       {len(room_names)}: {', '.join(room_names[:14])}"
          + (f" … +{len(room_names) - 14} more" if len(room_names) > 14 else ""))
    print(f"into        {rel(edit_dir)}")
    print(f"size        {DEVELOP_LONG_EDGE}px long edge "
          f"(the pipeline renders at 2048)\n")

    t0 = time.time()
    tally = {"ok": 0, "failed": 0}
    try:
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futures = [pool.submit(develop_one, i, names[i - 1], paths_, build)
                       for i, paths_ in enumerate(resolved, 1)]
            for fut in sorted(as_completed(futures), key=lambda f: f.result()[0]):
                n, status, lines = fut.result()
                tally[status] += 1
                for line in lines:
                    print(f"  {line}")
    except BaseException:
        shutil.rmtree(build, ignore_errors=True)
        raise

    elapsed = time.time() - t0
    print(f"\n=== {tally['ok']} developed · {tally['failed']} failed · "
          f"{elapsed:.0f}s ===")

    if tally["failed"]:
        # The half-built stage goes, and only it. A stage folder is a whole stage
        # or nothing: the edit run would have sent an incomplete set to the paid
        # API. Re-developing costs seconds and no API call, so the cheap thing to
        # throw away is the work, not that rule.
        shutil.rmtree(build, ignore_errors=True)
        sys.exit(f"\n{tally['failed']} pick(s) failed, so nothing was built — "
                 f"{rel(build)} was removed.\n   Fix or remove those lines in "
                 "picks.txt and run this again; the job is still at selection.")

    total = sum(1 for p in source.rglob("*")
                if p.is_file() and p.suffix.lower() in PHOTO_EXTS)
    try:
        record(job, scenes, notes, resolved, names, total)
        if at == "edit":
            # `--force`, past the paid-results check: the old stage goes only now,
            # with the new one whole beside it — and it is the only thing that goes.
            shutil.rmtree(edit_dir)
        jobs.enter(job, "edit", build=build)
    except BaseException:
        shutil.rmtree(build, ignore_errors=True)
        raise

    paths.notify(jobs.short(job), f"{tally['ok']} developed · ready to edit")
    print(f"\n{jobs.short(job)} is ready in {rel(edit_dir)} — these "
          f"{tally['ok']} name(s) are final and\nnothing renames them again: "
          "`enhance.py` only appends `_edit`, `mark.py` only `_final`.\n")
    print("  " + paths.cmd("edit", jobs.number(job)))


if __name__ == "__main__":
    main()
