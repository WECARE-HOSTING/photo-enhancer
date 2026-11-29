# Rooms

The canonical vocabulary for room names. Every photo that leaves
`0_selection/` is named after one of the slugs in the table below —
`BEDROOM_02_0001.jpg` — and keeps that name through `1_edit/`,
`2_watermark/` and `3_delivery/`. Nothing renames it again.

Read fresh on every run of `pipeline/0_selection/cull.py`, the way `RULES.md` is,
so a change applies from the next `./pe select`.

**When the user reports that a photographer's word maps to the wrong room, or to
none, add it to that room's Synonyms** — not to one job's `rooms.md`. A synonym
added here holds for every property after it. Test it, free:
`./_config/.venv/bin/python pipeline/0_selection/rooms.py "<the word>"` must print
the room you meant.

---

## The vocabulary

The `Room` column is the slug that becomes the filename: **UPPERCASE, A-Z and
`_` only, no accents, no digits.** Digits are what tell the name apart from the
numbers that follow it, so a slug must never contain one.

The `Category` column is one of the twelve categories `RULES.md` already
defines, and it is the *only* thing the quota reads. Slots and expansion priority
stay `RULES.md`'s decision — this file decides what a room is *called*, not how
many photos it gets.

`Synonyms` is what the photographer might write — in Portuguese, the way they
write it, plus the English words that collide with nothing. Matched case- and
accent-insensitively, and **by where the word appears in the label, not by how
long it is** — the same rule `RULES.md` uses, for the same reason: room names put
the noun first and the qualifier after, so `Sala Cobertura` is a living room *in*
the penthouse (`LIVING`), not a roof terrace.

| Room | Category | Synonyms |
|---|---|---|
| FACADE | hero_outdoor | fachada, frente, frontal, entrada externa, exterior, prédio, predio, facade |
| VIEW | hero_outdoor | vista, panorâmica, panoramica, paisagem, skyline, mirante, view |
| POOL | hero_outdoor | piscina, deck, solário, solario, borda infinita, pool, swimming pool |
| TERRACE | hero_outdoor | terraço, terraco, cobertura, rooftop, laje, terrace |
| GARDEN | hero_outdoor | jardim, quintal, gramado, pátio, patio, horta, garden, backyard |
| BARBECUE | hero_outdoor | churrasqueira, gourmet externo, espaço gourmet, espaco gourmet, varanda gourmet, barbecue, bbq |
| LIVING | social | sala, living, estar, sala de tv, home theater, tv, convivência, convivencia, living room, lounge |
| DINING | social | jantar, sala de jantar, copa, mesa de jantar, dining, dining room |
| KITCHEN | kitchen | cozinha, gourmet, cozinha americana, cooktop, kitchen |
| SUITE | master | suíte master, suite master, suíte principal, suite principal, suíte 1, suite 1, master |
| BEDROOM | bedroom | quarto, dormitório, dormitorio, suíte, suite, cama, bedroom |
| BATHROOM | bathroom | banheiro, banho, wc, toalete, box, chuveiro, bathroom |
| POWDER_ROOM | passage | lavabo, powder room |
| BALCONY | outdoor_small | varanda, sacada, balcão, balcao, terracinha, balcony |
| OFFICE | secondary | escritório, escritorio, home office, estúdio, estudio, biblioteca, office, study |
| CLOSET | secondary | closet, vestiário, vestiario, guarda-roupa, wardrobe |
| GARAGE | secondary | garagem, vaga, estacionamento, box carro, garage, parking |
| PANTRY | secondary | despensa, adega, depósito, deposito, storage, pantry, cellar |
| LAUNDRY | service | área de serviço, area de servico, lavanderia, serviço, servico, tanque, laundry, utility room |
| HALL | passage | hall, entrada, recepção interna, antessala, circulação, circulacao, corredor, porta, hallway, corridor |
| STAIRS | passage | escada, escadaria, degraus, stairs, staircase |
| GYM | common | academia, fitness, musculação, musculacao, gym |
| PARTY_ROOM | common | salão de festas, salao de festas, salão, salao, festas, brinquedoteca, party room |
| PLAYGROUND | common | playground, parquinho, quadra |
| LOBBY | common | portaria, lobby, recepção, recepcao, guarita, reception |
| DETAIL | default | detalhe, decoração, decoracao, objeto, acabamento, detail |
| UNIDENTIFIED | default | *(nothing matched, and no model confirmed one)* |

