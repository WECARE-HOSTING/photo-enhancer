# Delivery — `pipeline/3_delivery/`

## Purpose

Put an approved job on Google Drive whole, prove the copy identical, and only then delete the job from this disk; and,
when a person asks, bring an archived job back.

## Inputs

This job:
- `jobs/<job>/` at the delivery stage: `3_delivery/` holds every `_final.jpg`. `./pe approve` at watermark puts it there.

Every job:
- `DRIVE_REMOTE=pe-drive:` in `_config/.env` — the rclone remote whose root is the delivery folder on Drive (folder id
  `1X2-jGl9W5tzfke68eVIv8imVMxPkQoU6`). Left empty, an approved job stays here, at delivery.
- `rclone` on the PATH, with its `[pe-drive]` section in `~/.config/rclone/rclone.conf`, set up once by a person
  (`OPERATOR.md` → "Once, on a new machine").
- `pipeline/shared/drive.py` — every rclone call the upload, the restore and `./pe check` make; it refuses `move`,
  `sync`, `link`, filter flags and `--size-only`.
- `pe-drive:_legacy_v1/` holds the first version's data (jobs 1–28 and their deliveries) as it was archived; `./pe`
  neither reads nor writes it, and job numbers continue from 29.

## Commands

| Command | What it does | Cost | Who may start it | It worked when you see |
|---|---|---|---|---|
| `./pe approve <job>` at watermark | the approval, then the delivery below | free | HUMAN ONLY | `archived    Job_NNNN · N file(s) checked identical on the remote: <link>` |
| `./pe upload <job>` | the delivery of a job that is at delivery; safe to repeat | free | anyone | `archived    Job_NNNN …` and `DONE upload Job_NNNN` |
| `./pe restore <job>` | downloads an archived job from Drive, checks it, puts it back at watermark; the Drive copy stays | free | HUMAN ONLY | `restored    Job_NNNN · N file(s)` and `next: ./pe approve <job>` |
| `./pe check` | audits that change nothing: the prompt, the vocabulary, every job against its stage, `jobs/index.md`, leftovers in `jobs/.incoming/` and `jobs/.trash/`, the remote | free | anyone | `all clear` |

The delivery, in order: delete locally what is regenerated on demand (`0_selection/proxies/`, each stage's
`review.html`, `Open.command` and `gate.txt`, `*.part`, `.DS_Store`, `__pycache__`); copy the job to
`pe-drive:<job folder name>`; compare it twice — `rclone check`, and the remote's own checksum listing against checksums
computed here; only when both agree on every file, write the job's archived row in `jobs/index.md` (with the Drive
folder's link) and delete the job through `jobs/.trash/`. `./pe upload` and `./pe restore` take as long as the copy,
so they run in the background (`CLAUDE.md`, rule 5).

## Outputs

- On Drive: `pe-drive:Job_NNNN_<slug>/` — the whole job: camera originals, source photos, edits, logs, finals,
  `job.md`, `gate.md`.
- In `jobs/index.md` the job's Stage becomes `archived` and Where the Drive link; `./pe status` keeps listing it.
- The job folder is gone from this disk.
- `./pe restore`: `jobs/Job_NNNN_<slug>/` again, the finals moved back to `2_watermark/`, a `## Restored` block in
  `job.md`; then `./pe approve <job>` delivers it anew, after the person checks the page.

## Human gate

None of its own: the gate is **Approve and archive** on the watermark page (`pipeline/2_watermark/CONTEXT.md`).
`./pe restore` is a person's decision: it un-finishes a job they called finished.

## If it fails

A failed delivery never deletes anything but the regenerated files listed above. The job stays here, approved, at
delivery, and the command prints `!! NOT DELIVERED` with one `!!` line per reason and `When that is fixed: ./pe upload
<job>`. After `./pe approve` the command still ends `DONE approve`: the approval stands.

| What you see after `!!` | Cause | What to do |
|---|---|---|
| `DRIVE_REMOTE is not set` | no remote configured | tell the user to add `DRIVE_REMOTE=pe-drive:` to `_config/.env`; then `./pe upload <job>` |
| `rclone is not installed` | rclone missing | tell the user: `brew install rclone`, then the setup in `OPERATOR.md` |
| `could not list pe-drive:` with `token` or `oauth` in it | the Google login expired | tell the user to run `rclone config reconnect pe-drive:` in Terminal (a browser opens); then `./pe upload <job>` |
| `rclone copy exited N`, `files differ`, `files are missing`, `not in the remote's own listing` | the copy is incomplete (network, Drive) | run `./pe upload <job>` once more; if the same reasons return, stop and report them |
| `the remote already holds N folders named …` or `job number N is already on the remote as …` | that name or number is already on Drive | stop and report; a person resolves it on Drive |
| `the remote has … free and the job takes …` | Drive is full | stop and report |
| `the job changed while it was being uploaded` | something wrote into the job | `./pe upload <job>` again |
| `is on the remote, checked identical` … `but the copy on this disk was not deleted` | the delete was refused after a good copy | run the command that line names (`./pe upload <job>` or `./pe check`) |
| `./pe check`: `FAIL jobs/.trash/<job>.unconfirmed-…` | a delete interrupted before its last check | report it; a person compares it with Drive; never delete it |
| `./pe check`: `FAIL jobs/.trash/<job>.verified-…` | confirmed on Drive, only the delete failed | report it; the next upload removes it |
| `./pe check`: `FAIL jobs/.incoming/…` or `… .partial/ — an interrupted …` | an unfinished fetch, develop, approval or restore | report the line: it names the command that finishes it |
| `./pe check`: `index.md has Job_NNNN at <stage> … and there is no such folder` | a job folder was moved or deleted by hand | report it; ask the user |
| `./pe check`: `FAIL jobs/<name> — not a job folder, and not the index` | something `./pe fetch` did not create | report it; ask the user; never move or delete it |
| `NOT RESTORED` or `error: Job_NNNN is not on the remote` | the download failed, or no such job on Drive | report the lines; `./pe restore <job>` resumes a partial download when the user asks |
| `error: Job_NNNN is on this disk` (restore) | it is not archived | follow the `next:` line |

## Do not

- Never delete, move or rename a job folder, or anything in `jobs/.trash/` or `jobs/.incoming/`: the job folder holds the
  camera originals, and only a verified upload removes it.
- Never run `rclone` yourself against `pe-drive:`. The code never uses `move`, `sync`, `link` (it makes the folder
  public), `--size-only` or a filter flag (a filter on the copy and not on the check deletes unverified files).
- Never point `DRIVE_REMOTE` at a Google Drive for Desktop folder: a check against it proves only the copy on this Mac.
- Never run `./pe restore` unless the user asks.
