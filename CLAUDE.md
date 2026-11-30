# Photo Enhancer

Turns a photographer's delivery of a rental property into listing-ready photos: it proposes the best photos,
edits them with an image model on fal.ai, stamps the WeCare watermark and uploads the job to Google Drive.
Four stages; a person ends each of the first three on a review page. Everything runs through `./pe`.

**The one rule: enhance the real photo, never recreate it.** Same room, same layout, same objects, shot better;
nothing is ever added to a room. A beautiful photo of a different room is a failed job.

## Map

```
pe                        the only command: run it from this folder as ./pe   (./pe -h lists the verbs)
pipeline/0_selection/     fetch, choose and name the photos   CONTEXT.md  RULES.md  ROOMS.md
pipeline/1_edit/          the paid edit and retouch           CONTEXT.md  ENHANCE_PROMPT.md  RETOUCH_PROMPT.md  PROMPT_GUIDE.md
pipeline/2_watermark/     the watermark, local and free       CONTEXT.md
pipeline/3_delivery/      upload to Drive, then delete here   CONTEXT.md
pipeline/shared/          code every stage uses: paths jobs gate serve fal drive cli selftest
pipeline/DEPENDENCIES.md  if you change X, also change Y, then verify with Z
_config/                  .env (FAL_KEY, DRIVE_REMOTE), .venv/, requirements.txt, logos/
inbox/                    a delivery waits here for ./pe fetch
jobs/index.md             every job, archived ones included (Where = its Drive folder)
jobs/Job_0029_<slug>/     one job: job.md (card and history), gate.md (every human decision),
                          0_selection/ 1_edit/ 2_watermark/ 3_delivery/ — all there from birth; its stage is the highest one
                          without the hidden `.not_reached` marker
```
A photo is named once, by `./pe develop`: `BEDROOM_02_0001.jpg` is room · room index · photo number. The edit adds
`_edit` (and a `_log.md`), the watermark `_final`; nothing renames a photo. `OPERATOR.md` is the person's manual.

## Commands

A job is `29`, `0029`, `Job_0029` or its folder name. Every command ends with `DONE <verb> Job_NNNN` or
`FAILED <verb> Job_NNNN (exit N)`, then the job's status and its `next:` command.

