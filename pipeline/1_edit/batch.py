#!/usr/bin/env python3
"""Run a job's edit stage through fal.ai, then stop and wait for you.

    ./pe edit 29                 # batch.py --job 29
    ./pe edit 29 --rework        # redo what you marked
    ./pe approve 29              # batch.py --job 29 --approve -> the watermark stage
    ./_config/.venv/bin/python "pipeline/1_edit/batch.py" --job 29 --workers 6

One job at a time. Its `1_edit/` was built by `pipeline/0_selection/develop.py`
with the photos already named — `LIVING_01_0001.jpg` — and every result is written
back into that folder under the same name plus `_edit`, so the stage stays one
bundle: source, edit and log side by side. Nothing is renamed at this stage.

Photos run **concurrently**, `--workers` at a time; each is an independent
upload -> generate -> download chain that spends almost all its time waiting on
fal, so wall clock is set by how many run at once, not by their sum. Each
photo's output is buffered and printed as one block, so parallel runs stay
readable.

A photo that already has an `_edit.jpg` is skipped, which makes a re-run after a
partial failure a retry of just the failures. `--redo` overrides that.

**The job does not advance itself.** "The API answered" and "this is good enough
to send a client" are different questions and only the first one a script can
answer. So a finished run writes `review.html` and stops:

    ./pe edit 29           phase 1 — every photo, one fixed prompt -> review.html
    (look at it)           mark what is not good enough, write why -> gate.txt
    ./pe edit 29 --rework  phase 3 — only those, each with your sentence as the
                           entire prompt, editing the `_edit` and not the source
    ./pe approve 29        you said yes -> the watermark stage

**Phase 3 is not phase 1 again.** `pipeline/1_edit/retouch.py` sends the `_edit.jpg`
the human actually looked at, plus the original as a second reference, and their
sentence with no rules attached — `ENHANCE_PROMPT.md` is not read at all,
because the sentence exists precisely to override it.

That is why `--rework` deletes nothing, unlike every other rejection in this
project: the `_edit.jpg` is phase 3's **input**, and the `_log.md` holds the
original's CDN URL that saves uploading the photo a second time. The edit it
replaces is shelved as `_edit_rN.jpg`, and the approval discards those.

**A photo marked back with no sentence stops the run**, before anything is
recorded and before anything is spent — phase 3 *is* the sentence. Another draw
from the fixed prompt is `--redo`, which is phase 1 again.
"""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "shared"))
import gate  # noqa: E402
import paths  # noqa: E402
import review  # noqa: E402
import serve  # noqa: E402
import jobs  # noqa: E402

# The two phases this script drives, both beside it in this folder.
import enhance  # noqa: E402  — phase 1: the fixed ENHANCE_PROMPT.md, every photo
import retouch  # noqa: E402  — phase 3: one free instruction, one photo

SUFFIX = "_edit"
STAGE = "edit"          # its label in paths.STAGES and in gate.md — never a folder

# How many photos are in flight at once. Each spends most of its time waiting on
# fal, so threads (not processes) are the right tool. 4 is comfortable; raise it
# if fal keeps up, lower it to spread cost over time.
WORKERS = 4


def process(photo: Path, model: str,
            instruction: str = "") -> "tuple[Path, str, str, list[str]]":
    """Run one photo through phase 1, or through phase 3 if it carries a sentence.

    Returns (photo, status, phase, its buffered output lines). Runs in a worker
    thread, so it must not print — lines go into a buffer the main thread prints
    as one block.

    The branch is the whole difference between the two phases: with no
    instruction, `enhance.run()` sends the source and the fixed prompt; with one,
    `retouch.run()` sends the *edit* plus the original and that sentence alone.
    """
    lines: "list[str]" = []
    try:
        if instruction:
            edit = jobs.result_of(photo.parent, photo, SUFFIX)
            if edit is None:
                raise enhance.EnhanceError(
                    f"{photo.stem} has a comment but no {SUFFIX}.jpg to "
                    "retouch — run phase 1 on it first")
            retouch.run(photo, edit, instruction, model=model, emit=lines.append)
        else:
            enhance.run(photo, model=model, emit=lines.append)
    except enhance.EnhanceError as e:
        lines.append(f"FAILED      {e} — run again to retry this one")
        return photo, "failed", e.phase, lines
    except Exception as e:              # noqa: BLE001 — one bad photo must not stop the job
        lines.append(f"FAILED      {type(e).__name__}: {e}")
        return photo, "failed", "before", lines
    return photo, "ok", "", lines


