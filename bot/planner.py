"""Writes each Short: picks a small adventure, has the AI write it as comic panels narrated by the dog, checks
the result, then a second "story editor" pass makes it funnier and checks the characters stay in character.

A plan is a title and 4-6 scenes. Each scene is one panel: a place, what the dog and the cat are each doing
and feeling, speech or thought bubbles, and the dog's narration for that panel.
"""
import json
import random
import re

from . import art, config, llm

C = config


class PlanError(Exception):
    pass


SETS = list(art.SETS)
EXPRESSIONS = list(art.EXPRESSIONS)
ARMS = list(art.ARMS)
CAST = ("dog", "cat")
MIN_PANELS, MAX_PANELS = 4, 6
MIN_WORDS, MAX_WORDS = 45, 130
BUBBLE_WORDS, LABEL_WORDS, PANEL_WORDS = 9, 3, 32
BASE_TAGS = ["cute animation", "cat and dog", "cute comic", "funny animals", "wholesome", "hand drawn"]
HASHTAGS = "#shorts #cute #catanddog #comic"
# words that mean the story has turned mean or scary rather than playful
HARSH = re.compile(r"\b(stupid|dumb|idiot|ugly|fat|hate|kill(ed|s|ing)?|dead|die[sd]?|blood|shut up)\b", re.I)

CHARACTERS = f"""THE TWO CHARACTERS (keep them consistent in every story):
- {C.DOG_NAME}, the dog, is the narrator ("I"). Adventurous and endlessly optimistic: he loves trying things,
  makes a plan and gets properly excited about it. Brave and a bit naive. He talks like a real, happy dog telling
  a friend what happened today, in plain everyday words. He never gives plans, places or objects code names or
  grand titles (no "Operation...", "I dubbed it...", "the Tower of..."). He is never mean about {C.CAT_NAME};
  he's baffled, patient and secretly impressed.
- {C.CAT_NAME}, the cat, is chaos. Untidy, easily distracted, naps at the worst moment, knocks things over, has
  total confidence and zero plan. She is unbothered by everything, speaks in short dry lines, and things
  somehow work out for her.
- Their props change with every adventure. Don't fall back on the same ones (a map, socks, biscuits, a
  sunbeam): pick objects that belong to TODAY's place and goal."""

SYSTEM = f"""You write "{C.CHANNEL_NAME}", a Shorts channel of storybook comics about a dog and a cat who go on
tiny adventures together. The dog narrates in first person, telling you what happened, like a friend would.

{CHARACTERS}

Story rules:
- Decide the joke FIRST and write it in "joke": one sentence a viewer could retell to a friend, ending in a
  surprise (e.g. "He spent all day building a trap to catch the noise in the kitchen, and it was her snoring.").
  The whole story builds to that one surprise, and the last panel delivers it. No joke, no story.
- Each story is ONE small adventure with a clear goal stated in panel 1 (no greetings). {C.DOG_NAME}'s plan meets
  {C.CAT_NAME}'s chaos, it escalates, and the LAST panel is the payoff: her chaos accidentally saves the day,
  the plan fails in a funny way, or the "treasure" turns out to be something small and sweet. End on a laugh
  or a warm beat, never a moral.
- It should be funny, not just cute: the comedy is the gap between how hard he tries and her chaos.
  Be specific (what exactly did she pack? what exactly went wrong?). Small, everyday stakes that matter a lot to him.
- Short and spoken: {MIN_WORDS}-{MAX_WORDS} narration words in total, at most {PANEL_WORDS} per panel, short
  sentences. He calls her {C.CAT_NAME}.
- Write it the way he'd tell a friend afterwards: full, natural sentences in the past tense. No semicolons, no
  dashes, no clipped note-style lists ("I pack compass, rope, biscuits"). Never call it funny, hilarious or
  epic: show what happened and let the viewer laugh.
- Plain words a child would follow on one hearing. No fancy similes or random comparisons ("like a pickle",
  "a cloud of nostalgia"): the joke must come from what actually happens, and it must make sense.
- The last panel's narration is at most 18 words, and its picture shows the payoff clearly enough to get
  without the words. The narration only describes things the pictures show.
- Bubbles show what someone SAYS (speech) or THINKS (thought); max {BUBBLE_WORDS} words. Most panels have one
  bubble or none; save them for lines that add a laugh. At most 2 per panel.
  Bubbles and narration must not repeat each other. {C.CAT_NAME}'s lines are short and deadpan.
- Gentle and family-friendly: nobody gets hurt, nothing scary, no real brands, people, shows or songs.
- Go anywhere: the adventure can happen in any place you can imagine (a lighthouse, a train, the moon made of
  cheese in a daydream, under the sofa). Don't change place every panel.

For each panel, describe the picture for the illustrator:
- place: where it happens, in a few words (max 12), e.g. "a windy clifftop beside an old lighthouse".
- picture: one sentence (8-30 words) saying exactly what we SEE: who is doing what, with which objects. Concrete
  and visual. No dialogue and no written words, signs or labels (the illustrator can't write).
  Keep it one simple moment that's easy to draw: the two animals and a few everyday objects. No people. Tricky
  things like mirrors, reflections, light beams or liquids doing tricks often come out wrong, so tell the joke
  with things that are easy to see.
  Example: "{C.DOG_NAME} stands on tiptoe on a stool reaching for a jar while {C.CAT_NAME} sleeps inside the
  fruit bowl."
- dog / cat: how each one looks in this panel, one of: {", ".join(EXPRESSIONS)}. Use null for one who isn't in
  the picture (for a close-up of an object, both are null).
- tone (how he reads the panel): {", ".join(C.TONES)}
- You may put ONE sound in the whole script, inside the narration, exactly as written: {", ".join(f"[{s}]" for s in C.SOUNDS)}

Return JSON:
{{"joke": "the one-sentence joke the story builds to",
  "title": "the adventure's name, under 50 characters, e.g. 'The Great Puddle Crossing'",
  "description": "1-2 short sentences for the YouTube description, written by {C.DOG_NAME} as 'I', in his
  plain, excited voice, about what he tried and how {C.CAT_NAME} ruined or stole it (don't give away the very
  ending), e.g. 'I just wanted my sock back from the laundry chute. {C.CAT_NAME} had other ideas.'",
  "tags": ["5-8 search tags"],
  "scenes": [{{"place": "...", "picture": "...", "dog": "excited", "cat": "sleepy", "bubbles": [{{"who": "cat",
  "kind": "speech", "text": "..."}}], "narration": "...", "tone": "..."}}]}}"""