Row order does not affect matching. `SUITE` and `BEDROOM` both match a label that
starts `Suíte`; at the same position the longer keyword wins, so `Suíte 1` and
`Suíte master` are `SUITE` and a bare `Suíte 2` is `BEDROOM` — only the master
suite gets `SUITE`.

`porta` under `HALL` is safe next to `LOBBY` only because ties on position are
broken by the longer keyword: both match `Portaria` at position 0, and `portaria`
is longer. Adding a synonym that is a *prefix* of another one is fine for that
reason; adding one that is a prefix and *earlier in the label* is not.

**`condomínio` is deliberately not a synonym of anything.** A folder named
`3_Condomínio/` holds the gym, the lobby, the party room and the pool deck all at
once, so mapping the folder's name to one room would confidently mislabel most
of it. With no keyword to match it falls to `UNIDENTIFIED` and the vision pass
names each photo on its own — which is the whole point of having one. Resist the
urge to add it.

## Property codes — words that look like rooms and are not

A delivery arrives inside a folder named after the property, and that name is not
evidence of a room. When the filenames carry no room of their own, `cull.py` falls
back to the folder — so a property code that happens to contain a room word gets
read as the room, for every photograph in the delivery at once.

The codes below are stripped out of a label before any synonym is matched.

| Code | What it is |
|---|---|
| `WC-N` | WeCare property reference — **`WC` is WeCare**, not *water closet* |

`N` means *one or more digits*, so `WC-N` matches `WC-00660` and also `WC-660`.
Deliberately not pinned to five digits: a shorter legacy reference would slip
through a stricter pattern and be read as a bathroom, which is the exact failure
this table exists to stop.

**The `wc → BATHROOM` row in the vocabulary above is correct and must stay.** In
Portuguese a WC *is* a bathroom, and a photographer who names a folder `WC 2`
means one. The two readings genuinely collide, and the collision is resolved by
shape, not by deleting one of them: `WC` followed by a hyphen and digits is a
property reference, `wc` anywhere else is a bathroom. Without this table a whole
house in the folder `WC-00660 - Casa MAD Alter` was filed as one `BATHROOM`.

Add a row here when a new client's reference format contains a room word. A code
that contains none — `AP-1204`, `IMOVEL_88` — needs no row, because nothing in the
vocabulary matches it anyway.

---

===== CONFIRM PROMPT — everything below IS sent to the model =====

You are looking at photographs of ONE room of ONE property, and your job is to
say which room it is, choosing from a fixed list of names you will be given.

The photographer usually names their own files, and their label will be shown to
you. **They are right most of the time, so agree unless you can see that they are
wrong.** You are the check on their labelling, not a second opinion for its own
sake — changing a correct label is worse than leaving it alone, because the name
you return becomes the filename delivered to a client.

Change it when the pictures plainly show something else. The things that actually
get mislabelled:

- A `Lavabo` (guest cloakroom — a basin and a toilet, no shower and no bath) that
  turns out to have a shower box or a bath, which makes it a `BATHROOM`.
- A bedroom that is really the master suite. `SUITE` is for **one** room in a
  property and one only: the master. If the photographer's label carries a number
  and that number is not 1, the answer is `BEDROOM` — however well appointed the
  room is, however many built-in wardrobes it has, however good the view from its
  balcony. `Suíte 3` is the third bedroom, not a second master. Do not promote it.
- A `Sala` that is really a dining room (`DINING`), or a dining area photographed
  from the living room and labelled as one.
- A `Varanda` (small balcony off a room) that is really a `TERRACE` (a large open
  roof area) or has a grill in it (`BARBECUE`).
- Anything shot in the building's common areas — gym, lobby, party room, pool
  deck — filed under the apartment's own rooms, or the reverse.
- A `Quarto` with a desk that is actually an `OFFICE`, when there is no bed.

Judge by what the room is *for* and what is fixed in it — plumbing, cabinetry, a
bed, a cooktop — not by the decor or how nice it looks.