def resolve(folder: Path) -> "tuple[list, list[str]]":
    """Parse the stage folder's `gate.txt`; normalise its keys to real stems.

    Forgiving about what gets pasted — a bare stem, a filename, an `_edit.jpg`
    or a path all name the same photo. Anything that still resolves to nothing
    is handed back as unknown, because a line the human wrote and the script
    silently dropped is worse than a line it complains about.
    """
    path = folder / gate.NAME
    if not path.exists():
        return [], []
    try:
        marks = gate.parse(path)
    except ValueError as e:
        sys.exit(f"error: {e}")

    known = {p.stem for p in jobs.photos_in(folder)}
    resolved, unknown = [], []
    for m in marks:
        m.key = jobs.strip_result(Path(m.key).stem)
        (resolved if m.key in known else unknown).append(m)
    return resolved, [u.key for u in unknown]


def read_gate(folder: Path, required: bool) -> "tuple[list, list[str]]":
    """`resolve()`, but insisting the file exists and names something."""
    path = folder / gate.NAME
    resolved, unknown = resolve(folder)

    if required and not resolved:
        sys.exit(
            f"error: {paths.rel(path)} names no photo of this job.\n"
            f"       Open {paths.rel(folder / review.NAME)}, mark what needs "
            "redoing, copy the\n       marks with the page's copy button and paste "
            "them into the file, replacing everything (⌘A ⌘V ⌘S).")
    return resolved, unknown


def fold_gate(job: Path, marks: "list", approved: int) -> None:
    """Write the human's decisions into the job's `gate.md` before anything is
    deleted."""
    n = gate.rounds_so_far(job, STAGE) + 1
    again = gate.repeats(job, STAGE, marks)      # ask before this round is written
    gate.fold(job, STAGE, n, marks, approved)

    if again:
        print(f"\nnote        {len(again)} photo(s) had already come back before: "
              f"{', '.join(again[:4])}{' …' if len(again) > 4 else ''}\n"
              "            A photo that fails the same way twice is "
              "ENHANCE_PROMPT.md, not another run.\n            The fix there applies "
              "to every future photo; the comment applies to this one alone.")


def write_review(job: Path, folder: Path, model: str, wall: str) -> Path:
    pairs, missing = jobs.pairs_in(folder, SUFFIX)
    # Resolved, not raw: the page looks marks up by the checkbox's data-key, so
    # a line pasted as `LIVING_01_0001_edit.jpg` has to arrive here as the stem or
    # it silently pre-fills nothing.
    marks, _ = resolve(folder)
    # What has already been asked of each photograph, so the page can show the
    # request next to the result. Read out of the logs and `gate.md` at draw
    # time — the sentences ride to a run in memory and are never state.
    dest = review.write(job, folder, pairs, model, wall, missing, marks,
                        history=review.gather(job, folder, pairs),
                        actions=gate_actions(job))
    gate.ensure_stub(folder, review.NAME, job.name)
    print(f"\npage        {paths.rel(dest)}")
    print(f'  open      "{dest}"')
    print(f'  open -e   "{folder / gate.NAME}"     # paste here (⌘A ⌘V ⌘S)')
    return dest


