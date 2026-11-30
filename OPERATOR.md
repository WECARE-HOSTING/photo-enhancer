# Photo Enhancer — operator's manual

For the person who runs the pipeline. Read it once; after that, "A job, start to finish" is all you need.

**What it does.** A photographer sends everything they shot of a property. The pipeline proposes the best photos and
names each one by its room — you pick. It edits each pick with an AI image model on fal.ai — you check every edit. It
stamps the WeCare logo — you check the corner. Then it uploads the whole job to Google Drive and clears it from this Mac.

**The one rule:** it enhances the real photo; it never recreates it. Same room, same furniture, same layout,
photographed better. A beautiful photo of a different room misleads whoever rents or buys — which is why you look at
every photo before anything leaves.

## Once, on a new machine

1. The Python environment: `python3 -m venv _config/.venv`, then `./_config/.venv/bin/pip install -r _config/requirements.txt`.
2. `cp _config/.env.example _config/.env`, then fill in `FAL_KEY=` (from https://fal.ai/dashboard/keys — a billing
   credential: never share it, never commit it) and `DRIVE_REMOTE=pe-drive:`.
3. rclone, for the upload: `brew install rclone` (on Linux: https://rclone.org/install/), then
   `rclone config create pe-drive drive scope=drive root_folder_id=1X2-jGl9W5tzfke68eVIv8imVMxPkQoU6`
   (a browser opens: sign in with the account that owns the Drive folder). With your own Google client:
   `rclone config update pe-drive client_id=<id> client_secret=<secret>`, then `rclone config reconnect pe-drive:`.
   On another machine: copy the `[pe-drive]` section of `~/.config/rclone/rclone.conf`, or run
   `rclone config reconnect pe-drive:` there.
4. `./pe selftest` must end with `all green`. It costs nothing and touches no real job.

Every command runs in Terminal, in the project folder: `cd` into it, then `./pe …`; `./pe -h` lists them all.
The pages are served on this machine only; `PE_HOST` and `PE_PORT` set another address and port when you need one.
On a server, keep the default address, set `PE_PORT=8765` and reach the page from your Mac with
`ssh -L 8765:127.0.0.1:8765 <server>`, then open the URL the command prints. `PE_ROOT=/some/volume` keeps
`jobs/` and `inbox/` on another disk; set it in the shell profile so every `./pe` run sees the same value.

## A job, start to finish

1. **Fetch** (free). Put the photographer's folders or zips in `inbox/` and run
   `./pe fetch --name "WC-00660 - Casa MAD Alter"` — or name the source: a folder, a `.zip`, a share link or a
   `remote:path`, as in `./pe fetch ~/Downloads/Casa.zip --name "WC-00660 - Casa MAD Alter"`. If you know how many
   photos were sent, add `--expect 120`: a short delivery is then caught before any work. The job gets a number, e.g. 29.
2. **Select** (cents). `./pe select 29` opens the selection page. Tick the photos for the listing (P); the model
   pre-ticks some, with its reason — a suggestion only. Check the room under each photo: it becomes the file name the
   client receives. Wrong room: change it (R) and press **Save and re-cut** (free). Two bedrooms merged into one: use
   `+ new BEDROOM` on a photo of the second. When the picks are right: **Confirm picks and go to Edit** — it names
   the picks, moves the job to the edit stage and starts the paid edit at once; the edit page opens when it is done.
3. **Edit** (paid — the only step that costs real money; fal.ai bills every photo by quality and size, see your fal.ai
   dashboard). It started from the selection page's Confirm button (from Terminal: `./pe develop 29 --then-edit`, or
   `./pe edit 29` for a job already at edit), and takes 1–2 minutes a photo, four at a time. On the edit page, flip A / B (original / edit)
   on every photo: side by side hides a 3° lean or an invented chair; the flip does not. For a bad photo press X and
   write what to change, in your own words — that sentence is the whole instruction, and it may ask for what the
   standard edit never does. **Redo N photos** sends them (paid; the dialog lists each one first). A retouched photo
   shows three panes — A original, C previous edit, B new — and your sentence. When all is right: **Approve edits**.