EDITOR = f"""You are the story editor of "{C.CHANNEL_NAME}", a family-friendly Shorts channel of storybook comics
about a dog and a cat on tiny adventures, narrated by the dog. You get a draft script. Make it funnier and
tighter, then return it in the same JSON format.

{CHARACTERS}

Check, and fix in place:
- Are they in character? He tries things and tells it keenly; she causes the chaos and stays unbothered. If the
  draft is only cute and nothing goes wrong, add the thing that goes wrong.
- Does he sound real, like a happy dog telling a friend what happened, in plain everyday words? Remove any code
  names or grand titles for plans, places or objects ("Operation...", "I dubbed it...", "the Tower of...").
- Read "joke" first. Is it actually a surprise someone would retell? If not, write a better one and rebuild
  the story around it. Does the last panel deliver it, clearly, in the picture as well as the words?
- Is there a clear goal in panel 1 and a real payoff in the last panel (a twist, not a summary or a moral)?
  Would a viewer understand the ending on one hearing? If the ending relies on a random word or comparison
  that doesn't follow from the story, replace it with what actually happened, said plainly.
- Does each narration line match its picture (nothing mentioned that we can't see)? Is the last panel's
  narration 18 words or fewer?
- Cut filler, but keep full natural spoken sentences in the past tense (no semicolons, no clipped note-style
  lists); every sentence should be easy to say aloud in one breath. Keep it {MIN_WORDS}-{MAX_WORDS} words.
- Do bubbles and narration repeat each other? The bubble is what's said; the narration is his take.
- Gentle: nobody hurt, nothing scary or mean, no real brands or people.
- Pictures: does each "picture" sentence show the same moment as its narration, concretely, with no written
  words? Do the dog's and cat's looks fit? Any place is allowed. Looks must be one of:
  {", ".join(EXPRESSIONS)} (or null if not in the picture). tone: {", ".join(C.TONES)}

Return {{"verdict": "kept" | "improved", "notes": "one line on what you changed", "plan": {{...the full script,
including its "joke", "title", "description", "tags" and "scenes"...}}}}"""


IDEAS = f"""You come up with adventures for "{C.CHANNEL_NAME}", a comic about a dog and a cat on tiny adventures.

{CHARACTERS}

Invent ONE new adventure idea: a small, everyday goal a real dog would get excited about, that gives the cat
room to cause chaos. Anything and anywhere is allowed, everyday or imaginary, as long as it is gentle and
family-friendly with no real brands or people. It must be clearly different from everything already made
(listed by the user): a different goal AND a different kind of place from the most recent ones.

Return JSON: {{"id": "two-or-three-words-with-hyphens", "idea": "the adventure in one line, 5-14 words"}}"""