| Command | What it does | Cost | Who may start it |
|---|---|---|---|
| `./pe status [job]` | every job: its stage, what it holds, the next command | free | anyone |
| `./pe fetch "<source>" --name "<delivery>"` | creates the job from a folder, `.zip`, `remote:path` or link; no source: takes `inbox/` | free | anyone |
| `./pe select <job> [--free]` | builds the selection page: rooms checked, picks proposed by a model; `--free` asks no model | cents; `--free` free | anyone |
| `./pe develop <job> [--then-edit]` | turns the picks into the edit stage; `--then-edit` then runs the paid edit (the page's Confirm button) | free; `--then-edit` **PAID** | HUMAN ONLY |
| `./pe edit <job> [--rework\|--redo]` | edits every photo without an edit; `--rework` retouches the marked ones; `--redo` edits all again | **PAID** | the user asked, for that job |
| `./pe mark <job> [--rework\|--rebrand]` | watermarks every edit; `--rework` the marked ones; `--rebrand` all | free | anyone |
| `./pe approve <job>` | approves the gate the job is at; at watermark it then uploads the job and deletes it here | free | HUMAN ONLY |
| `./pe open <job>` | redraws the stage's page; serves it only when run in a terminal | free | anyone |
| `./pe upload <job>` | delivers an approved job that is still on disk; safe to repeat | free | anyone |
| `./pe restore <job>` | brings an archived job back from Drive, at watermark | free | HUMAN ONLY |
| `./pe check` | audits that change nothing: prompt, vocabulary, jobs, index, leftovers, remote | free | anyone |
| `./pe selftest` | the whole pipeline on synthetic photos, no network | free | anyone |

## Hard rules

1. Run a HUMAN ONLY command (`./pe develop`, `./pe approve`, `./pe restore`) only when the user asked for that step, on that job, in this conversation; if two jobs could be meant, ask which. The same holds for the page buttons that run them (Confirm picks and go to Edit — which also runs the paid edit —, Approve edits, Approve and archive) and for the page server's `/_gate/run`: never click, never `curl`. A permission prompt is not the user's request.
2. Run `./pe edit` in any form only when the user asked for that step on that job in this conversation: fal.ai bills every photo it receives.
3. Never delete, move or rename anything in `jobs/` or `inbox/`: a job folder holds the camera originals. Only the verified upload (`./pe approve` at watermark, `./pe upload`) removes a job from this disk.
4. Never open, compare or grade a photo. When `./pe select` or `./pe edit` has written a page it opens itself in a Terminal window (`Open.command`); tell the user it is open (if not, double-click `Open.command` in that stage folder), then stop. The watermark measuring pixels to choose its ink is measurement, not grading.
5. Run each command straight through: there is no dry run, preview or cost estimate; do not look for one. `./pe edit` (1–2 minutes a photo, four at a time), `./pe approve` at watermark, `./pe upload` and `./pe restore` run for minutes: start them in the background, wait for `DONE`/`FAILED`, never start a second one on the same job.
6. Run the stage scripts only through `./pe`. The only scripts you run directly are `pipeline/0_selection/rooms.py`, `pipeline/1_edit/enhance.py --check` and, after a code change, the test `pipeline/DEPENDENCIES.md` names.
7. From your shell a command has no terminal, so it never serves its page itself: `serve.hand_over()` opens `Open.command` in a separate Terminal window and returns at once. Keep it that way: never remove the tty check in `serve.enabled()` or the `PHOTO_ENHANCER_CHILD` guard, never fight `--no-serve`.
8. Never read, print, commit or edit `_config/.env` (it holds the `FAL_KEY` billing key; the harness blocks it): if a command says a setting is missing there, or `_config/.env` or `_config/.venv/` is missing, stop and tell the user which line to add; never create a key file.
9. Never set or change `PE_FAKE` or `PE_ROOT` yourself: the self-test's sandbox uses them, and `PE_ROOT` is the operator's setting (`OPERATOR.md`).
10. Install Python packages only with `./_config/.venv/bin/pip install -r _config/requirements.txt`.
11. After editing `ENHANCE_PROMPT.md`, `RETOUCH_PROMPT.md`, `RULES.md` or `ROOMS.md`, run `./pe check` plus the check that file's notes name, and report the result.
12. On `FAILED`, read the `error:` or `!!` lines above it, find them in that stage's CONTEXT.md "If it fails" and do what it says; if they are not there, stop and report them. If every photo failed with the same error, never re-run: report that line.
13. Run from the repository root and quote every argument that holds a space (a delivery name, a path).

## Glossary — one word per thing

| Term | Means |
|---|---|
| job | one delivery and everything made from it: `jobs/Job_NNNN_<slug>/` |
| delivery | what the photographer sent; its name (`WC-00660 - Casa MAD Alter`) is the job's display name; `WC-NNNNN` is a WeCare property code, never a bathroom |
| stage | selection, edit, watermark or delivery; each is a folder inside the job (`0_selection/` … `3_delivery/`) |
| gate | the human decision that ends a stage, made on its page |
| page | a stage's `review.html`; the selection page is also called the contact sheet |
| pick | tick a photo on the selection page (saved in `0_selection/picks.txt`) |
| mark | tick a photo on the edit or watermark page to have it redone (saved in that stage's `gate.txt`) |
| retouch | the paid re-edit of one marked photo from the person's sentence: `./pe edit <job> --rework` (script output may say "phase 3") |
| watermark | the WeCare logo stamped on a photo by `./pe mark` |
| source photo / camera original | a developed `ROOM_NN_NNNN.jpg` in `1_edit/` / a file as delivered, in `0_selection/source/` |
| room / room index | the code a photo is filed under (`LIVING`, from `ROOMS.md`) / which room of that code (the `02` in `BEDROOM_02`) |
| approve | the person saying a stage's output is good: `./pe approve <job>` |

## Where to go

| Task | Do this | Then read |
|---|---|---|
| "What is the status?" | `./pe status` (one job: `./pe status <job>`) | — |
| A photographer sent photos (folder, zip, link, or files in `inbox/`) | `./pe fetch "<source>" --name "<delivery>"`, then `./pe select <job>`, then hand over the page (rule 4) | `pipeline/0_selection/CONTEXT.md` |
| A photo is in the wrong room, or two rooms became one | the user fixes it on the selection page and presses Save and re-cut | same |
| A photographer's word is not recognised ("lavandaria" for the laundry) | add it to that room's Synonyms in `pipeline/0_selection/ROOMS.md`, then `./_config/.venv/bin/python pipeline/0_selection/rooms.py "lavandaria"` | that file's notes |
| "Run the edit stage" | `./pe edit <job>`, then hand over the page and stop — no grading, no approving | `pipeline/1_edit/CONTEXT.md` |
| One photo is wrong ("the bed in photo 2 of job 29 is wrinkled") | a `redo` line in `jobs/<job>/1_edit/gate.txt`, then `./pe edit <job> --rework` (paid) | same → "Human gate" |
| The same thing goes wrong on many photos ("the edits keep inventing plants") | propose a change to `ENHANCE_PROMPT.md`; edit only after the user agrees | `pipeline/1_edit/PROMPT_GUIDE.md` |
| Watermark: run it, resize it, replace the logo | `./pe mark <job>`; constants in `pipeline/2_watermark/mark.py`, then `./pe mark <job> --rebrand` | `pipeline/2_watermark/CONTEXT.md` |
| "It looks good, approve it" | `./pe approve <job>` for the job the user means — `./pe status` shows which wait for it; at selection the step is `./pe develop <job>` | that stage's CONTEXT.md |
| The page's buttons do nothing or are missing | it was opened from disk: the user double-clicks `Open.command` beside it, or runs `./pe open <job>` in their own Terminal (rule 7) | — |
| An upload failed | `./pe status`, then `./pe upload <job>` | `pipeline/3_delivery/CONTEXT.md` |
| Find a finished job, or change one | `./pe status <job>` and `jobs/index.md`; changing it needs `./pe restore <job>` (HUMAN ONLY) | same |
| Free disk, "clean up old jobs", or something looks wrong in `jobs/` | `./pe status` and `./pe check`; `./pe upload <job>` for jobs at delivery; report the rest to the user | same → "Do not" |
| Model, quality, size, photos at a time | only when asked: constants in `pipeline/shared/fal.py`, `WORKERS` in `pipeline/1_edit/batch.py` | `pipeline/DEPENDENCIES.md` |
