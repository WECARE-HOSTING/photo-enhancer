#!/usr/bin/env python3
"""The archive: its index, its `originais/`, and the two ways out of it.

    ./_config/.venv/bin/python "pipeline/3_delivery/deliver.py" --reindex
    ./_config/.venv/bin/python "pipeline/3_delivery/deliver.py" --check
    ./_config/.venv/bin/python "pipeline/3_delivery/deliver.py" --return --job Job_0023
    ./_config/.venv/bin/python "pipeline/3_delivery/deliver.py" --purge-source "0 - selection/Cobertura"

`3 - completed/` has no gate. Approving what is already home approves nothing;
the only real decision left is *this one is wrong, send it back*, and that is
`--return`.

**`build_originais()` is called from `pipeline/2_watermark/batch.py`, before the job
moves.** It has to be: once the folder is here, the process that knew which
shoot it came from has exited. It lives in this file anyway because assembling
the archive is this stage's business.

## What `originais/` is for

An archived job holds the whole delivery, not just the work: the chosen photos
and the ones that were not, both at 2400 px, plus the shoot's own records. That
is what lets a job explain itself in five years without the 3.7 GB of camera
originals still existing — and it is what makes `--purge-source` safe to run.

Everything is a real copy, not a hard link. Links would cost zero bytes and show
4.18 GB *apparent* per job, and any Finder drag or Dropbox sync of the archive
would silently materialise all of it. ~370 MB of honest bytes is the better
trade.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "shared"))
import ledger  # noqa: E402
import paths  # noqa: E402
import jobs  # noqa: E402

ORIGINAIS = "originais"
PICKED = "escolhidas"
UNPICKED = "nao-escolhidas"
MANIFEST = "originais.md"

# The shoot's own records, copied in beside the photographs. A few hundred KB,
# and they are what makes the archived job self-explaining: the names, the
# picks, and the reasons, without needing the shoot folder to still exist.
SHOOT_RECORDS = ("picks.txt", "ambientes.md", "selection.md", "profile.md",
                 "fetch.md")

INDEX_PATH = paths.COMPLETED_DIR / "index.md"
INDEX_HEADER = """# Trabalhos concluídos

_Uma linha por trabalho arquivado. Escrito por `pipeline/2_watermark/batch.py` quando
você aprova um; reconstruído a partir das pastas com_
`./_config/.venv/bin/python "pipeline/3_delivery/deliver.py" --reindex`.

