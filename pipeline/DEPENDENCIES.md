# Dependencies — if you change X, also change Y, then verify with Z

The checks, all free: `./pe selftest` runs the whole pipeline on synthetic photos in a sandbox (about 15 s);
`./pe check` audits the prompt, the vocabulary and the jobs; `./_config/.venv/bin/python
pipeline/3_delivery/test_delivery.py` tests the upload against local folders (about 30 s; neither of the others runs it).
After any change, list what else names the thing you changed and read each hit:

```
grep -rn "<name>" pipeline CLAUDE.md OPERATOR.md _config/.env.example
```

## Jobs and folders

| If you change | Also change | Verify with |
|---|---|---|
| a stage folder name or `STAGES` in `pipeline/shared/paths.py` | nothing else may spell a stage folder: code uses `paths.STAGE_FOLDERS` and `paths.stage_dir()` | `./pe selftest` |
| code that creates a stage folder, or its `.not_reached` marker | only `jobs.scaffold()` makes a folder ahead of time (with the marker) and only `jobs.enter()` reaches one (removes it): a job's stage is its highest folder without the marker. "Has the job got this far" is `jobs.reached()`, never `is_dir()` | `./pe selftest` (steps 1, 16) |
| the job folder name `Job_NNNN_<slug>` | `jobs.JOB_RE`, `jobs.slug()`, `deliver._OWN_NAME`, `deliver._JOB_NUMBER` | `./pe selftest`, `test_delivery.py` |
| the depth `jobs/<job>/<stage>/` | `gate.launcher_body()`, which climbs four folders from `Open.command` to the project root | `./pe selftest`, then double-click an `Open.command` |
| a command a script prints or a page button runs | build it with `paths.cmd()`; the page server runs `paths.argv()` from the same verb and arguments | `./pe selftest` |
| the `**Delivery:**` line of `job.md` | `jobs.DELIVERY_RE`, `jobs.delivery_name()` — the only line of `job.md` a script reads | `./pe selftest` |
| the columns of `jobs/index.md` | `jobs.INDEX_HEAD`, `jobs.index_rows()`, `jobs.archived_row()`, `jobs.away()`, `deliver._check_index()`, `deliver._check_remote()` (Stage is the 4th cell, Where the 6th) | `./pe selftest`, `./pe check` |
| the next command `./pe status` names (`jobs.status()`) | the refusals of the stage scripts, so status never names a command that refuses | `./pe selftest` (step 2) |
| `jobs.LAST_V1_JOB` (28) | nothing; never lower it, or a number repeats one of v1's jobs | — |
| `jobs.RESULT_MARKERS` (`_edit`, `_final`) | `jobs.strip_result()`, `jobs.result_of()` (two names each), `jobs.drop_results()`, `rooms.RESULT_SUFFIX_RE`. A result not recognised is read as a source photo and sent to the paid API | `./pe selftest` |
| the photo name `ROOM_NN_NNNN` | `rooms.NAME_RE` (its only definition), `rooms.parse_name()`, `develop.assign_names()` | `./pe selftest` |
| `cli.py` verbs, or who may start one | `HUMAN ONLY` verbs must stay first-position verbs (`develop`, `approve`, `restore`), so the ask rules in `.claude/settings.json` match them; then `CLAUDE.md` → "Commands" | `./pe -h` |

## Files a person writes through a page