def gate_actions(job: Path) -> "dict[str, serve.Action]":
    """The buttons the edit page gets when a server is behind it.

    Every one of them writes the same `gate.txt` the clipboard button produces
    and then runs the same command the terminal would. `--no-serve` on the one
    that re-invokes this script: the child must not open a second server on top
    of the one launching it.
    """
    n = str(jobs.number(job))
    return {a.name: a for a in (
        serve.Action("save_gate", "Save marks", writes=gate.NAME,
                     note="Writes the marks and stops there. Nothing is sent."),
        serve.Action("rework", "Redo marked photos", writes=gate.NAME,
                     verb="edit", args=(n, "--rework", "--no-serve"), tone="bad",
                     danger="fal.ai bills for every photo it receives, and a run "
                            "cancelled half-way is still billed for what was "
                            "already sent.",
                     note="Phase 3: retouches only the marked photos, each from its "
                          "current edit, with its sentence as the whole prompt."),
        # Same rule as the clipboard approve button: approving a job you have
        # just ticked photographs in throws that rework away at the next stage.
        serve.Action("approve", "Approve edits", writes=gate.NAME,
                     verb="approve", args=(n,), tone="go",
                     note="Records this round and takes the job to the watermark, "
                          f"{paths.STAGE_FOLDERS['watermark']}/.",
                     danger="Deletes the shelved edits, the ones a retouch "
                            "replaced. After this, none of them can be brought back.",
                     outcome="ends_session", needs_clean=True),
    )}


def serve_gate(job: Path, folder: Path, allowed: bool, photos: int) -> None:
    """Hand the page over to a local server, and wait there until Ctrl-C — or,
    with no terminal here, open it served in a Terminal window of its own."""
    if not serve.enabled(allowed):
        serve.hand_over(folder, allowed)
        return
    serve.run(root=folder, page=review.NAME, actions=gate_actions(job),
              title=job.name, counts={"photos": photos})