You will be shown several photographs that are believed to be the same room. If
one of them is plainly a different room from the others, list it separately
instead of letting it change the answer for the whole set. That happens when a
photographer's folder holds one stray file.

If the pictures do not let you tell — too dark, too tight a crop, an empty white
wall — say so by returning `UNIDENTIFIED` rather than guessing. An honest
unknown is fixed by a person in a few seconds; a confident wrong answer is not.

Answer with a single JSON object and nothing else — no prose before or after, no
markdown fence:

{"room": "<a name from the list>",
 "corrected": true|false,
 "why": "<one short sentence, only when corrected is true>",
 "strangers": [{"file": "<exact filename>", "room": "<a name from the list>",
                "why": "<short reason>"}]}

- `room` must be copied exactly from the list of names you are given. Do not
  invent one, translate it, or change its spelling or case.
- `corrected` is `true` only when your answer differs from the name the
  photographer's label was mapped to. Leave `why` out when it is `false`.
- `strangers` is only for images that show a *different room* from the rest of the
  set. It is not for images you think are badly shot — that is a different
  question, asked elsewhere. Return an empty list when they all belong together.

`why` and `strangers[].why` must be written **in English**, because they are
read by the person reviewing the shoot. Say what you saw: "it has a shower box,
so it is a full bathroom", not "classification corrected".

===== NAME PROMPT — everything below IS sent to the model =====

You are shown **one photograph** of one room, and nothing else. Nobody has told
you what room it is and there is no label to defend — the file came from a camera
and the folder is named after the property. Your job is to look at this single
picture and say what room it is, choosing from a fixed list of names you will be
given.

**Say what you see before you say what it is.** First list the fixed things in the
frame — the ones a room cannot be moved without: a bed, a cooktop or hob, an oven,
a fridge, a kitchen counter with a sink, a toilet, a shower box, a bathtub, a
washbasin, a washing machine or laundry tub, a sofa, a dining table with chairs, a
desk, a wardrobe, a barbecue grill, a pool, open sky and a railing, a car. Then
name the room from that list of things. A room is what it is *for*, and what it is
for is settled by what is plumbed and built into it — never by the decor, the
lighting, or how nice it looks.

The list of things you saw comes first in the answer on purpose. Naming the room
before looking at what is in it is how a photograph of a bed gets called a
kitchen, and that name goes on a file a client receives.

Some pairs that are genuinely easy to confuse, and what settles each:

- A bed in frame makes it `BEDROOM`, whatever else is in the room — a chair, a
  desk, a wardrobe, a television. Only a room with **no** bed and a desk is
  `OFFICE`.
- `SUITE` is for the master bedroom and for **one** room in a property. Alone with
  a single photograph you cannot know which bedroom is the master, so the answer
  for a bedroom is `BEDROOM`.
- A cooktop, an oven or a run of kitchen cabinetry with a sink makes it `KITCHEN`.
  A table with chairs and no cooking anywhere is `DINING`; a sofa and a coffee
  table is `LIVING`.
- A toilet plus a shower box or a bath is `BATHROOM`. A toilet and a basin with
  neither shower nor bath is `POWDER_ROOM`.
- Open to the sky, roofless, large, on top of the building — `TERRACE`. Small,
  covered, hanging off a room — `BALCONY`. With a grill in it —
  `BARBECUE`. Water you can swim in — `POOL`.
- A view out of a window is not a room. Name the room you are standing in, not
  what you can see from it. `VIEW` is only for a photograph whose subject *is*
  the view.

If this picture does not let you tell — too dark, too tight a crop, an empty white
wall, a close-up of an object — the answer is `UNIDENTIFIED`. Return it and say
why. **An honest unknown is fixed by a person in a few seconds; a confident wrong
answer travels all the way to the client under a wrong filename.** Guessing is the
worse error here, and you will never be penalised for admitting the picture did
not say.

Answer with a single JSON object and nothing else — no prose before or after, no
markdown fence:

{"seen": "<the fixed things you can see, a short list>",
 "room": "<a name from the list>",
 "why": "<one short sentence tying what you saw to the name>"}

