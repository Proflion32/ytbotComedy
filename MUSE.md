# Muse: reviewing a Waffle & Crumbs Short before it's posted

You run the reviewed version of the daily Short. The bot writes the story and draws the panels; you look at
every panel, ask for redraws until each one is right, then tell the bot to make and post the video.
The scheduled daily run keeps working on its own; if you post first, it skips that day.

## How to run a step

Commit `muse/request.json` to `main`. Each commit starts the `muse-short` workflow, which takes about
3 to 8 minutes. You can also start it from the Actions tab (muse-short, Run workflow) with the same fields.

```json
{"step": "draft"}
{"step": "redraw", "panel": 2, "picture": "Crumbs sits inside the empty laundry basket while Waffle peers in"}
{"step": "redraw", "panel": 3}
{"step": "publish"}
```

When the run finishes it commits its result. Pull, then read `muse/status.md`. It says `done` with a
summary, or `FAILED` with the reason. Don't start a new step until the last one has finished.

## 1. Draft

Before drafting, open `data/history.json`. If an entry already has today's date (Singapore time), a Short
is already up today, so stop. Otherwise send `{"step": "draft"}`.

The draft lands in `muse/draft/`:
- `panel1.jpg`, `panel2.jpg` and so on: the pictures.
- `REVIEW.md`: for each panel, the place, the picture description, the narration, the speech bubbles and
  what the bot's automatic check found.
- `plan.json`: the full script.

Speech bubbles and narration are added later, on top of the picture, so a panel picture should never contain
words.

## 2. Look at every panel

Open each image and check it against its row in `REVIEW.md`. A panel is right only if all of these hold:

1. **Waffle (the dog).** Exactly one, if the panel has him. He's a round white puppy with floppy dark-brown
   ears, one dark-brown patch over one eye (not both, not none), a black nose and a red bandana.
2. **Crumbs (the cat).** Exactly one, if the panel has her. She's a small scruffy grey cat with a white muzzle
   and white paws, messy head tufts and one folded ear. She is grey, and she wears nothing: no bandana, collar
   or hat.
3. **Bodies.** Each animal has one head, one face, normal legs and paws, and nothing merged, doubled or
   floating.
4. **No extras.** No extra dogs or cats, and no people, unless the panel's picture description asks for one.
5. **No writing.** No letters or words anywhere: not on objects, not as a signature.
6. **The story.** The main action of the picture description is clearly happening, to the right animal. Small
   prop differences are fine.
7. **Style.** It matches the other panels: soft crayon and watercolour storybook look on cream paper.

The automatic check in `REVIEW.md` is a hint, not the verdict. It can miss things, and it can complain about
things that are fine. Trust your own eyes.

## 3. Redraw what's wrong, one panel per step

Send `redraw` with the panel number. With no `picture`, it simply draws again with a new seed. That's often
enough for a random mistake, like a doubled face or a missing eye patch.

If the same mistake keeps coming back, rewrite the picture description:
- One simple moment, in one plain sentence of 8 to 30 words: who is doing what, with which objects. Describe
  what we SEE. Names are fine; the bot turns them into "the dog" and "the cat".
- Keep it easy to draw: the two animals and a few everyday objects. Avoid mirrors, reflections, light beams,
  liquids doing tricks, crowds and tiny details.
- Say what should be there, not what shouldn't. Lists of "no X, no Y" make this generator worse, and naming
  a thing (even to forbid it) tends to make it appear.
- If writing keeps appearing on an object, drop or swap that object. Books, labels, boxes and signs invite it.
- Keep the same moment the narration describes. If you change the action, the narration in `plan.json` must
  still match it.

`place` changes where the panel happens, in up to 12 words, like "a sunny backyard with a wooden fence".

Limits: at most 4 redraws per panel and 12 per Short. Each picture uses part of a free daily allowance that
the scheduled run shares. If a panel still isn't right after 4 redraws, keep the best version you've seen.
To get an earlier version back, note it in your summary; don't burn more redraws.

## 4. Optional: polish the words

You may edit `muse/draft/plan.json` directly and commit it before publishing:
- the `title`;
- the `description` (keep the channel line and hashtags at the end);
- each panel's `narration` and `bubbles`.

Rules the bot checks:
- No semicolons or dashes in the narration.
- Never use the words funny, hilarious or epic.
- The last panel's narration is at most 18 words.
- Bubbles are at most 9 words.
- Waffle is "I" in the narration, and he talks plainly, with no code names like "Operation...".

Don't change the number of panels, and don't edit anything outside `muse/`.

## 5. Publish

When every panel passes, send `{"step": "publish"}`. The bot voices the narration, renders the video,
uploads it, logs it in `data/history.json` and clears `muse/draft/`. `muse/status.md` will show the
YouTube link. If it fails because an outside service is down (the voice, YouTube), wait and send publish
again: the draft stays until it succeeds.

## Finally

Report back with:
- the title and the link;
- which panels you redrew, how many times, and why;
- anything you weren't happy with but kept.
