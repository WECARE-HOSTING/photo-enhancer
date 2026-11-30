# Selection — `pipeline/0_selection/`

## Purpose

Turn a photographer's delivery into a job, propose which photos to edit and which room each one shows, and —
once a person has picked — name the picks and build the job's edit stage.

## Inputs

This job:
- the delivery: a folder, a `.zip` (Drive's split `Name-001.zip`, `Name-002.zip` … are gathered as one), an rclone
  `remote:path`, a share link, or everything in `inbox/`;
- after fetch, `jobs/<job>/0_selection/source/` — the camera originals, never changed by anything;
- `0_selection/rooms.md` (the room of every photo) and `0_selection/picks.txt` (the picks), written by the page.

Every job:
- `pipeline/0_selection/RULES.md` — photos per room, gallery target, geometry thresholds, the ranking prompt.
  A script parses it: read its notes at the end before editing.
- `pipeline/0_selection/ROOMS.md` — the room codes with their categories and synonyms, the property codes, the three
  naming prompts. A script parses it: read its notes at the end before editing.
- `FAL_KEY` in `_config/.env` for the model calls of `./pe select`. Without it the page is still built, with the room
  names unchecked and nothing pre-ticked.

## Commands

| Command | What it does | Cost | Who may start it | It worked when you see |
|---|---|---|---|---|
| `./pe fetch "<source>" --name "<delivery>"` | gathers the delivery in `jobs/.incoming/`, checks it, then creates `jobs/Job_NNNN_<slug>/` with it as `0_selection/source/` | free | anyone | `OK …` or `?? … UNVERIFIED`, then `DONE fetch Job_NNNN` |
| `./pe fetch --name "<delivery>"` | the same with everything in `inbox/`, moved, not copied | free | anyone | same |
| `./pe fetch --job <job> "<source>" --expect N` | adds missing files to a job at selection; without a source it re-checks the count (`--expect-list FILE` checks names) | free | anyone | `OK N photos, N expected — delivery complete.` |
| `./pe select <job>` | proxies, delivery type, every room checked against the picture, quota per room, picks proposed with a reason; writes the page | cents | anyone | `DONE select Job_NNNN` and `next: ./pe open <job>` |
| `./pe select <job> --free` | the same with the rooms as `rooms.md` has them; asks no model | free | anyone | `DONE select Job_NNNN` |
| `./pe develop <job>` | develops the picks (RAW developed, brackets fused, all at 2400 px) into `1_edit/` under their final names | free | HUMAN ONLY | `DONE develop Job_NNNN` and `next: ./pe edit <job>` |
| `./pe develop <job> --then-edit` | the same, then the **paid** edit of every pick (`./pe edit <job>`); what the page's Confirm button runs | **PAID** | HUMAN ONLY | `DONE develop Job_NNNN`, then `DONE edit Job_NNNN` |
| `./pe develop <job> --force` | builds `1_edit/` again while it holds no `_edit` | free | HUMAN ONLY | same |
| `./_config/.venv/bin/python pipeline/0_selection/rooms.py "<label>"` | the room a photographer's label maps to; with no label it lists the vocabulary and validates `ROOMS.md` | free | anyone | `<label> -> <ROOM> <category> (matched "<word>")` |

`--name` is the delivery's name as the user gives it (`WC-00660 - Casa MAD Alter`); it is required for `inbox/` and for
a link, and defaults to the folder's or archive's own name. Add `--expect N` when the photographer said how many they
sent: a short delivery is then refused before it becomes a job.

## Outputs

- `jobs/Job_NNNN_<slug>/job.md` (the card; its `**Delivery:**` line is the display name) and a row in `jobs/index.md`.
- In `0_selection/`: `source/`; `fetch.md` (what arrived, duplicates removed, missing files); `profile.md` (the
  delivery type: A already curated — nothing is cut and every photo is pre-ticked; B JPEGs named by room; C camera file
  names — each photo named from the picture; D RAW brackets — fused at develop; E single RAW frames); `proxies/`
  (1600 px, regenerated on demand); `rooms.md`; `selection.md` (the picks by room with reasons, for people);
  `review.html` and `Open.command`; `picks.txt` once the page saves it.
- `./pe develop`: `1_edit/ROOM_NN_NNNN.jpg`, a photo → camera-original table appended to `job.md`, a selection round
  in `gate.md`. Photo numbers restart in every room and follow the order of `picks.txt`.

## Human gate

The selection page, `0_selection/review.html`. The person:
- ticks the photos for the listing (P or Space); a room's counter turns red past its quota; ticks the model proposed
  carry its written reason, and "Not this room?" in red means the ranking says the photo shows another room;
- checks the room under each photo — it becomes the delivered file name — and changes it (R), or gives a second room of
  the same kind its own number with `+ new <ROOM>`; **Save and re-cut** writes `rooms.md` and runs
  `./pe select <job> --free` (free); **Save picks** and **Save rooms** only write their file;
- ends the stage with **Confirm picks and go to Edit**, which writes `picks.txt`, runs
  `./pe develop <job> --then-edit` — develop, then the paid edit — and closes the page (its console has no Cancel, by
  design); the edit page opens in a new Terminal window when the edit is done.

A person's room outranks the model's: a `rooms.md` row whose `Source` is `manual` keeps its room and index — a photo
moved to `BEDROOM_02` is delivered as `BEDROOM_02_…` — and is never sent to the model again. By hand (only when the
user asks): change the row's `Room` and `Index`, write `manual` in its `Source` cell, then `./pe select <job> --free`.

`./pe select` opens the page served by itself: with no terminal (run by an agent) it opens `Open.command` in a
Terminal window (`serve.hand_over()`). Opened from disk the page has no one-click buttons; the band names
`Open.command`, and **Copy instead** holds the manual route: **Copy picks** → paste over `0_selection/picks.txt`;
**Copy rooms.md (n)** → paste over `0_selection/rooms.md`, then `./pe select <job> --free`. A redraw keeps the ticks:
`picks.txt` outranks the quota and the model. A page from an earlier round refuses to save and asks for a reload.

`picks.txt` holds one photo per line, by the camera original's file name; `a.NEF+b.NEF+c.NEF` is one bracket;
text after `#` is a note that `./pe develop` records in `gate.md`.

## If it fails

| What you see | Cause | What to do |
|---|---|---|
| `error: --name is required when taking the inbox or a link` | no delivery name | ask the user for it, then run again with `--name "<delivery>"` |
| `nothing to do.` | `inbox/` is empty and no source was given | ask the user where the photos are |
| `!! N photo(s) MISSING`, `left jobs/.incoming/…`, `FAILED fetch (exit 3)` | the delivery is short; no job was created | tell the user what is missing; once the files are in that folder, run the `./pe fetch …` line it printed |
| `?? N photos arrived — UNVERIFIED` | nobody said how many were sent | not an error: go on to `./pe select <job>` and tell the user; once they know the count, `./pe fetch --job <job> --expect N` |
| `error: rclone is not installed`, `gdown is not installed`, `needs 7z` | a download tool is missing | stop; tell the user |
| `room codes  not verified — FAL_KEY is not set` or `vision      skipped` | no key | the page still works; tell the user the rooms are unchecked and nothing is pre-ticked |
| `error: Job_NNNN is at <stage>, not selection` | the job has moved on | follow the `next:` line |
| `error: no …picks.txt` or `lists no photos` | no picks saved | the person picks on the page and presses Confirm picks and go to Edit |
| `!! <name>` and `Those names are not in source/` | a `picks.txt` line names no camera original | show the user the lines; change them only as they say; nothing was built |
| `N pick(s) failed, so nothing was built` | a camera original could not be read | tell the user which; the job is still at selection |
| `pick(s) have no room in …rooms.md` | `rooms.md` lacks those photos | `./pe select <job> --free`, then the person develops again |
| `already holds N paid result(s) from fal.ai` | `--force` over paid edits | stop; never delete them |
| `RULES.md is missing its … marker lines` or `ROOMS.md` refuses to load | a marker line or table was edited | `git diff pipeline/0_selection/` shows the change; restore it |
| `jobs/.incoming/ holds N delivery(ies) that never became a job` | an earlier short fetch | report it; the user completes it (the `./pe fetch …` line `./pe check` prints) or deletes it |

## Do not

- Never batch the naming of unlabelled photos: `vision.classify()` asks one call per photograph, because a batched answer
  that ran short filed the missing photos under the batch's majority.
- Never let `./pe open` (`cull.py --page-only`) call a model: `--page-only` implies `--no-classify`.
- Never add `condomínio` or `condominio` as a synonym: such a folder holds a gym, a lobby, a pool and a party room.
- Keep `wc` as a synonym of `BATHROOM`; a property code such as `WC-00660` is stripped first by the Property codes table.
- A room code is uppercase letters and `_`, never a digit (digits are the room index and photo number); keep `UNIDENTIFIED`.
- Never edit or delete a marker line: in `RULES.md` `===== VISION PROMPT` and `===== END OF RULES`; in `ROOMS.md`
  `===== CONFIRM PROMPT`, `===== NAME PROMPT`, `===== SPLIT PROMPT` and `===== END OF ROOMS`. Change the text between
  them only when the user asks for a prompt change.
- Never change the quota, the priorities or the geometry thresholds in `RULES.md` unless the user asks.
- Never pick photos or write `picks.txt` yourself: picking is the person's decision.
- Never delete anything in `jobs/.incoming/`, `inbox/` or `0_selection/source/`.