| If you change | Also change | Verify with |
|---|---|---|
| the `gate.txt` grammar (`gate.REDO`, `gate.NOTE`, `gate.OPTIONS`) | `gate.parse()`; the pages receive these words from `gate.frame()` and compose the file in `pipeline/shared/ui/ui.js` | `./pe selftest` (steps 10, 21) |
| an option's values (`ink=dark\|light`, `glow=on\|off`) | `mark.INKS`, the overrides in `pipeline/2_watermark/batch.py`, the page's tokens | `./pe selftest` (step 12) |
| `picks.txt` (`gate.PICKS_HEADER`, `gate.BRACKET`) | `gate.picks()`, `develop.read_picks()`, `cull.apply_picks()` | `./pe selftest` (steps 5, 21) |
| the columns of `rooms.md` (read by position) | `rooms.read_catalog()`, `rooms.write_catalog()`, the column positions handed to the page | `./pe selftest` (step 4) |
| what a `manual` row of `rooms.md` means | `rooms.Row.keeps_index` (it keeps its room index), `cull.py` (settled `manual` rows skip the model passes), and the page, which writes room, index and `manual` together | `./pe selftest` (step 4) |
| a round heading in `gate.md` (`## <stage> · round N · <stamp>`) or its decision words `redo` / `ok` | `gate.ROUND_HEAD_RE`, `gate.DECISION_RE`, `gate.rounds_so_far()`, `gate.repeats()`, `gate.passes()`: `gate.md` is read back for round numbers, repeats and the requests the edit page shows | `./pe selftest` |
| the stage label written into `gate.md` | it is one of `paths.STAGES`, never a folder name | `./pe selftest` |

## The edit stage

| If you change | Also change | Verify with |
|---|---|---|
| the `\| Uploaded source \|` row of `_log.md` | `enhance.SOURCE_URL_LABEL` and `retouch.SOURCE_URL_RE` together; if they disagree every retouch silently uploads the source photo again | `./pe selftest` (step 10 prints `reused from the log`) |
| a retouch block's heading or row labels | `retouch.HEADING`, `retouch.ROW_INSTRUCTION` and the other `ROW_` names, `retouch.history()` — the edit page draws the requests from them | `./pe selftest` |
| the order of the retouch images (the edit first, the source photo second) | never swap it: `RETOUCH_PROMPT.md` calls them image 1 and image 2 | `./pe selftest` |
| a prompt's marker line | `enhance.PROMPT_END_MARKER` or `retouch.PROMPT_END_MARKER`; the two differ on purpose and match only at the start of a line | `enhance.py --check`, `./pe selftest` |
| what `--rework` does to the replaced edit | it shelves it (`jobs.shelve_result()`) and never deletes it or the `_log.md`; `./pe approve` deletes the shelved ones (`jobs.drop_shelved()`) | `./pe selftest` (steps 10, 11) |
| a constant in `pipeline/shared/fal.py` | it applies to the edit, the retouch and the selection model calls alike | one paid photo, with the user |
| `fal.download()` | keep its `.part` file and `os.replace`: a retouch overwrites its own input | `./pe selftest` |
| any call to fal.ai | only `pipeline/shared/fal.py` imports `fal_client`; the fakes and the sandbox refusal depend on it | `grep -rn fal_client pipeline` |
| the threading of `pipeline/1_edit/batch.py` (`WORKERS`) | none; the watermark's `batch.py` stays single-threaded on purpose | `./pe selftest` |

## The selection stage

| If you change | Also change | Verify with |
|---|---|---|
| `RULES.md`: an indented `key: value` line, the priority table, a typology row, a marker | `cull.load_rules()` (`cull.SETTING_RE`, `cull.TABLE_ROW_RE`, `cull.PROMPT_START`, `cull.PROMPT_END`); its regexes read the whole file, notes included | `./pe selftest` |
| `ROOMS.md`: a vocabulary row, a property code, a marker | `rooms.load()`, `rooms.PROMPT_MARKERS`, `rooms.PROMPT_END`, `rooms.CODE_ROW_RE`; every 3-cell row whose first cell is an uppercase code is vocabulary, anywhere in the file | `./_config/.venv/bin/python pipeline/0_selection/rooms.py`, `./pe check` |
| a room code | it becomes a file name: uppercase and `_`, no digit (`rooms.SLUG_RE`); `UNIDENTIFIED` (`rooms.UNKNOWN`) must exist; jobs already developed keep their names | `rooms.py` |
| a key of the vision model's JSON answers (`room`, `why`, `corrected`, `strangers`, `seen`, `rooms`, `not_this_room`) | the prompts in `ROOMS.md` and `RULES.md`, and the parsers in `vision.py` | `./pe selftest` (fake answers go through the real parsers), then one paid check with the user |
| how unlabelled photos are named (`vision.classify()`) | keep one photograph per call; never batch them | `./pe selftest` |
| `cull.py --page-only` | it must imply `--no-classify`: what `./pe open` and `Open.command` run never calls a model | `./pe selftest` |
| `ingest.VERTICAL_TOLERANCE_DEG` | every geometry threshold in `RULES.md` was measured with it | re-measure on a real delivery, with the owner |
| `vision.CLASSIFY_TEMPERATURE` (0.0) | nothing; naming and splitting need repeatable answers | one paid check with the user |
| code that compares file names or room words | file names through `rooms.fold_name()` (accents composed, case folded: macOS stores them decomposed), room words through `rooms.fold()` (accents stripped); fal.ai gets ASCII file names (`vision.ascii_name()`) | `./pe selftest` (its delivery holds an accented name) |