| Job | Fotos | Shoot | Entregue como | Terminado |
|---|---|---|---|---|
"""


# ----------------------------------------------------------------- originais/

def shoot_of(job: Path) -> "Path | None":
    """The shoot this job came from, if it is still on disk."""
    label = jobs.job_field(job, "shoot")
    if not label:
        return None
    p = Path(label)
    if not p.is_absolute():
        p = paths.DATA_ROOT / label
    return p if p.is_dir() else None


def build_originais(job: Path, emit=print) -> "Path | None":
    """Assemble `<job>/originais/`. Idempotent; refuses to overwrite a built one.

    Called before the job leaves the watermark stage. Never fatal: a job whose
    shoot has already been purged, or one from before this existed, still
    archives — it just archives without the delivery around it, and says so.
    """
    dest = job / ORIGINAIS
    if dest.exists():
        emit(f"originais   já montado em {paths.rel(dest)} — mantido")
        return dest

    shoot = shoot_of(job)
    manifest = job / MANIFEST
    if not shoot:
        emit(f"originais   pulado — {job.name} não aponta para um shoot que "
             "ainda exista (job.md, linha **Shoot:**)")
        return None

    developed = shoot / "developed"
    dest.mkdir()
    (dest / PICKED).mkdir()
    (dest / UNPICKED).mkdir()

    n_pick = 0
    for p in jobs.photos_in(job):
        shutil.copy2(p, dest / PICKED / p.name)
        n_pick += 1

    n_rest = 0
    if developed.is_dir():
        for p in sorted(developed.iterdir()):
            if p.is_file() and p.suffix.lower() in jobs.IMAGE_EXTS:
                shutil.copy2(p, dest / UNPICKED / p.name)
                n_rest += 1
    else:
        emit(f"originais   {paths.rel(developed)} não existe — só as escolhidas "
             "foram para o arquivo")

    if manifest.exists():
        manifest.replace(dest / MANIFEST)
    for name in SHOOT_RECORDS:
        src = shoot / name
        if src.exists():
            shutil.copy2(src, dest / name)

    mb = sum(f.stat().st_size for f in dest.rglob("*") if f.is_file()) / 1e6
    emit(f"originais   {n_pick} escolhidas + {n_rest} não escolhidas · "
         f"{mb:.0f} MB · {paths.rel(dest)}")
    return dest


# --------------------------------------------------------------------- index

def job_row(job: Path) -> str:
    label = jobs.job_field(job, "dropped") or "—"
    shoot = jobs.job_field(job, "shoot") or "—"
    if shoot != "—":
        shoot = Path(shoot).name
    # The folder's own mtime is bumped by any later write inside it — a
    # --reindex, a hand-edited note, a rebuilt originais/ — so an archived job
    # would keep re-dating itself to today. The deliverables do not move once
    # they are made, so the newest _final is the honest "finished" date, with
    # the folder as a fallback for the legacy jobs that have none.
    stamps = [f.stat().st_mtime for f in job.glob("*_final*.jpg")] \
        or [f.stat().st_mtime for f in job.glob("*_enhanced*.jpg")] \
        or [job.stat().st_mtime]
    finished = datetime.fromtimestamp(max(stamps), timezone.utc).date()
    return (f"| [{job.name}]({job.name}/) | {jobs.photo_count(job)} | "
            f"{ledger.cell(shoot)} | {ledger.cell(label)} | {finished} |")


def archived_jobs() -> "list[Path]":
    if not paths.COMPLETED_DIR.exists():
        return []
    return sorted((p for p in paths.COMPLETED_DIR.iterdir()
                   if p.is_dir() and jobs.JOB_RE.match(p.name)),
                  key=lambda p: p.name)


def rebuild_index(quiet: bool = False) -> None:
    """Regenerate from the folders — they are the truth, the index a convenience."""
    paths.COMPLETED_DIR.mkdir(exist_ok=True)
    found = archived_jobs()
    text = INDEX_HEADER + "".join(job_row(j) + "\n" for j in found)

    # Anything here that is not a job — older work, hand-made folders. The table
    # cannot describe it, and leaving it unmentioned makes the index look like a
    # complete picture of the folder when it is not.
    strays = sorted(p.name for p in paths.COMPLETED_DIR.iterdir()
                    if p.is_dir() and not jobs.JOB_RE.match(p.name)
                    and p.name != "__pycache__")
    if strays:
        text += ("\nTambém aqui, fora da estrutura de trabalhos: "
                 + ", ".join(f"`{s}/`" for s in strays) + "\n")
    INDEX_PATH.write_text(text, encoding="utf-8")
    if not quiet:
        print(f"index       {len(found)} trabalho(s) -> {paths.rel(INDEX_PATH)}")


def add_to_index(job: Path) -> None:
    """Add or refresh this job's row."""
    if not INDEX_PATH.exists():
        rebuild_index()
        return
    lines = INDEX_PATH.read_text(encoding="utf-8").splitlines()
    # A header that no longer matches means the columns changed under 22 legacy
    # rows. Inserting into it would put a 5-cell row under a 4-cell header and
    # nothing would raise — the table would just quietly render wrong.
    if not any(l.strip() == INDEX_HEADER.splitlines()[-2].strip() for l in lines):
        rebuild_index()
        return

    row = job_row(job)
    marker = f"| [{job.name}]("
    for i, line in enumerate(lines):
        if line.startswith(marker):
            lines[i] = row
            break
    else:
        # After the last table line, not at the end of the file — rebuild leaves
        # a footnote below the table.
        last = max((i for i, l in enumerate(lines)
                    if l.startswith("| [") or l.startswith("|---")),
                   default=len(lines) - 1)
        lines.insert(last + 1, row)
    INDEX_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"index       {paths.rel(INDEX_PATH)}")


def drop_from_index(name: str) -> None:
    if not INDEX_PATH.exists():
        return
    lines = [l for l in INDEX_PATH.read_text(encoding="utf-8").splitlines()
             if not l.startswith(f"| [{name}](")]
    INDEX_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------- checks

