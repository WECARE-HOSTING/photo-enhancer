# Edit — `pipeline/1_edit/`

## Purpose

Send every source photo of a job to fal.ai with one fixed prompt, then — after the person's review — retouch the photos
they mark, each from their own sentence. The only stage that spends real money.

## Inputs

This job:
- `jobs/<job>/1_edit/ROOM_NN_NNNN.jpg` — the source photos, built by `./pe develop`;
- `1_edit/gate.txt` — the marks, written by the page.

Every job:
- `pipeline/1_edit/ENHANCE_PROMPT.md` — the edit prompt, the same text for every photo, re-read for every photo.
- `pipeline/1_edit/RETOUCH_PROMPT.md` — the four sentences sent before the person's sentence in a retouch.
- `pipeline/shared/fal.py` — `DEFAULT_MODEL` (`openai/gpt-image-2/edit`), `QUALITY` (`medium`), `TARGET_LONG_EDGE`
  (2048), `NUM_IMAGES` (1), the timeouts; `WORKERS` (4 photos at a time) is in `pipeline/1_edit/batch.py`.
  Change them only when the user asks, and put them back after tuning.
- `FAL_KEY` in `_config/.env`.

How to change either prompt: `pipeline/1_edit/PROMPT_GUIDE.md`.

## Commands

| Command | What it does | Cost | Who may start it | It worked when you see |
|---|---|---|---|---|
| `./pe edit <job>` | edits every source photo that has no `_edit.jpg`, then writes the page | PAID, per photo | the user asked, for that job | `=== Job_NNNN: N ok · 0 failed …` and `DONE edit Job_NNNN` |
| `./pe edit <job> --rework` | retouches the photos `gate.txt` marks `redo`, each from its sentence | PAID, per marked photo | the user asked, for that job | `retouch     N photo(s) back` … `DONE edit Job_NNNN` |
| `./pe edit <job> --redo` | edits every photo again from its source, replacing each `_edit` | PAID, per photo | the user asked, for that job | `DONE edit Job_NNNN` |
| `./pe open <job>` | redraws the page from what is on disk; sends nothing | free | anyone | `DONE open Job_NNNN` |
| `./pe approve <job>` | records the round in `gate.md`, deletes the page files and the shelved edits, creates `2_watermark/` | free | HUMAN ONLY | `approved    Job_NNNN · N photo(s)` and `next: ./pe mark <job>` |
| `./_config/.venv/bin/python pipeline/1_edit/enhance.py --check` | audits `ENHANCE_PROMPT.md`: fingerprint, length, marker, objects told both to go and to stay | free | anyone | `prompt      #xxxxxxxx` and `marker      present` |

`./pe edit` takes 1–2 minutes a photo, four at a time, so it runs in the background (`CLAUDE.md`, rule 5). A photo that
already has an `_edit.jpg` is skipped, so `./pe edit <job>` after a partial failure retries only the failed photos.

## Outputs

In `1_edit/`, beside each source photo:
- `ROOM_NN_NNNN_edit.jpg` — the current edit, about 2048 px on the long edge.
- `ROOM_NN_NNNN_log.md` — what was sent and what came back: model, prompt fingerprint `#xxxxxxxx` and full text,
  the fal.ai URL of the uploaded source photo (`| Uploaded source |`); each retouch appends a `## Retouch N` block.
- `ROOM_NN_NNNN_edit_rN.jpg` — the edits a retouch replaced, kept to go back to; `./pe approve` deletes them.
- `review.html`, `Open.command`, and `gate.txt` (created with instructions in it).
- A `## Run` block in `job.md` per run; at approval, a round in `gate.md` and the new `2_watermark/`.

## Human gate

The edit page, `1_edit/review.html`: each photo before and after. The person flips in place between A (the source
photo, labelled Original), B (the current edit) and C (the edit a retouch replaced) — side by side hides a 3° lean or
an invented chair — and for a wrong photo presses X and writes what to change. That sentence is the whole retouch prompt; it may ask for what
`ENHANCE_PROMPT.md` forbids. A retouched photo shows the three panes and every sentence asked of it. A photo with no
`_edit` shows an empty pane, cannot be marked, and the page names `./pe edit <job>`, which retries it.
- **Redo N photos** (Redo marked photos while none is marked) writes `gate.txt` and runs `./pe edit <job> --rework`,
  after a dialog that lists each photo with its sentence and says fal.ai bills them. A mark without a sentence does not
  run; a sentence without a mark is kept as a `note`.