4. **Watermark** (free). `./pe mark 29`. The page shows each top-left corner at true pixels: is the logo legible where
   it landed? If not, press X, force the ink with 1–4, then **Re-mark N photos**; **Re-mark all** redraws every
   photo. When all is right: **Approve and archive** — the job goes to Drive, is checked file by file, and only then is
   deleted from this Mac. The `_final.jpg` files are what the client gets.

**Save picks**, **Save rooms** and **Save marks** only save. Confirm picks and go to Edit and the two Approve buttons
close the page and cannot be cancelled once confirmed.

Each command opens its page in the browser and waits until you press Ctrl-C in Terminal; closing the tab loses nothing.
Run where there is no Terminal (by Claude, or by the Confirm button) the selection and edit pages open themselves in a
new Terminal window through `Open.command`, so their buttons always work.
To reopen a page with its buttons working, double-click `Open.command` in that stage's folder, or run `./pe open 29`.
When the same mistake shows on many photos, ask for the edit prompt to be changed rather than redoing photos one by one.

## Keys on the pages

| Everywhere | Selection | Edit | Watermark |
|---|---|---|---|
| ← → photo · [ ] room · ↑ ↓ row | P or Space tick | X mark and write | X mark |
| Enter / Esc review mode · I panel | R change the room | A B C original / edit / previous edit | 1–4 ink: auto, dark, light, + glow |
| M mat · F filter · N note | Enter lightbox | Space next pane · W wipe · S side by side | Z true pixels |
| ⌘S save (or copy, opened from disk) · ⌘Enter the button that moves the job on · ? every key | − + photo size | − + photo size | |

## Where things are

`./pe status` lists every job, its stage and the next command. `jobs/index.md` lists every job ever, with the Drive
link of each archived one. To work on an archived job again: `./pe restore 29` — it comes back at the watermark stage,
and the Drive copy stays. The first version's jobs (1–28) are on Drive under `_legacy_v1/`, as they were archived.
A file name such as `BEDROOM_02_0001.jpg` is the room, which room of that kind, and the photo number; `_edit` is the
AI edit, `_final` the photo with the logo.

## Working with Claude Code

- Choose the model with `/model sonnet`, or `"model": "sonnet"` in `.claude/settings.local.json`; the project's
  `.claude/settings.json` sets none.
- Claude asks before `./pe develop`, `./pe approve`, `./pe restore` and `./pe edit`, and before running a stage script
  directly. Say yes only when you mean that step for that job. Run headless (`claude -p`), those commands are refused.
  Whether `bypassPermissions` mode still asks is not verified: do not use it in this project.
- Claude cannot open the photos in `jobs/` and `inbox/`; judging photos is yours, on the pages. It never approves,
  develops or restores on its own, never deletes a job, and stops when a whole batch fails the same way.

## When something goes wrong

| What happened | What to do |
|---|---|
| The page's buttons are missing or do nothing | It was opened from disk. Double-click `Open.command` beside it, or run `./pe open 29`. By hand instead: **Copy instead**, paste into the file beside the page, run the command it names. |
| A command ends `FAILED` | Read the `error:` line above it; `./pe status 29` names the next command. |
| The page refuses to save and asks for a reload | It is from an earlier round. Reload it; to keep marks made since, use Copy instead first. |
| A photo has no edit | It failed. `./pe edit 29` again redoes only the missing ones. |
| Every photo failed the same way | The key, the fal.ai quota or an outage. Do not re-run: check `FAL_KEY` and fal.ai's status page. |
| `NOT DELIVERED` after Approve and archive | The approval stands; the job waits on this Mac. Fix the reason printed (often `rclone config reconnect pe-drive:`), then `./pe upload 29`. |
| Fetch says photos are MISSING | Nothing became a job. Get the missing files, then run the `./pe fetch …` line it printed. |
| A photographer's room word is not recognised | Add it to that room's Synonyms in `pipeline/0_selection/ROOMS.md`. |
| The logo is too big or misplaced, or there is new art | Constants at the top of `pipeline/2_watermark/mark.py`, then `./pe mark 29 --rebrand`. New art: replace `_config/logos/logo-dark.png` and `_config/logos/logo-light.png`. |
| The disk is full | Finish and approve jobs; `./pe upload 29` delivers any job waiting at delivery. Nothing else deletes photos. |
| Something looks wrong | `./pe check` — free, and it changes nothing. |