def check() -> int:
    """Does every job's contents agree with where it is sitting?

    A job's folder location IS its status, and nothing else records it — so
    dragging a folder in Finder silently rewrites the truth. This is the only
    thing that notices. Read-only and free; run it whenever something feels off.
    """
    problems: "list[str]" = []
    seen: "dict[str, list[Path]]" = {}
    legacy = 0

    for d in paths.JOB_DIRS:
        if not d.exists():
            continue
        for job in sorted(d.iterdir()):
            if not (job.is_dir() and jobs.JOB_RE.match(job.name)):
                continue
            seen.setdefault(job.name, []).append(job)
            photos = jobs.photos_in(job)
            where = paths.rel(d)

            # A job archived before this pipeline existed has no `_final` and
            # no `originais/`, and it is not wrong — the archive records what was
            # true when it was written and is never brought up to date. Judging
            # the past by today's rules would bury a real problem under 44
            # complaints about history.
            #
            # But "no _final and no originais/" is ALSO the signature of a job
            # dragged straight out of `1 - edit/` into the archive by hand, which
            # is exactly what this command exists to catch.
            #
            # `**Shoot:**` tells them apart, and it is the only marker that does
            # so cleanly: `develop.py` writes it into every job it mints, and
            # none of the 22 pre-restructure jobs has one. Judging by `_enhanced`
            # instead misfiled Job_0018 — archived with no result at all, which
            # predates the completeness check and is history, not a mistake.
            if d is paths.COMPLETED_DIR and not (job / ORIGINAIS).is_dir() \
                    and not any(job.glob("*_final*.jpg")):
                if not jobs.job_field(job, "shoot"):
                    legacy += 1
                    continue
                problems.append(
                    f"{where}/{job.name} came out of this pipeline but has "
                    f"neither `_final` nor `{ORIGINAIS}/` — arrastado para cá em "
                    "vez de aprovado?")
                continue

            if not photos and d is not paths.COMPLETED_DIR:
                problems.append(f"{where}/{job.name} não tem foto fonte nenhuma")
            if not (job / "job.md").exists():
                problems.append(f"{where}/{job.name} não tem job.md — foi movido "
                                "à mão sem os arquivos dele?")
            if d is paths.MARCA_DIR:
                gaps = [p.stem for p in photos if not jobs.result_of(job, p, "_edit")]
                if gaps:
                    problems.append(
                        f"{where}/{job.name} está na marca d'água mas {len(gaps)} "
                        f"foto(s) não têm `_edit` — voltou incompleto de "
                        f"{paths.rel(paths.EDIT_DIR)}")
            if d is paths.COMPLETED_DIR:
                gaps = [p.stem for p in photos if not jobs.result_of(job, p, "_final")]
                if gaps:
                    problems.append(
                        f"{where}/{job.name} está arquivado mas {len(gaps)} "
                        "foto(s) não têm `_final` — não passou pela marca d'água")
                if not (job / ORIGINAIS).is_dir():
                    problems.append(
                        f"{where}/{job.name} está arquivado sem `{ORIGINAIS}/` — "
                        "foi arrastado para cá em vez de aprovado?")

    for name, places in seen.items():
        if len(places) > 1:
            problems.append(f"{name} existe em {len(places)} estágios ao mesmo "
                            f"tempo: {', '.join(paths.rel(p.parent) for p in places)}")

    if INDEX_PATH.exists():
        listed = {l.split("[", 1)[1].split("]", 1)[0]
                  for l in INDEX_PATH.read_text(encoding="utf-8").splitlines()
                  if l.startswith("| [")}
        on_disk = {j.name for j in archived_jobs()}
        for missing in sorted(on_disk - listed):
            problems.append(f"{missing} está arquivado mas fora do index — "
                            "rode --reindex")
        for ghost in sorted(listed - on_disk):
            problems.append(f"{ghost} está no index mas não está na pasta — "
                            "rode --reindex")

    total = sum(len(v) for v in seen.values())
    tail = (f" · {legacy} anterior(es) a esta estrutura, não conferido(s)"
            if legacy else "")
    if not problems:
        print(f"check       {total} trabalho(s){tail} · nada contradiz a "
              "própria pasta")
        return 0
    print(f"check       {len(problems)} problema(s) em {total} trabalho(s)"
          f"{tail}:\n")
    for p in problems:
        print(f"  - {p}")
    return 1


# ------------------------------------------------------------------- the ways out

def send_back(name: str) -> None:
    """Archived, but wrong. Put it back in the watermark stage."""
    job = paths.COMPLETED_DIR / name
    if not job.is_dir():
        sys.exit(f"error: não há {name} em {paths.rel(paths.COMPLETED_DIR)}/")
    dest = paths.MARCA_DIR / name
    if dest.exists():
        sys.exit(f"error: {paths.rel(dest)} já existe")

    # originais/ stays behind with the archive copy? No — the whole folder goes
    # back, so it travels too, and build_originais() will find it already there
    # and keep it rather than rebuilding from a shoot that may be gone.
    paths.MARCA_DIR.mkdir(exist_ok=True)
    ledger.append(paths.COMPLETED_DIR, name, "left", jobs.photo_count(job),
                  f"-> `{paths.rel(dest)}` · devolvido")
    shutil.move(str(job), str(dest))
    drop_from_index(name)
    ledger.append(paths.MARCA_DIR, name, "entered", jobs.photo_count(dest),
                  f"devolvido de `{paths.rel(paths.COMPLETED_DIR)}`")
    print(f"devolvido   {name} -> {paths.rel(dest)}")
    print("\n  " + paths.cmd(paths.MARCA_CODE_DIR / "batch.py", "--job", name))