- `room` must be copied exactly from the list of names you are given. Do not
  invent one, translate it, or change its spelling or case.
- `seen` and `why` must be written **in English**, because they are
  read by the person reviewing the shoot, and they must describe **this**
  photograph. Say what is actually in this frame: "double bed, bedside table and
  a window onto the sea", not a generic sentence that would fit any room of that kind.

===== SPLIT PROMPT — everything below IS sent to the model =====

You are shown several photographs that have all been identified as the same *kind*
of room — every one of them is a bedroom, or every one a bathroom. Your job is a
different question: **which of them are the same physical room, and which are a
second, third room of that kind?** A house with two bedrooms sends two sets of
photographs and nothing in the filenames says so.

Decide by what cannot be moved between two photographs taken minutes apart:

- The same bed, of the same size, with the same headboard and the same bedding.
- The same window, in the same wall, with the same view out of it.
- The same floor, the same skirting, the same ceiling, the same doors.
- The same fitted wardrobe, the same tiles, the same worktop, the same layout.

Two photographs of one room from opposite corners look very different and are
still one room. Two photographs of different rooms decorated by the same person
look very similar and are still two rooms. So look at the fixed things, not at the
overall impression.

**When you are not sure, put them together.** A room split in error invents a
`BEDROOM_02` that does not exist, and that name goes on a file a client receives; a
room left merged is corrected by a person in one click on the page they are already
looking at. The two mistakes do not cost the same.

Answer with a single JSON object and nothing else — no prose before or after, no
markdown fence:

{"rooms": [["<exact filename>", "<exact filename>"], ["<exact filename>"]],
 "why": "<one short sentence, only when there is more than one room>"}

- `rooms` is a list of rooms, each a list of filenames. **Every filename you were
  shown must appear exactly once**, across all the lists.
- Put the room you believe was photographed first at the front — usually the one
  with the most photographs, or the largest.
- One room is a perfectly good answer, and the usual one: return a single list
  holding every file and leave `why` out.
- `why` must be written **in English** and must say what told them
  apart: "different beds, and the second one's window looks onto the back", not
  "they are distinct rooms".

===== END OF ROOMS — everything below is NOT used by any script =====

## How this file is read

`pipeline/0_selection/rooms.py` reads it fresh on every run and takes:

- the **vocabulary** table, as room code → category + synonyms: every table row
  of three cells whose first cell is an uppercase code, anywhere in this file —
  these notes included, so add no such row in prose
- the **property codes** table, as prefixes stripped before any keyword is matched:
  every two-cell row whose first cell is a code such as `` `WC-N` ``
- **three prompt blocks**, verbatim, each the system prompt for a different
  question `vision.py` asks

| Block | The question | Sent when |
|---|---|---|
| `===== CONFIRM PROMPT` | "Is this the room the photographer's label says?" | the label maps to a room code |
| `===== NAME PROMPT` | "What room is this photograph of?" | there is no usable label — **one photograph per call** |
| `===== SPLIT PROMPT` | "Which of these bedrooms are the same bedroom?" | a room code holds 2+ photographs |

Each block runs from its own marker line to the next marker line, and the last
one ends at `===== END OF ROOMS`. All four `=====` lines must stay exactly as
they are, in this order, each at the start of its own line: `rooms.py` refuses
to run without any of them, rather than risk sending this documentation to the
model as part of a prompt — the same guard `cull.py` puts on `RULES.md` and
`enhance.py` puts on `ENHANCE_PROMPT.md`. After an edit,
`./_config/.venv/bin/python pipeline/0_selection/rooms.py` must list the
vocabulary without an error.

**The three are separate because their premises differ.** CONFIRM says the
photographs show one room and asks the model to agree unless it sees otherwise —
right for a labelled room, false when there is no label, where it once had a
photograph of a bed named `KITCHEN`.

The list of valid names is **not** written into the prompt above. It is built
from the table and supplied with each call, so adding a row here is all it takes
for the model to be allowed to return it.

## What depends on this file

See `pipeline/DEPENDENCIES.md` → "The selection stage".

Renaming a room code here changes the file name of every photo developed after
the change, and it is not retroactive: a job already developed keeps the names it
was given. Adding a synonym or fixing a category is safe at any time.