def invent_theme(themes: list[dict], history: list[dict]) -> dict | None:
    """Asks the AI for a brand-new adventure idea, shown everything already made so it doesn't repeat.
    Returns None if it can't produce a usable one (then an unused idea from the starter list is used)."""
    made = [f"{h.get('idea') or h.get('theme')} ({h.get('title')})" for h in history][-150:]
    examples = "; ".join(t["idea"] for t in random.sample(themes, min(6, len(themes))))
    try:
        out = llm.chat_json(IDEAS, f"Already made: {'; '.join(made) or 'nothing yet'}\n"
                                   f"Examples of the kind of idea (don't reuse these): {examples}", temperature=1.0)
    except Exception as e:
        print(f"[plan] couldn't invent a new adventure ({e}); using one from the starter list")
        return None
    idea = " ".join(str(out.get("idea", "")).split())
    slug = re.sub(r"[^a-z0-9]+", "-", str(out.get("id", "")).lower()).strip("-")[:40]
    taken = {h.get("theme") for h in history} | {str(h.get("idea", "")).lower() for h in history}
    if not 4 <= len(idea.split()) <= 18 or not slug or HARSH.search(idea) or idea.lower() in taken:
        print("[plan] the invented adventure wasn't usable; using one from the starter list")
        return None
    if slug in taken or slug in {t["id"] for t in themes}:
        slug = f"{slug}-{len(history) + 1}"
    return {"id": slug, "idea": idea, "made_by": "bot", "selection_mode": "invented"}