- **Approve edits** ends the stage: it runs `./pe approve <job>` and closes the page; it is disabled while any photo is
  marked or has no edit, and its console has no Cancel, by design. **Save marks** only writes `gate.txt`.
- Opened from disk: **Copy marks** → paste over `1_edit/gate.txt`, then run the command; **Copy approve command**.
  A page from an earlier round refuses to save and asks for a reload.

`gate.txt` holds one line per photo; any other line is an error:
```
redo LIVING_01_0002   # the lamp on the side table vanished — put it back, lit
note KITCHEN_01_0001  # the counter came out brighter than I wanted, but it passes
```
`redo` sends the photo to the retouch; `note` keeps it and records the sentence in `gate.md`. The name may be the stem,
the file name or the `_edit.jpg` name. Lines starting with `#` are ignored.

When the user reports one wrong photo, that is a request to retouch it. Find its stem by listing `1_edit/` with `ls`;
if more than one stem fits their description, ask which. Add `redo <STEM>  # <what they asked for>` to `gate.txt`,
keeping the lines already there; tell the user it is a paid retouch of N photo(s), and run `./pe edit <job> --rework`
when they confirm. If the job is past edit, tell the user: going back a stage is theirs to decide.

### The retouch

- It sends two images: image 1 is the current `_edit.jpg` — the one the person judged — and image 2 the source photo,
  reference only. The source photo's fal.ai URL is read from the `_log.md` and re-used; the photo is uploaded again only
  if that URL no longer answers. Then `RETOUCH_PROMPT.md`'s frame plus the sentence. `ENHANCE_PROMPT.md` is not sent.
- It keeps the edit's size and proportion and asks for one image, so it cannot widen the frame.
- It shelves the edit it replaces as `_edit_r1.jpg`, `_edit_r2.jpg` … and deletes nothing: the `_edit.jpg` is its input
  and the `_log.md` holds the source photo's URL. The person can undo a retouch by renaming a shelved file back, with no
  paid run; you never rename it.
- A photo marked `redo` a second time prints `note … had already come back before`: the cause is `ENHANCE_PROMPT.md`;
  follow `PROMPT_GUIDE.md` → "Same failure twice".

## If it fails

| What you see | Cause | What to do |
|---|---|---|
| `all N failed with the same error (…) — this is not a photo problem` | the key, the fal.ai quota or an outage | stop; report that line; never re-run |
| `FAILED      FAL_KEY is not set` | no key in `_config/.env` | stop; tell the user; never create the file |
| `N photo(s) failed — run again to retry just those` | some photos failed | report it; run `./pe edit <job>` again only when the user says so |
| `error: N photo(s) marked with no comment` | a `redo` line has no sentence | ask the user what to change on each; write it after `#`; run again |
| `error: gate.txt has only `note` lines` | nothing is marked `redo` | nothing was sent or recorded; ask the user |
| `error: gate.txt has N line(s) that are neither form` | a line is neither `redo NAME # …` nor `note NAME # …`; it stops `edit`, `approve` and `open` | show the user the line, ask redo or note, rewrite it, run again |
| `error: gate.txt was saved as Rich Text` | TextEdit saved RTF | the user chooses Format → Make Plain Text, saves, runs again |
| `error: …gate.txt names no photo of this job` | `--rework` with no marks | the person marks on the page |
| `error: N photo(s) of Job_NNNN have no result` (approve) | a photo has no edit | `./pe edit <job>` (paid), when the user agrees |
| `error: gate.txt still marks N photo(s) to redo` (approve) | marks are pending | ask the user: retouch them, or delete those lines |
| `error: Job_NNNN is at <stage>, not edit` | wrong stage | follow the `next:` line |
| an error naming `content_policy_violation` | the prompt or sentence names a watermark or similar | remove that wording; it was not billed |

## Do not

- Never start `./pe edit` in any form unless the user asked for that step on that job: every photo is billed.
- Never swap the retouch images: the edit first, the source photo second — `RETOUCH_PROMPT.md` calls them image 1 and image 2.
- Never delete an `_edit.jpg`, an `_edit_rN.jpg` or a `_log.md` by hand.
- Never use `--redo` to fix one photo: it edits every photo again.
- Never mention a watermark in a prompt or a retouch sentence: fal.ai rejects the request.
- Never open, compare or grade the edits, and never approve on your own.
- Never change the `fal.py` constants or `WORKERS` unless the user asks.
