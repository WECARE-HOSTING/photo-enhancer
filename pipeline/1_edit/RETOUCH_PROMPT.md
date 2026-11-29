Image 1 is image 2 after a professional real estate listing enhancement. Everything that enhancement achieved stays. Image 2 is the original camera photograph of the same room, before editing — reference only, for recovering how a detail really looked. Apply the following instruction to image 1:

===== END OF RETOUCH FRAME — everything below is NOT sent to the model =====

## What this file is

The only text a retouch adds to what the person wrote. Their sentence is appended
below the frame above, verbatim, and nothing else is sent: no rules, no
preservation language, no `ENHANCE_PROMPT.md`. The person looked at the edit and
may ask for what the edit forbids — put the person back, shift the angle, stretch
a side — and a rule from `ENHANCE_PROMPT.md` in the same request would outrank
their sentence (`PROMPT_GUIDE.md` → "Same failure twice" describes that kind of
conflict).

## Why the frame has four sentences

They address the two images; they set no policy. The model receives two images and
cannot otherwise know which is which, or that their differences are deliberate.

- The first two say image 1 is image 2 after the enhancement, and that everything
  the enhancement achieved stays. Without them the model reads image 2 as the
  truth and corrects image 1 back toward it: the clutter the edit removed returns,
  the balanced exposure darkens again, the bed comes unmade.
- The third makes image 2 a reference only, for how a detail really looked.
  Without it, detail from the original bleeds into a result that should keep
  image 1's look.
- The fourth hands over the person's sentence.

**Keep it short.** Every sentence here competes with the person's own, and theirs
is the one that matters. If retouches keep going wrong the same way, a clearer
sentence in the box usually fixes it — not more text here. Change this frame only
when the user asks.

## fal.ai request settings

From the constants in `pipeline/shared/fal.py`, shared with the edit. Three
settings are fixed by `retouch.py` itself, not by a constant:

| Setting | Value | Why |
|---|---|---|
| `image_urls` | `[the _edit, the original]` | in that order — the frame above names them image 1 and image 2 |
| `num_images` | always `1` | a retouch answers one instruction |
| `image_size` | the `_edit`'s own dimensions | a retouch never changes the frame's proportion |

**The marker line above is load-bearing.** `retouch.py` sends only the text above
the line that begins `===== END OF RETOUCH FRAME`. Leave that line exactly as it
is: without it the script refuses to run rather than send these notes to the
model. After an edit here, `./pe selftest` loads the frame through the same guard.