def purge_source(shoot_arg: str) -> None:
    """Delete a shoot's camera originals, once its work is safely archived.

    The old rule was "no script ever deletes `source/`". It is now "no script
    deletes `source/` **on its own**": this one is human-run, refuses unless the
    work is archived, and asks you to type the shoot's name.

    What goes: `source/` (the camera files), `developed/` (already copied into
    the archive) and `_proxies/` (regenerated in about two minutes). What stays:
    the shoot's records, which are small and are the map back — and the contact
    sheet with its `Abrir.command`, which from here on can only tell you the
    originals are gone (`find_shoot` says exactly that). Removing them would be a
    half-cleanup: the sheet already survives a purge in a worse state, with every
    thumbnail pointing into the deleted `_proxies/`, and this is the one script in
    the project that deletes photographs — it gets no extra reach.
    """
    shoot = Path(shoot_arg)
    if not shoot.is_absolute():
        shoot = paths.DATA_ROOT / shoot_arg
    if not shoot.is_dir():
        sys.exit(f"error: não há shoot em {shoot_arg}")

    found = [j for j in archived_jobs()
            if Path(jobs.job_field(j, "shoot") or "x").name == shoot.name]
    if not found:
        sys.exit(f"error: nenhum trabalho arquivado aponta para «{shoot.name}».\n"
                 "       Só dá para apagar o bruto de um shoot cujo trabalho já "
                 f"esteja em {paths.rel(paths.COMPLETED_DIR)}/.\n"
                 "       Se ele ainda está em produção, o bruto ainda é preciso.")

    covered = [j for j in found if (j / ORIGINAIS).is_dir()]
    if not covered:
        sys.exit(f"error: {', '.join(j.name for j in found)} veio deste shoot mas "
                 f"não tem `{ORIGINAIS}/`.\n       Nada foi guardado no arquivo, "
                 "então apagar o bruto perderia as fotos de vez.")

    targets = [d for d in (shoot / "source", shoot / "developed",
                           shoot / "_proxies") if d.is_dir()]
    if not targets:
        print(f"purge       {shoot.name} já está limpo — nada a apagar")
        return

    total = 0
    print(f"\npurge       {shoot.name}\n")
    for d in targets:
        n = sum(1 for f in d.rglob("*") if f.is_file())
        mb = sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) / 1e6
        total += mb
        print(f"  apaga     {paths.rel(d)}/  —  {n} arquivo(s), {mb:,.0f} MB")
    print(f"\n  guardado  {', '.join(j.name for j in covered)} · "
          f"{sum(1 for j in covered for _ in (j / ORIGINAIS).rglob('*.jpg'))} "
          "foto(s) a 2400px no arquivo")
    print(f"  libera    {total:,.0f} MB\n")
    print("  Isto não tem volta. Uma foto descartada ainda poderá ser promovida")
    print("  a entrega a partir do arquivo, mas em 2400px, nunca mais no bruto.")
    if len(found) == 1:
        print(f"  Também não será mais possível montar um segundo trabalho a "
              f"partir de «{shoot.name}».")

    try:
        typed = input(f"\n  Digite o nome do shoot para confirmar ({shoot.name}): ")
    except (EOFError, KeyboardInterrupt):
        print("\ncancelado — nada foi apagado")
        return
    if typed.strip() != shoot.name:
        print("cancelado — o nome não bate, nada foi apagado")
        return

    for d in targets:
        shutil.rmtree(d)
    ledger.append(paths.SELECTION_DIR, shoot.name, "stopped", 0,
                  f"bruto apagado · {total:,.0f} MB · guardado em "
                  f"{', '.join(j.name for j in covered)}")
    print(f"\napagado     {total:,.0f} MB de {shoot.name}")


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reindex", action="store_true",
                    help="rebuild index.md from the archived folders")
    ap.add_argument("--check", action="store_true",
                    help="does every job's contents agree with where it sits?")
    ap.add_argument("--return", dest="ret", action="store_true",
                    help=f"send an archived job back to {paths.MARCA_DIR.name}/")
    ap.add_argument("--job", help="which job, for --return")
    ap.add_argument("--purge-source", metavar="SHOOT",
                    help="delete a shoot's camera originals once its work is "
                         "archived. Asks first; cannot be undone")
    args = ap.parse_args()

    if args.reindex:
        rebuild_index()
    elif args.check:
        sys.exit(check())
    elif args.ret:
        if not args.job:
            ap.error("--return needs --job Job_NNNN")
        send_back(args.job)
    elif args.purge_source:
        purge_source(args.purge_source)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
