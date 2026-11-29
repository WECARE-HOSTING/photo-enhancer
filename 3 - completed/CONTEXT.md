# 3 - completed — the archive

_Last updated: 2026-07-31_

**Input:** a `Job_NNNN/` approved at the watermark gate, `originais/` already
assembled inside it
**Process:** none. Nothing runs on a photograph here
**Output:** a row in `index.md`, and a folder that still explains itself in five
years

**There is no gate here.** Approving something already home approves nothing.
The only real decision left is *this one is wrong, send it back*, and that is
`archive.py --return`. This is the one numbered folder that does not stop and
ask you anything.

---

## What an archived job holds

```
3 - completed/Job_0023/
├── job.md                      the shoot, the label, every run, every gate
├── gate.md                     every human decision, all three stages, oldest first
├── marca.md                    one row per photo: ink, contrast, glow
├── SALA_01_0001.jpg            the source, developed at 2400px
├── SALA_01_0001_edit.jpg       what the API returned
├── SALA_01_0001_final.jpg      with the mark — this is what a client gets
├── SALA_01_0001_log.md         what was sent to fal and what came back
└── originais/
    ├── escolhidas/             the 63 that became work, 2400px
    ├── nao-escolhidas/         the 244 that did not, 2400px
    ├── originais.md            every delivered file, its size, and what it became
    └── picks.txt ambientes.md selection.md profile.md fetch.md
```

`originais/` is why the camera originals can be deleted. It holds the **whole
delivery**, not just the work, at the same resolution as the photographs that
went through the pipeline — so a discarded frame can still be promoted to a
deliverable later. Roughly 370 MB per job against 3.7 GB of raw.

**Real copies, not hard links.** Links would have cost zero bytes and shown
4.18 GB *apparent* per job, and any Finder drag or Dropbox sync of this folder
would have silently materialised every one of them. Honest bytes are worth the
disk.

`originais.md` is written by `develop.py`, at the only moment one process knows
both which source file became which name and which were left out. `archive.py`
copies it in; nothing re-derives it.

## Running it

```bash
./_config/.venv/bin/python "3 - completed/archive.py" --check      # free, read-only
./_config/.venv/bin/python "3 - completed/archive.py" --reindex
./_config/.venv/bin/python "3 - completed/archive.py" --return --job Job_0023
./_config/.venv/bin/python "3 - completed/archive.py" --purge-source "0 - selection/Cobertura"
```

## `--check`, and the thing it exists for

A job's folder location **is** its status. Nothing else records it — there is no
status field anywhere, deliberately, because a second record of where a job is
can disagree with where it actually is.

The cost of that is real: dragging a `Job_NNNN/` folder in Finder silently
rewrites the truth, and nothing notices. `--check` is what notices. It walks all
three job folders and reports anything whose contents contradict where it sits —
archived without `originais/`, in the watermark stage without an `_edit`, the
same number in two places at once, in the folder but not in the index.

It **skips the 22 jobs archived before this structure existed**. They have no
`_final` and no `originais/`, and that is not wrong: the archive records what
was true when it was written and is never brought up to date. Judging them by
today's rules would bury a real problem under forty complaints about history.

## `index.md`

One row per job. Not the source of truth — the folders are — so a row can go
stale and nothing will notice; `--reindex` rebuilds the whole file from what is
actually on disk.

`add_to_index` compares the header before inserting. When the columns change,
inserting a new row would put a 5-cell row under a 4-cell header and nothing
would raise; the table would just quietly render wrong. So a header mismatch
triggers a rebuild instead. The 22 legacy rows survive it, degraded to `—` where
they have no answer.

## Deleting the originals

The rule used to be *no script ever deletes `source/`*. It is now:

> **No script deletes `source/` on its own.**

`--purge-source` is human-run and refuses unless a job from that shoot is
already archived **with** its `originais/`. It prints exactly what it will
delete and how much that frees, then asks you to type the shoot's name.

What goes: `source/` (the camera files), `developed/` (already copied into the
archive) and `_proxies/` (regenerated in about two minutes). What stays: the
shoot's records, which are small and are the map back.

**It cannot be undone, and it has one consequence worth saying out loud:** a
discarded photograph can still be promoted to a deliverable afterwards, but from
2400 px, never again from the raw. And if only one job ever came out of that
shoot, a second one becomes impossible. That is the trade the resolution choice
was made for — see `0 - selection/CONTEXT.md` → "Disk".

## `--return`

Moves the whole folder back to `2 - marca dagua/` and drops its index row.
`originais/` travels with it and is kept, not rebuilt — the shoot it came from
may not exist any more.

There is no `--return` to `1 - edit/`. A job that needs the API again has a
problem the watermark stage cannot see, and walking it back two stages by hand
is rare enough to stay a hand operation.

## Never

- **Never run `--purge-source` on your own initiative.** It deletes
  photographs.
- **Never run `--return` on your own initiative.** It un-finishes a job the user
  said was finished.
- **Never open, compare or grade an archived result.** Same rule as everywhere
  else: judging photographs is the user's, on their screen.

## Non-jobs in here

`Test/` — everything processed before the job structure existed (2026-07-25/26),
moved here as-is from the old `output/` folder. Flat `{id}_enhanced.jpg` naming,
no `job.md`, and its logs cite paths that no longer exist. Read-only history;
the scripts ignore it because it does not match `Job_NNNN`, and `--reindex`
mentions it in a footnote so the table does not read as a complete picture of
the folder.
