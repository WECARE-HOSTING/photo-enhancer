# Changing the prompts — `pipeline/1_edit/`

`ENHANCE_PROMPT.md` is the edit prompt: the same text for every photo of every job, re-read for every photo, so a change
applies from the next photo edited. `RETOUCH_PROMPT.md` is the four-sentence frame sent before the person's sentence in
a retouch. In each, only the text above the marker line is sent, and the marker must begin its own line:

- `ENHANCE_PROMPT.md`: `===== END OF PROMPT — everything below is NOT sent to the model =====`
- `RETOUCH_PROMPT.md`: `===== END OF RETOUCH FRAME — everything below is NOT sent to the model =====`

Never delete, move or reword a marker line: without it the script refuses to run. So does an `ENHANCE_PROMPT.md` with
fewer than 100 characters above its marker. Change either prompt only after the user agrees to the exact wording.

## Which file

| The person reports | Change |
|---|---|
| one photo is wrong | no prompt: a retouch sentence (`pipeline/1_edit/CONTEXT.md` → "Human gate") |
| the same thing wrong on many photos, or a photo marked `redo` a second time | `ENHANCE_PROMPT.md`, by "Same failure twice" |
| retouches confuse the two images, or undo the edit | `RETOUCH_PROMPT.md`; keep it short — every sentence there competes with the person's |

## Same failure twice

1. Write down the failure in the person's words and the photos it shows on (from what they said, or `gate.md`).
   Do not open the photos.
2. Read `ENHANCE_PROMPT.md` above the marker and find the sentence that causes the failure or should prevent it. Most
   failures are a conflict: an absolute sentence outranks a later permission; an unscoped adjective ("bright") outranks
   a conditional clause; a permissive clause after a prohibition cancels it.
3. Propose the change to the user: the sentence as it is, the sentence as you would write it. Edit only after they agree.
4. Run `./_config/.venv/bin/python pipeline/1_edit/enhance.py --check`. It prints the new fingerprint, the length
   against the 32000-character limit, the marker, and every object named in both a remove and a keep sentence. A pair is
   a real conflict only if the same physical object is told to go and to stay in the same situation. Report the pairs
   and the fingerprint; change nothing more unasked.
5. Tell the user the change applies from the next photo edited. Each `_log.md` records the fingerprint of the prompt that
   made its edit.

After editing `RETOUCH_PROMPT.md`, run `./pe selftest`: its retouch step loads the frame through the same guard.

## How to write a sentence that holds

- Name the objects. A principle ("whatever belongs to the resident") does not catch its instance ("the towel on the
  floor"). When shortening, keep every concrete noun; when naming what to remove, name what to keep as concretely.
- Never put an example list near a permission: "keep a vase, a bowl of fruit, a plant" reads as a menu, and the model
  adds a plant. Describe what to keep by reference to the photo.
- Give every permission to generate its fallback: the prompt lets the model reframe from the same vantage, and new
  margins must continue the surfaces already at that edge; doubt about a window resolves to a flat bright wash.
- Scope every mood word to where it applies, or delete it. Say what to do ("keep the window frame rectangular"): the
  models have no negative-prompt field.
- Never use dramatic, cinematic, moody or HDR-crunched: buyers read the result as manipulated.
- Never mention a watermark or ask to remove one: fal.ai rejects the request (`content_policy_violation`).
- Nothing may be added to a room: the prompt allows zero new objects. Never loosen that.
- Planting already in the photo renders green and healthy within its layout. That is intended; leave it.
- Window views are fixed: what the glass shows in the source is all it shows. The interior-only HDR clause, the
  opaque-surfaces-only reflection clause and the window clause each keep invented views out; loosening one brings them back.

## Judging a change

`openai/gpt-image-2/edit` takes no seed: the same prompt on the same photo varies from run to run, so one image proves
nothing. Judging is the person's, on the edit page. To see the spread, the user may ask to set `NUM_IMAGES` to 2 or 3 in
`pipeline/shared/fal.py` (each image is billed); set it back to 1 before a job runs.