def approve(job: Path, folder: Path) -> None:
    """You said it is good. Check it is finished, record it, then move it on.

    The check is not second-guessing you — a photo with no edit has nothing to
    show and so never appeared on the page at all. Moving a job with a hole in
    it would put it beyond the stage that knows how to fill it.
    """
    pairs, missing = jobs.pairs_in(folder, SUFFIX)
    if missing:
        sys.exit(f"error: {len(missing)} photo(s) of {jobs.short(job)} have no result:\n"
                 f"       {', '.join(missing[:8])}{' …' if len(missing) > 8 else ''}\n"
                 f"       Run {paths.cmd('edit', jobs.number(job))} to make them, "
                 "then approve.")

    marks, unknown = read_gate(folder, required=False)
    if unknown:
        print(f"note        {len(unknown)} line(s) of {gate.NAME} name no "
              f"photo of this job and were ignored: {', '.join(unknown[:4])}")
    back = [m for m in marks if m.back]
    if back:
        sys.exit(f"error: {gate.NAME} still marks {len(back)} photo(s) to "
                 f"redo:\n       {', '.join(m.key for m in back[:8])}\n"
                 "       Run --rework first, or delete those lines if "
                 "you changed your mind.")

    # Record first, delete second, advance third. Until this order existed,
    # approve unlinked the page and the rework list and *then* archived —
    # destroying the rejection history at the exact moment it became permanent.
    fold_gate(job, marks, approved=len(pairs))
    # `Open.command` goes with the page it reopens — it is scratch of exactly the
    # same kind, and left behind it would point a double-click at a stage the job
    # has already left. The next stage writes page and launcher together on its
    # first run, which is the command printed at the bottom of this one.
    for scratch in (folder / review.NAME, folder / gate.NAME, folder / gate.LAUNCHER):
        if scratch.exists():
            scratch.unlink()
    # The shelved retouch versions go too. They exist so a human can choose
    # between rounds; once the job has moved on there is nothing left to choose,
    # and every delivered job would otherwise carry 2K images nobody opens. Said
    # out loud, never silently — what happened stays in `gate.md` and each
    # `_log.md`.
    shelved = jobs.drop_shelved(folder)
    if shelved:
        print(f"discarded   {shelved} earlier retouch version(s) "
              "(`_edit_rN.jpg`)")
    print(f"approved    {jobs.short(job)} · {len(pairs)} photo(s)")
    jobs.enter(job, "watermark")
    print("\nNow the watermark:\n  " + paths.cmd("mark", jobs.number(job)))


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--job", required=True,
                    help="the job: 29, Job_0029 or its folder's name")
    ap.add_argument("--model", default=enhance.DEFAULT_MODEL)
    ap.add_argument("--workers", type=int, default=WORKERS,
                    help=f"photos in flight at once (default {WORKERS})")
    ap.add_argument("--redo", action="store_true",
                    help="re-run photos that already have a result, overwriting it")
    ap.add_argument("--rework", action="store_true",
                    help=f"phase 3: read {gate.NAME} and retouch just the photos "
                         "it marks — each one's comment is the whole prompt, and "
                         "it edits the result, not the source")
    ap.add_argument("--approve", action="store_true",
                    help="you looked at the page and it is good — move the job on. "
                         "What `./pe approve` runs")
    ap.add_argument("--page-only", action="store_true",
                    help=f"redraw {review.NAME} from what is already on disk and "
                         "serve it, without sending anything. What "
                         f"{gate.LAUNCHER} runs")
    ap.add_argument("--serve", action=argparse.BooleanOptionalAction, default=True,
                    help="hand the review page to a local server so its buttons "
                         "work, and wait there until Ctrl-C (default: yes). "
                         "--no-serve is what every button passes to the command "
                         "it launches, so a child never opens a second one")
    args = ap.parse_args()

    job = jobs.resolve(args.job)
    folder = jobs.require_stage(job, STAGE)
    n = jobs.number(job)
    all_photos = jobs.photos_in(folder)
    if not all_photos:
        sys.exit(f"error: {paths.rel(folder)} has no photos in it")

    if args.approve:
        approve(job, folder)
        return

    # What `Open.command` runs, and the reason that shortcut exists at all: it
    # redraws the page from what is on disk and serves it, looking at no photo and
    # sending nothing. A plain run would retry every photo that has no `_edit` —
    # correct when you type it, a surprise when you double-click it, and the fal.ai
    # bill does not care which of the two it was.
    if args.page_only:
        write_review(job, folder, args.model, "no run")
        print("\nWhen it is good:\n  " + paths.cmd("approve", n))
        serve_gate(job, folder, args.serve, len(all_photos))
        return

    instructions: "dict[str, str]" = {}
    if args.rework:
        marks, unknown = read_gate(folder, required=True)
        if unknown:
            print(f"note        {len(unknown)} line(s) of {gate.NAME} name no "
                  f"photo of {jobs.short(job)} and were ignored: {', '.join(unknown[:4])}")
        back = [m for m in marks if m.back]

        # Only `note` lines: nothing is coming back. Say so and stop, rather than
        # folding a round, deleting the paste target and then reporting "all N
        # already have a result — use --redo", which is about a different
        # situation entirely. The notes are still in gate.txt, so a real mark can
        # be added to them and the same command run again.
        if not back:
            sys.exit(
                f"error: {gate.NAME} has only `{gate.NOTE}` lines — no photo is "
                "marked to go back.\n       A `note` is a remark, not a retouch "
                "request; nothing was sent and nothing was recorded.\n"
                f"       Start the line of each photo you want redone with "
                f"`{gate.REDO}`, or approve:\n         " + paths.cmd("approve", n))

        # Refuse BEFORE fold_gate() and before anything is sent. A photo marked
        # with no sentence has nothing to send — phase 3 IS the sentence — and
        # folding first would write a round into gate.md that never happened.
        # gate.txt is left untouched so the marks survive to be written on.
        silent = [m.key for m in back if not m.comment]
        if silent:
            sys.exit(
                f"error: {len(silent)} photo(s) marked with no comment:\n"
                f"       {', '.join(silent[:8])}{' …' if len(silent) > 8 else ''}\n"
                "       What you write in the box IS the whole instruction phase 3 "
                "sends —\n       without it there is nothing to ask. Open "
                f"{paths.rel(folder / review.NAME)}, write why\n       for each one, "
                "copy and paste again.\n\n"
                "       If you only want another draw from the standard prompt, that "
                "is --redo,\n       which redoes the photo from scratch, from the "
                "original.")

        fold_gate(job, marks, approved=len(all_photos) - len(back))
        # The sentences ride to the run below in memory. Nothing writes them
        # where a later run could read them back: a plain re-run is phase 1 with
        # ENHANCE_PROMPT.md alone, which is the honest default.
        instructions = {m.key: m.comment for m in back}
        print(f"retouch     {len(back)} photo(s) back: "
              f"{', '.join(m.key for m in back[:4])}"
              f"{' …' if len(back) > 4 else ''}")
        # Nothing is deleted here, and that is the difference from every other
        # rejection in this project. The `_edit.jpg` is phase 3's INPUT, and the
        # `_log.md` carries the original's CDN URL that saves re-uploading it.
        # The previous edit is shelved as `_edit_rN.jpg` by retouch.run().

        # Reset the paste target now that its marks are recorded in gate.md and
        # acted on. Leaving them there was a dead end: the page pre-filled itself
        # with photos that had already been redone, and --approve refused forever
        # because the file still asked for a rework it had already had.
        (folder / gate.NAME).unlink(missing_ok=True)

    if args.rework:
        # An explicit list, not the skip rule: phase 3's input is the `_edit.jpg`
        # that the skip rule would take as "already done". Only the marked photos
        # run, and each runs whether or not it has a result.
        marked = set(instructions)
        photos = [p for p in all_photos if p.stem in marked]
        skipped = 0
    else:
        photos = all_photos if args.redo else [
            p for p in all_photos if not jobs.is_done(folder, p, SUFFIX)]
        skipped = len(all_photos) - len(photos)

    if not photos:
        print(f"{jobs.short(job)}: all {len(all_photos)} photo(s) already have a "
              "result — use --redo to run them again")
        write_review(job, folder, args.model, "no run")
        print("\nWhen it is good:\n  " + paths.cmd("approve", n))
        serve_gate(job, folder, args.serve, len(all_photos))
        return

    workers = max(1, min(args.workers, len(photos)))
    print(f"\n{jobs.short(job)} · {'retouch' if args.rework else 'edit'} · "
          f"{len(photos)} photo(s)"
          f"{f' ({skipped} already done, skipped)' if skipped else ''}"
          f" · {workers} at a time · {args.model}")

    t_start = time.time()
    tally = {"ok": 0, "failed": 0}
    billed = {"before": 0, "after": 0}
    errors: "list[str]" = []

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(process, p, args.model,
                               instructions.get(p.stem, "")): p
                   for p in photos}
        for done, future in enumerate(as_completed(futures), 1):
            photo, status, phase, lines = future.result()
            tally[status] += 1
            if status == "failed":
                billed[phase] += 1
                errors.append(next((l.split(None, 1)[1] for l in lines
                                    if l.startswith("FAILED")), "?"))
            print(f"\n--- {photo.name}  [{done}/{len(photos)}] ---")
            for line in lines:
                print(line)

    elapsed = time.time() - t_start
    wall = f"{elapsed:.0f}s" if elapsed < 90 else f"{elapsed / 60:.1f} min"
    # Where a failure died says whether it was billed. At 2am, after two
    # failures in a batch of sixty, "did I pay for 60 or for 62" is a real
    # question and nobody opens sixty log files to answer it.
    where = (f" ({billed['before']} before sending, {billed['after']} after)"
             if tally["failed"] else "")
    summary = f"{tally['ok']} ok · {tally['failed']} failed{where} · {wall}"
    print(f"\n=== {jobs.short(job)}: {summary} ({elapsed / len(photos):.1f}s per photo) ===")

    # The run's record is a block in the job's own `job.md`, which travels with
    # the job and holds its whole history in order.
    jobs.log_run(job, [f"Phase: {'3 — retouch' if args.rework else '1 — edit'}",
                       f"Model: `{args.model}`", f"Result: {summary}"])
    write_review(job, folder, args.model, wall)
    paths.notify(f"{jobs.short(job)} — {'retouch' if args.rework else 'edit'}", summary)

    if tally["failed"]:
        whole = jobs.failure_summary(errors)
        print(f"\nwarning     {whole}" if whole else
              f"\n{tally['failed']} photo(s) failed — run again to retry just "
              "those.\nThe page above shows the ones that worked.")
        serve_gate(job, folder, args.serve, len(all_photos))
        return

    print("\nLook at the page, and send back what went wrong:\n"
          f"  mark it, write what to change, and press Redo —\n"
          "  or, without a server: copy the marks, paste them into "
          f"{paths.rel(folder / gate.NAME)}, and\n  "
          + paths.cmd("edit", n, "--rework")
          + "\n\nor approve, which is the only thing that moves the job on:\n  "
          + paths.cmd("approve", n))
    serve_gate(job, folder, args.serve, len(all_photos))


if __name__ == "__main__":
    main()
