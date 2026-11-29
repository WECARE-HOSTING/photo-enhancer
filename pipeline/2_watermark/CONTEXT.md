# Watermark — `pipeline/2_watermark/`

## Purpose

Stamp the WeCare logo into the top-left corner of every approved edit, choosing for each photo the ink that stays
legible over what is behind it. Local and free: nothing here calls an API.

## Inputs

This job:
- `jobs/<job>/1_edit/ROOM_NN_NNNN_edit.jpg` — the approved edits; never modified here;
- `2_watermark/gate.txt` — the marks, written by the page.

Every job:
- `_config/logos/logo-dark.png` (black ink, for light backgrounds) and `_config/logos/logo-light.png` (white ink, for dark
  ones): the stacked lockup, one ink each, transparent background.
- The constants at the top of `pipeline/2_watermark/mark.py` (see "Tuning the mark").

## Commands

| Command | What it does | Cost | Who may start it | It worked when you see |
|---|---|---|---|---|
| `./pe mark <job>` | marks every photo whose `_final` is missing, older than its `_edit`, or older than a logo file | free | anyone | `=== Job_NNNN: N marked · …` and `DONE mark Job_NNNN` |
| `./pe mark <job> --rework` | re-marks the photos `gate.txt` marks, with any ink forced there | free | anyone | `rework      N photo(s), N file(s) deleted` … `DONE mark` |
| `./pe mark <job> --rebrand` | re-marks every photo, choosing each ink afresh — an ink forced earlier is dropped | free | anyone | `DONE mark Job_NNNN` |
| `./pe open <job>` | redraws the page from what is on disk | free | anyone | `DONE open Job_NNNN` |
| `./pe approve <job>` | records the round, moves every `_final.jpg` into `3_delivery/`, then uploads the job to Drive and deletes it here once the copy is proven | free | HUMAN ONLY | `delivered   N photo(s)`, then `archived    Job_NNNN · N file(s) checked identical on the remote` |

The approval's upload takes as long as the copy, so it runs in the background (`CLAUDE.md`, rule 5). The upload
itself is the delivery stage: `pipeline/3_delivery/CONTEXT.md`.

## Outputs

- `2_watermark/ROOM_NN_NNNN_final.jpg` — the photo the client gets.
- `2_watermark/watermark.md` — one row per photo: ink, contrast, glow, box, background. Nothing reads it back.
- `review.html`, `Open.command`, `gate.txt`; a `## Run` block in `job.md` per run.
- At approval: a round in `gate.md`, `3_delivery/` holding every `_final.jpg`, then the delivery.

## Human gate

The watermark page, `2_watermark/review.html`, asks one question: is the logo legible where it landed? It shows each
photo's top-left corner at true pixels (Z switches between the whole photo and true pixels) on a black, grey or white
mat (M; white is how the listing site shows it). The person marks a photo (X) and may force its ink: 1 automatic,
2 dark, 3 light, 4 adds a glow.
- **Re-mark N photos** (Re-mark marked photos while none is marked) writes `gate.txt` and runs
  `./pe mark <job> --rework` (free).
- **Re-mark all** runs `./pe mark <job> --rebrand` (free). **Save marks** only writes `gate.txt`.
- **Approve and archive** ends the stage: it runs `./pe approve <job>`, which uploads the whole job to Google Drive,
  verifies the copy file by file and deletes the local one, and closes the page. It is disabled while any photo is
  marked or has no mark, and its console has no Cancel, by design.
- Opened from disk: **Copy marks** → paste over `2_watermark/gate.txt`, then `./pe mark <job> --rework`;
  **Copy approve command**.

`gate.txt` here takes the same two forms as in the edit stage, plus options in the comment, applied to that run only:
```
redo BATHROOM_01_0001   # the logo disappears against the ceiling  ink=light
```
`ink=dark` or `ink=light` forces the ink; `glow=on` or `glow=off` forces the glow. Ink names the ink, not the background:
dark ink goes on a light wall.

## Tuning the mark

Only when the user asks: change a constant at the top of `pipeline/2_watermark/mark.py`, then `./pe mark <job> --rebrand`.

| Constant | Now | What it sets |
|---|---|---|
| `LOGO_HEIGHT_PCT` | `0.10` | the logo's height as a share of the photo's long edge (205 px on 2048 px) |
| `MARGIN_PCT` | `0.03` | the inset from the top and left edges |
| `OPACITY` | `0.85` | the logo's opacity |
| `MIN_CONTRAST` | `4.0` | below this contrast the glow comes on (pure black or white ink never falls below it) |
| `BUSY_STD` | `0.18` | the background spread that counts as busy and turns the glow on; measured — re-measure when the size changes |
| `GLOW_RADIUS_PCT`, `GLOW_OPACITY` | `0.35`, `0.45` | the glow's size and strength |
| `JPEG_QUALITY`, `JPEG_SUBSAMPLING` | `95`, `0` | the `_final.jpg` encoding |

New logo art: replace `_config/logos/logo-dark.png` and `_config/logos/logo-light.png` under the same names; the next
`./pe mark <job>` re-marks every photo, because each `_final` is then older than the logo.

## If it fails

| What you see | Cause | What to do |
|---|---|---|
| `error: no logo at _config/logos/…` or `… is fully transparent` | a logo file is missing or empty | tell the user; restore the file (`git status _config/logos/`) |
| `error: N photo(s) of Job_NNNN have no mark` (approve) | a `_final` is missing | `./pe mark <job>` (free), then the person approves |
| `error: gate.txt still marks N photo(s) to redo` (approve) | marks are pending | `./pe mark <job> --rework` (free), or the user deletes those lines |
| `error: gate.txt marks no photo to redo.` | `--rework` with nothing marked | nothing to do; tell the user |
| `error: gate.txt has N line(s) that are neither form` | a line is neither `redo NAME # …` nor `note NAME # …`; it stops `mark`, `approve` and `open` | show the user the line, ask what they meant, rewrite it, run again |
| `FAILED      <photo>: …` after the summary | one photo could not be marked (a truncated JPEG, too small) | report it; the other photos are marked |
| `error: Job_NNNN is at <stage>, not watermark` | wrong stage | follow the `next:` line |
| `!! NOT DELIVERED` after `DONE approve` | the approval stands, the upload failed | `pipeline/3_delivery/CONTEXT.md` → "If it fails" |

## Do not

- Never ask a prompt for a watermark: the logo is composited here because naming one makes fal.ai reject the request.
- Never put a third colour into the logo files without re-measuring `BUSY_STD` and the contrast on real photos.
- Never make this stage run photos in parallel: it is single-threaded on purpose (CPU work, readable output).
- Never decide anything from `watermark.md`; the page measures the photos afresh.
- Never approve on your own: at this stage approving also uploads the job and deletes it from this disk.