## The pages and their server

| If you change | Also change | Verify with |
|---|---|---|
| `serve.enabled()` | keep its tty check and the `PHOTO_ENHANCER_CHILD` guard (`serve.CHILD_ENV`); every `serve.Action` that re-runs its own stage passes `--no-serve` | `./pe selftest` |
| `serve.hand_over()` (opens `Open.command` in Terminal when a stage cannot serve) | it never serves here and never waits; it stays off under `--no-serve` (a button re-running its own stage) and under `PE_FAKE` (the self-test must open no window); only `cull.serve_gate()` and the edit's `batch.serve_gate()` call it | `./pe selftest` (step 8) |
| `./pe develop --then-edit` (the selection page's Confirm button) | it spawns the edit without `--no-serve`, so the edit page is handed over; the button's `danger` line says it is paid | `./pe selftest` (step 8) |
| a page button (a `serve.Action` in `cull.py` or a `batch.py`) | its page wording beside it (the counted labels such as "Redo N photos" live in that stage's `review.py`, the selection page's in `cull.py`), and the docs that name it: `CLAUDE.md`, the stage's `CONTEXT.md`, `OPERATOR.md` | open the page served |
| the files a page leaves beside it (`review.html`, `Open.command`, `gate.txt`) | `deliver.PRUNE_STAGE_FILES`, and the files both `batch.py` delete at approval | `test_delivery.py`, `./pe selftest` |

## Delivery

| If you change | Also change | Verify with |
|---|---|---|
| an rclone call of the upload, restore or check | it goes through `pipeline/shared/drive.py`, whose `drive.SUBCOMMANDS` and `drive.FLAGS` are the allow-list; never add `move`, `sync`, `link`, a filter or `--size-only`. (`fetch.py` downloads a delivery from a `remote:path` with its own `rclone copy`) | `test_delivery.py` |
| what `deliver.prune()` removes | only what is regenerated on demand, and never inside `0_selection/source/` except `.DS_Store` | `test_delivery.py` |
| `deliver.upload_and_verify()` or `deliver.discard_local()` | both witnesses — rclone's check and the remote's checksum listing — must agree before anything is deleted | `test_delivery.py` |
| the names `FAL_KEY` or `DRIVE_REMOTE` | `_config/.env.example`, `fal.ready()`, `deliver.configured()`, `drive.remote_root()` | `./pe check`, `./pe selftest` |

## The watermark

| If you change | Also change | Verify with |
|---|---|---|
| `LOGO_HEIGHT_PCT` or `MARGIN_PCT` in `mark.py` | re-measure `BUSY_STD`: the glow rate follows the size of the patch measured | `./pe mark <job> --rebrand`, with the user |
| the logo art | same names (`mark.LOGO_DARK_INK`, `mark.LOGO_LIGHT_INK`), one ink each; a third colour needs the contrast re-measured | `./pe selftest` |
| how a photo is chosen for re-marking (`needs_mark()` in `pipeline/2_watermark/batch.py`) | a newer logo file must re-mark every photo | `./pe selftest` (step 12) |

## Records and the environment

| If you change | Also change | Verify with |
|---|---|---|
| code that reads a log | no script decides anything from a log, except `gate.md` (rounds, repeats, the page) and `_log.md` (the source photo's URL, the retouch history) | — |
| `_config/requirements.txt` | rebuild the venv: `./_config/.venv/bin/pip install -r _config/requirements.txt` | `./pe selftest` |
| a doc that names a path, flag, file or function | it must exist | `./pe -h`, `./pe <verb> -h`, `ls` |
