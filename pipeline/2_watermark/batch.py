#!/usr/bin/env python3
"""Put the WeCare mark on a job's edits, then wait for you.

    ./pe mark 29                 # batch.py --job 29
    ./pe mark 29 --rebrand       # redo all, free
    ./pe mark 29 --rework        # redo what you marked
    ./pe approve 29              # batch.py --job 29 --approve -> 3_delivery/, the remote

Reads each `<name>_edit.jpg` in the job's `1_edit/` and writes `<name>_final.jpg`
into its `2_watermark/`. The API's output is never touched, which is the whole
reason this stage is cheap to be wrong in: **nothing here calls fal.ai, nothing
here costs money, and re-running it is free and instant.** If the mark is too
big, edit a constant in `mark.py` and run `--rebrand`.

Serial, not threaded. Stage 1 is network-bound and wants four photos in flight;
this is pure Pillow on the CPU, where threads buy nothing and only make the
output interleave.

A photo is re-marked when its `_final` is missing, older than its `_edit`, or
older than the logo file itself — so replacing the PNG in `_config/logos/`
re-marks the whole job on the next run, for free, without anyone remembering to
ask for it.

    ./pe mark 29            mark them -> review.html
    (look at it)            the 1:1 crop is the point; mark what is wrong, force
                            the ink if you want -> gate.txt
    ./pe mark 29 --rework   redoes just those, honouring the override
    ./pe approve 29         the finals move into 3_delivery/ — what a client gets —
                            and the whole job goes to the remote, deleted here
                            only once the copy is proven (pipeline/3_delivery/)
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "shared"))
import gate  # noqa: E402
import mark  # noqa: E402
import paths  # noqa: E402
import review  # noqa: E402
import serve  # noqa: E402
import jobs  # noqa: E402

# The delivery stage's module, imported rather than spawned: it has a name no
# other stage uses and imports only shared modules, so nothing collides here.
sys.path.append(str(paths.DELIVERY_CODE_DIR))
import deliver  # noqa: E402

SUFFIX = mark.SUFFIX          # "_final"
SOURCE = mark.SOURCE_SUFFIX   # "_edit"
STAGE = "watermark"     # its label in paths.STAGES and in gate.md — never a folder
RECORD = mark.RECORD

# Two folders, always named: the edit stage's, which holds every source photo
# and its `_edit`, and this stage's own, which holds the `_final`s and the page.
# Each call below says which one it means — they are not one folder any more.


def logo_mtime() -> float:
    return max(p.stat().st_mtime for p in (mark.LOGO_DARK_INK, mark.LOGO_LIGHT_INK)
               if p.exists())


def needs_mark(edits: Path, marks: Path, photo: Path, since: float) -> bool:
    """Missing, stale against its own `_edit`, or older than the logo art."""
    final = jobs.result_of(marks, photo, SUFFIX)
    if not final:
        return True
    edit = jobs.result_of(edits, photo, SOURCE)
    if not edit:
        return False                       # nothing to make it from; reported elsewhere
    return final.stat().st_mtime < max(edit.stat().st_mtime, since)


def check_logos() -> None:
    """Fail before doing anything if the art is not there or not readable."""
    try:
        mark.inks()
    except mark.MarcaError as e:
        sys.exit(f"error: {e}")


def resolve(edits: Path, marks_dir: Path) -> "tuple[list, list[str]]":
    """This stage's `gate.txt`, its keys normalised to the edit stage's stems."""
    path = marks_dir / gate.NAME
    if not path.exists():
        return [], []
    try:
        marks, bad = gate.parse(path)
    except ValueError as e:
        sys.exit(f"error: {e}")
    known = {p.stem for p in jobs.photos_in(edits)}
    ok, unknown = [], list(bad)
    for m in marks:
        m.key = jobs.strip_result(Path(m.key).stem)
        (ok if m.key in known else unknown).append(m)
    return ok, [getattr(u, "key", u) for u in unknown]


def facts_for(edits: Path, photos: "list[Path]",
              overrides: "dict[str, dict] | None" = None) -> "dict[str, dict]":
    """Measure every photo that has an `_edit`, without writing anything.

    Measured fresh rather than read out of `watermark.md`, because nothing in this
    project reads a log to decide anything — and measuring is deterministic and
    costs milliseconds.

    `overrides` matters: measuring with none would report the *auto* ink for a
    photo whose `_final` was deliberately forced to the other one, so the gate
    page's badge would contradict the pixels next to it and the radio above it.
    """
    overrides = overrides or {}
    out = {}
    for p in photos:
        edit = jobs.result_of(edits, p, SOURCE)
        if not edit:
            continue
        o = overrides.get(p.stem, {})
        try:
            out[p.stem] = mark.run(
                edit, write=False, variant=o.get("variant"),
                glow={"on": True, "off": False}.get(o.get("glow")))
        except mark.MarcaError:
            pass
    return out


def write_record(job: Path, marks: Path, facts: "dict[str, dict]") -> None:
    """`watermark.md` — one row per photo, one file per job, in its watermark
    folder.

    Deliberately not a `<name>_wm_log.md` per photo, the way stage 1 does it.
    That file exists there because every fal call is remote, unique, billed and
    unreproducible. This is local, free, deterministic and identical across the
    whole job: fifty files each repeating the same six settings would be fifty
    copies of one fact.
    """
    rows = ["| Foto | Tinta | Contraste | Glow | Caixa | Fundo |",
            "|---|---|---|---|---|---|"]
    for stem in sorted(facts):
        f = facts[stem]
        mx, my, lw, lh = f["box"]
        rows.append(
            f"| `{stem}` | {f['variant']} | {f['contrast']:.2f}:1 | "
            f"{f['reason'] or '—' if f['glow'] else 'não'} | "
            f"{lw}×{lh} @ {mx} | L {f['L']:.3f} · σ {f['std']:.3f} |")

    (marks / RECORD).write_text(
        f"# {job.name} — marca d'água\n\n"
        f"_Uma linha por foto. Escrito por `{paths.rel(Path(__file__))}`; nada lê de "
        "volta._\n\n"
        f"| | |\n|---|---|\n"
        f"| Arte | `{mark.LOGO_DARK_INK.name}` · `{mark.LOGO_LIGHT_INK.name}` |\n"
        f"| Tamanho | {mark.LOGO_HEIGHT_PCT:.1%} do lado maior (altura) · margem "
        f"{mark.MARGIN_PCT:.0%} · opacidade {mark.OPACITY:.0%} |\n"
        f"| Glow quando | contraste < {mark.MIN_CONTRAST} ou desvio > "
        f"{mark.BUSY_STD} |\n\n" + "\n".join(rows) + "\n",
        encoding="utf-8")


def fold_gate(job: Path, marks: "list", approved: int) -> None:
    n = gate.rounds_so_far(job, STAGE) + 1
    gate.fold(job, STAGE, n, marks, approved)


def write_review(job: Path, edits: Path, marks_dir: Path, wall: str,
                 overrides: "dict[str, dict] | None" = None) -> Path:
    photos = jobs.photos_in(edits)
    facts = facts_for(edits, photos, overrides)
    trios, missing = [], []
    for p in photos:
        edit = jobs.result_of(edits, p, SOURCE)
        final = jobs.result_of(marks_dir, p, SUFFIX)
        if edit and final and p.stem in facts:
            trios.append((edit, final, facts[p.stem]))
        else:
            missing.append(p.stem)
    marks, _ = resolve(edits, marks_dir)
    dest = review.write(job, marks_dir, trios, wall, missing, marks)
    gate.ensure_stub(marks_dir, review.NAME, job.name)
    print(f"\npágina      {paths.rel(dest)}")
    print(f'  open      "{dest}"')
    print(f'  open -e   "{marks_dir / gate.NAME}"     # cole aqui (⌘A ⌘V ⌘S)')
    return dest


def gate_actions(job: Path) -> "dict[str, serve.Action]":
    """The buttons the watermark page gets when a server is behind it.

    Free stage, so no money warning — but `--no-serve` still rides on every
    command that re-invokes this script, for the same reason as everywhere else.
    """
    n = str(jobs.number(job))
    return {a.name: a for a in (
        serve.Action("save_gate", f"Salvar em {gate.NAME}", writes=gate.NAME,
                     note="grava as marcações e para aí"),
        serve.Action("rework", "Refazer as marcadas", writes=gate.NAME,
                     verb="mark", args=(n, "--rework", "--no-serve"), tone="bad",
                     note="re-marca só as marcadas, honrando a tinta forçada — "
                          "local e de graça"),
        serve.Action("rebrand", "Re-marcar todas", verb="mark",
                     args=(n, "--rebrand", "--no-serve"),
                     note="refaz a marca em todas — o laço para afinar tamanho "
                          "e posição, sem custo"),
        serve.Action("approve", "Aprovar e arquivar", writes=gate.NAME,
                     verb="approve", args=(n,), tone="go",
                     note="as finais vão para "
                          f"{paths.STAGE_FOLDERS['delivery']}/ — o que o cliente "
                          "recebe — e o trabalho inteiro sobe para o Drive; a cópia "
                          "daqui só é apagada depois de conferida",
                     outcome="ends_session", needs_clean=True),
    )}


def serve_gate(job: Path, marks_dir: Path, allowed: bool, photos: int) -> None:
    """Hand the page to a local server, and wait there until Ctrl-C."""
    if not serve.enabled(allowed):
        return
    serve.run(root=marks_dir, page=review.NAME, actions=gate_actions(job),
              title=job.name, counts={"fotos": photos})


def approve(job: Path, edits: Path, marks_dir: Path) -> None:
    """You said the mark is right. Record it, then hand the finals over to the
    delivery stage — `3_delivery/` holds exactly what a client gets."""
    # An approval interrupted while moving left some finals in the delivery
    # folder it was building. Back they go, first: the job is still here.
    build = job / (paths.STAGE_FOLDERS["delivery"] + jobs.PARTIAL)
    if build.is_dir():
        for f in sorted(build.iterdir()):
            os.replace(f, marks_dir / f.name)
        build.rmdir()
        print(f"nota        {build.name}/ de uma aprovação interrompida foi desfeito")

    photos = jobs.photos_in(edits)
    missing = [p.stem for p in photos if not jobs.result_of(marks_dir, p, SUFFIX)]
    if missing:
        sys.exit(f"error: {len(missing)} foto(s) de {jobs.short(job)} não têm marca:\n"
                 f"       {', '.join(missing[:8])}{' …' if len(missing) > 8 else ''}\n"
                 f"       Rode {paths.cmd('mark', jobs.number(job))} — é grátis — "
                 "e depois aprove.")

    marks, unknown = resolve(edits, marks_dir)
    if unknown:
        print(f"nota        {len(unknown)} linha(s) de {gate.NAME} não nomeiam "
              f"foto deste trabalho: {', '.join(unknown[:4])}")
    back = [m for m in marks if m.back]
    if back:
        sys.exit(f"error: {gate.NAME} ainda marca {len(back)} foto(s) para "
                 f"refazer:\n       {', '.join(m.key for m in back[:8])}\n"
                 "       Rode --rework primeiro (é grátis), ou apague essas linhas.")

    # Record, then delete scratch, then hand over. A crash leaves a recorded
    # decision with unfinished work — recoverable — rather than finished work
    # with no record of who approved it.
    fold_gate(job, marks, approved=len(photos))
    # The launcher goes with the page it reopens: the delivery stage has no page,
    # so a surviving one would offer to reopen one that no longer exists.
    for scratch in (marks_dir / review.NAME, marks_dir / gate.NAME,
                    marks_dir / gate.LAUNCHER):
        if scratch.exists():
            scratch.unlink()
    print(f"aprovado    {jobs.short(job)} · {len(photos)} foto(s)")
    # Built beside, then renamed into place: `3_delivery/` appears holding every
    # final or does not appear at all, so no stage ever shows half a delivery.
    finals = sorted(p for p in marks_dir.glob(f"*{SUFFIX}*.jpg") if p.is_file())
    build.mkdir()
    for f in finals:
        f.rename(build / f.name)
    dest = jobs.enter(job, "delivery", build=build)
    print(f"entregue    {len(finals)} foto(s) -> {paths.rel(dest)}")


def deliver_now(job: Path) -> None:
    """After the approval, the delivery: `deliver.archive()`, which uploads the job,
    proves the copy and only then deletes it here.

    Whatever happens in it, this returns, and the approval exits 0: the job did
    move to delivery, and a non-zero exit tells the review page that nothing
    changed, which would be false. A delivery that did not finish says so loudly
    itself, with `./pe upload N`; the job waits at delivery, approved, and
    `./pe status` names the same command.
    """
    try:
        deliver.archive(job)
    except BaseException as e:            # noqa: BLE001 — even Ctrl-C: the approval stands
        why = "was interrupted" if isinstance(e, KeyboardInterrupt) else (
            f"stopped: {type(e).__name__}: {e}" if not isinstance(e, SystemExit)
            else f"stopped (exit {e.code})")
        then = (f"It stays here, approved, at delivery. When that is fixed: "
                f"{paths.cmd('upload', jobs.number(job))}" if job.is_dir() else
                f"Its folder has left {paths.rel(paths.JOBS_DIR)}/: "
                f"{paths.cmd('check')} says where it is.")
        print(f"\n!! The delivery of {jobs.short(job)} {why}.\n!! {then}",
              file=sys.stderr, flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--job", required=True,
                    help="the job: 29, Job_0029 or its folder's name")
    ap.add_argument("--rebrand", action="store_true",
                    help="re-mark every photo, overwriting. Free — this is the "
                         "loop for tuning the mark's size or position")
    ap.add_argument("--rework", action="store_true",
                    help=f"read {gate.NAME} and re-mark just what it names, "
                         "honouring any forced ink")
    ap.add_argument("--approve", action="store_true",
                    help="you looked at the page and it is good — hand the finals "
                         "over to the delivery stage, then deliver the job to the "
                         "remote. What `./pe approve` runs")
    ap.add_argument("--page-only", action="store_true",
                    help=f"redraw {review.NAME} from what is already on disk and "
                         f"serve it, marking nothing. What {gate.LAUNCHER} runs")
    ap.add_argument("--serve", action=argparse.BooleanOptionalAction, default=True,
                    help="hand the review page to a local server so its buttons "
                         "work, and wait there until Ctrl-C (default: yes). "
                         "--no-serve is what every button passes to the command "
                         "it launches, so a child never opens a second one")
    args = ap.parse_args()

    check_logos()
    job = jobs.resolve(args.job)
    marks_dir = jobs.require_stage(job, STAGE)
    edits = paths.stage_dir(job, "edit")
    n = jobs.number(job)
    photos = jobs.photos_in(edits)
    if not photos:
        sys.exit(f"error: {paths.rel(edits)} has no photos in it")

    if args.approve:
        approve(job, edits, marks_dir)
        deliver_now(job)
        return

    # What `Open.command` runs: redraw the page from what is on disk and serve
    # it. Marking is free here, so this is about time and about a shortcut meaning
    # one thing on every page — not about money.
    if args.page_only:
        write_review(job, edits, marks_dir, "sem run")
        print("\nQuando estiver bom:\n  " + paths.cmd("approve", n))
        serve_gate(job, marks_dir, args.serve, len(photos))
        return

    overrides: "dict[str, dict]" = {}
    if args.rework:
        marks, unknown = resolve(edits, marks_dir)
        if unknown:
            print(f"nota        {len(unknown)} linha(s) ignoradas: "
                  f"{', '.join(unknown[:4])}")
        back = [m for m in marks if m.back]
        if not back and not any(m.opts for m in marks):
            sys.exit(f"error: {gate.NAME} não marca nenhuma foto para refazer.")
        fold_gate(job, marks, approved=len(photos) - len(back))
        overrides = {m.key: m.opts for m in marks if m.back or m.opts}
        removed = jobs.drop_results(marks_dir, [m.key for m in back], SUFFIX)
        print(f"rework      {len(back)} foto(s), {removed} arquivo(s) apagado(s)")
        # Same reason as the edit stage: the marks are in gate.md now, and a
        # stale gate.txt would block the approval permanently.
        (marks_dir / gate.NAME).unlink(missing_ok=True)

    since = logo_mtime()
    todo = photos if args.rebrand else [
        p for p in photos
        if needs_mark(edits, marks_dir, p, since) or p.stem in overrides]
    skipped = len(photos) - len(todo)

    if not todo:
        print(f"{jobs.short(job)}: as {len(photos)} foto(s) já estão marcadas — "
              "use --rebrand para refazer todas")
        write_review(job, edits, marks_dir, "sem run")
        print("\nQuando estiver bom:\n  " + paths.cmd("approve", n))
        serve_gate(job, marks_dir, args.serve, len(photos))
        return

    print(f"\n{jobs.short(job)} · {len(todo)} foto(s)"
          f"{f' ({skipped} já marcadas)' if skipped else ''} · sem API, sem custo")

    t_start = time.time()
    facts: "dict[str, dict]" = {}
    failed: "list[str]" = []

    for i, photo in enumerate(todo, 1):
        edit = jobs.result_of(edits, photo, SOURCE)
        if not edit:
            failed.append(f"{photo.stem}: sem {SOURCE}.jpg — "
                          f"{paths.rel(edits)} está incompleto?")
            continue
        o = overrides.get(photo.stem, {})
        try:
            f = mark.run(edit, out_dir=marks_dir,
                          emit=lambda s: print(f"  [{i}/{len(todo)}] {s}"),
                          variant=o.get("variant"),
                          glow={"on": True, "off": False}.get(o.get("glow")))
            facts[photo.stem] = f
        except mark.MarcaError as e:
            failed.append(f"{photo.stem}: {e}")
        except Exception as e:      # noqa: BLE001 — one truncated JPEG must not
            failed.append(f"{photo.stem}: {type(e).__name__}: {e}")
            # stop the other 59. Stage 1 already treats one bad photo this way;
            # here the whole batch is free to re-run, so failing soft costs
            # nothing and failing hard would strand the job mid-stage.

    # Photos marked this run keep their real facts; the rest are measured. The
    # `if k not in facts` is what stops a measurement without the override from
    # overwriting the truth of a photo that was just forced.
    facts |= {k: v for k, v in facts_for(edits, photos, overrides).items()
              if k not in facts}
    write_record(job, marks_dir, facts)

    elapsed = time.time() - t_start
    wall = f"{elapsed:.1f}s"
    tally = {}
    for f in facts.values():
        tally[f["variant"]] = tally.get(f["variant"], 0) + 1
    summary = (f"{len(facts)} marcadas · {tally.get('escuro', 0)} preta · "
               f"{tally.get('claro', 0)} branca · "
               f"{sum(1 for f in facts.values() if f['glow'])} com glow · {wall}")
    if failed:
        summary += f" · {len(failed)} falhas"
    print(f"\n=== {jobs.short(job)}: {summary} ===")
    for line in failed:
        print(f"FALHOU      {line}")

    jobs.log_run(job, [f"Marca: {summary}"])
    write_review(job, edits, marks_dir, wall, overrides)
    paths.notify(f"{jobs.short(job)} — marca", summary)

    print("\nO recorte 1:1 na página é o que importa. Se algo estiver errado:\n"
          "  marque e aperte 'Refazer as marcadas' — ou, sem servidor:\n"
          f"  'Copiar marcações', cole em {paths.rel(marks_dir / gate.NAME)}, e\n  "
          + paths.cmd("mark", n, "--rework")
          + "\n\nou aprove, que entrega o trabalho:\n  "
          + paths.cmd("approve", n))
    serve_gate(job, marks_dir, args.serve, len(photos))


if __name__ == "__main__":
    main()