# ---------------- choosing today's adventure ----------------
def choose_theme(themes: list[dict], history: list[dict], insights: dict, rng=random) -> dict:
    """Never-used adventures first; after that, the ones used longest ago. Once enough videos have been
    measured, most of the time it leans toward the kinds of adventure that did best."""
    last_used = {}
    for k, h in enumerate(history):
        last_used[h.get("theme")] = k
    order = sorted(themes, key=lambda t: last_used.get(t["id"], -1))
    pool = order[:max(len(order) // 3, 1)]          # the least recently used third
    scores = (insights or {}).get("by_theme") or {}
    if scores and rng.random() > C.EXPLORE_RATE:
        best = max(pool, key=lambda t: scores.get(t["id"], {}).get("shrunk_score", 0.0))
        return {**best, "selection_mode": "exploit"}
    return {**rng.choice(pool), "selection_mode": "explore"}


def _user_prompt(theme: dict, history: list[dict], insights: dict, feedback: str) -> str:
    same = [h["title"] for h in history if h.get("theme") == theme["id"]][-8:]
    recent = [h["title"] for h in history][-15:]
    parts = [f"Today's adventure: {theme['idea']}."]
    if same:
        parts.append("Already made from this idea (tell a NEW story with a different payoff): " + "; ".join(same))
    if recent:
        parts.append("Recent titles (don't repeat): " + "; ".join(recent))
    top = (insights or {}).get("top_videos") or []
    if top:
        parts.append("Best-performing so far: " + "; ".join(v["title"] for v in top[:3] if v.get("title")))
    if feedback:
        parts.append(f"Your last draft had problems; fix them: {feedback}")
    return "\n".join(parts)


# ---------------- checking a script ----------------
def problems(plan: dict) -> list[str]:
    out = []
    scenes = plan.get("scenes") or []
    title = str(plan.get("title") or "").strip()
    if not title:
        out.append("no title")
    if len(title) > 60:
        out.append("title too long (max 50 characters)")
    if not MIN_PANELS <= len(scenes) <= MAX_PANELS:
        out.append(f"{len(scenes)} panels; use {MIN_PANELS}-{MAX_PANELS}")
    words, seen_cat = 0, False
    for i, s in enumerate(scenes, 1):
        n = len(_spoken(s.get("narration", "")).split())
        words += n
        if not n:
            out.append(f"panel {i} has no narration")
        if n > PANEL_WORDS:
            out.append(f"panel {i} narration is {n} words (max {PANEL_WORDS})")
        if not str(s.get("place") or "").strip():
            out.append(f"panel {i} has no place")
        if not 5 <= len(str(s.get("picture") or "").split()) <= 40:
            out.append(f"panel {i} needs a 'picture' sentence of 8-30 words saying what we see")
        seen_cat = seen_cat or isinstance(s.get("cat"), dict)
        for b in s.get("bubbles") or []:
            if len(str(b.get("text", "")).split()) > BUBBLE_WORDS:
                out.append(f"panel {i} bubble '{b.get('text')}' is over {BUBBLE_WORDS} words")
            if b.get("who") in CAST and not isinstance(s.get(b["who"]), dict):
                out.append(f"panel {i} bubble is said by the {b['who']}, who isn't in that picture")
        if len(s.get("bubbles") or []) > 2:
            out.append(f"panel {i} has more than 2 bubbles")
    if scenes and len(_spoken(scenes[-1].get("narration", "")).split()) > 20:
        out.append("the last panel's narration is too long; land the ending in 18 words or fewer")
    if scenes and not seen_cat:
        out.append("the cat never appears; she should be in most panels")
    if scenes and not MIN_WORDS <= words <= MAX_WORDS:
        out.append(f"narration is {words} words in total; aim for {MIN_WORDS}-{MAX_WORDS}")
    if not str(plan.get("joke") or "").strip():
        out.append('no "joke": decide the one-sentence joke first and build the story to it')
    spoken = " ".join(str(s.get("narration", "")) for s in scenes)
    if re.search(r"[;\u2014\u2013]| - ", spoken):
        out.append("narration has semicolons or dashes; use plain full sentences")
    if re.search(r"\b(hilarious(ly)?|epic|funny)\b", spoken, re.I):
        out.append("narration says it's funny or epic; show what happened instead")
    sounds = re.findall(r"\[([^\]]*)\]", spoken)
    if len(sounds) > 1:
        out.append("more than one [sound] in the script")
    m = HARSH.search(json.dumps(plan, ensure_ascii=False))
    if m:
        out.append(f"'{m.group(0)}' is too harsh for this channel; keep it gentle")
    return out


def guess_set(place: str) -> str:
    """The built-in place closest to a free description."""
    words = place.lower()
    for key, hints in (("kitchen", ("kitchen", "cook", "bak")), ("forest", ("forest", "wood", "tree", "garden", "park")),
                       ("beach", ("beach", "sea", "shore", "sand", "cliff", "lighthouse")),
                       ("mountain", ("mountain", "hill", "peak", "summit")), ("camp", ("camp", "tent", "night", "star")),
                       ("lake", ("lake", "boat", "river", "pond", "raft")), ("market", ("market", "shop", "street", "town")),
                       ("snow", ("snow", "ice", "winter")), ("rain", ("rain", "storm", "puddle")),
                       ("cave", ("cave", "tunnel", "under"))):
        if any(h in words for h in hints):
            return key
    return "home"


def _spoken(text: str) -> str:
    return re.sub(r"\[[^\]]*\]", "", str(text))


def _clean(plan: dict) -> dict:
    """Quietly repairs small slips (an unknown expression or tone) instead of failing the whole script."""
    for s in plan.get("scenes") or []:
        tone = str(s.get("tone", "")).lower().strip()
        tone = C.TONE_ALIASES.get(tone, tone)
        s["tone"] = tone if tone in C.TONES else "casual"
        s["narration"] = re.sub(r"\[([^\]]*)\]",
                                lambda m: m.group(0) if m.group(1).strip().lower() in C.SOUNDS else "",
                                str(s.get("narration", ""))).strip()
        s["narration"] = re.sub(r"\s{2,}", " ", s["narration"])
        s["picture"] = " ".join(str(s.get("picture") or "").split()[:40])
        s["place"] = " ".join(str(s.get("place") or "").split()[:16])
        s["set"] = guess_set(s["place"])       # the nearest built-in place: only used by the offline drawn mode
        for who in CAST:
            c = s.get(who)
            if isinstance(c, str) and c.strip().lower() not in ("", "null", "none"):
                c = {"expr": c.strip().lower()}
            if not isinstance(c, dict):
                s[who] = None
                continue
            c["expr"] = c.get("expr") if c.get("expr") in art.EXPRESSIONS else "neutral"
            c["arms"] = c.get("arms") if c.get("arms") in art.ARMS else "down"
            c["pose"] = "flop" if c.get("pose") == "flop" or (c["expr"] == "sleepy" and not c.get("pose")) else "stand"
            c["extra"] = [e for e in (c.get("extra") or []) if e in art.EXTRAS][:2]
            c["look"] = c.get("look") if c.get("look") in art.LOOKS else "auto"
            s[who] = c
        s["bubbles"] = [{"who": b.get("who") if b.get("who") in CAST else "cat",
                         "kind": "thought" if b.get("kind") == "thought" else "speech",
                         "text": str(b.get("text", "")).strip()}
                        for b in (s.get("bubbles") or []) if isinstance(b, dict) and b.get("text")]
    plan["header"] = str(plan.get("header") or plan.get("title") or "").strip()
    return plan


# ---------------- writing ----------------
def _editor_plan(edited: dict) -> dict:
    """The editor's script, in whatever reasonable shape it came back: under "plan" (as JSON or as text that
    holds JSON), or the script itself without the wrapper. Raises if there is no usable script."""
    better = edited.get("plan") if isinstance(edited, dict) else None
    if isinstance(better, str):
        from .llm import _extract_json
        try:
            better = _extract_json(better)
        except Exception:
            better = None
    if not isinstance(better, dict) and isinstance(edited, dict) and isinstance(edited.get("scenes"), list):
        better = edited
    if not isinstance(better, dict):
        raise PlanError("the editor sent back no script")
    scenes = better.get("scenes")
    if not isinstance(scenes, list) or not scenes or not all(isinstance(x, dict) for x in scenes):
        raise PlanError("the editor's panels weren't in the right shape")
    return better


def write(themes: list[dict], history: list[dict], insights: dict, theme: dict | None = None) -> dict:
    """Draft -> check (one rewrite if needed) -> story editor -> check. Raises PlanError if no clean script."""
    theme = theme or choose_theme(themes, history, insights)
    print(f"[plan] adventure: {theme['id']} ({theme.get('selection_mode', 'manual')})")
    feedback, draft = "", None
    for attempt in range(2):
        draft = _clean(llm.chat_json(SYSTEM, _user_prompt(theme, history, insights, feedback), temperature=0.95))
        issues = problems(draft)
        if not issues:
            break
        feedback = "; ".join(issues)
        print(f"[plan] draft {attempt + 1} sent back: {feedback}")
    else:
        raise PlanError(f"script still broken after a rewrite: {feedback}")

    # the story editor: three goes. If its versions keep breaking our own rules, the draft (which passed them)
    # is used. Only if the editor can't be reached at all (an outside limit or outage) does this story stop.
    review, broke, outside = None, [], None
    for go in range(3):
        try:
            edited = llm.chat_json(EDITOR, json.dumps(draft, ensure_ascii=False), temperature=0.6)
            better = _editor_plan(edited)
            if not str(better.get("joke") or "").strip():
                better["joke"] = draft.get("joke")      # the editor forgot to copy it across
            better = _clean(better)
            issues = problems(better)
            if issues:
                raise PlanError(f"the editor's version broke the rules ({'; '.join(issues)})")
        except PlanError as e:          # our own rules: try again, then fall back to the draft
            broke.append(str(e)[:200])
            print(f"[plan] editor pass {go + 1}: {broke[-1]}")
            continue
        except Exception as e:          # Groq unreachable or out of allowance: stop this story
            outside = e
            print(f"[plan] editor pass {go + 1} couldn't reach the model ({str(e)[:200]})")
            break
        draft, review = better, {"verdict": edited.get("verdict", "improved"), "notes": edited.get("notes", "")}
        break
    if review is None:
        if outside is not None:
            raise RuntimeError(f"the story editor couldn't be reached: {outside}")
        review = {"verdict": "kept-draft", "notes": " / ".join(broke)}
        print("[plan] using the draft: the editor's versions broke the rules three times")
    return finalize(draft, theme, review)


def finalize(plan: dict, theme: dict | None = None, review: dict | None = None) -> dict:
    plan = _clean(plan)
    issues = problems(plan)
    if issues:
        raise PlanError("; ".join(issues))
    plan["theme"] = (theme or {}).get("id", plan.get("theme"))
    plan["idea"] = (theme or {}).get("idea", plan.get("idea"))
    plan["selection_mode"] = (theme or {}).get("selection_mode", "manual")
    plan["review"] = review or {}
    sets = [s["set"] for s in plan["scenes"]]
    plan["main_set"] = max(set(sets), key=sets.count)
    tags = [str(t).strip() for t in (plan.get("tags") or []) if str(t).strip()]
    plan["tags"] = list(dict.fromkeys(tags + BASE_TAGS))[:15]
    plan["description"] = f"{str(plan.get('description') or '').strip()}\n\n{C.CHANNEL_LINE}\n{HASHTAGS}".strip()
    return plan
