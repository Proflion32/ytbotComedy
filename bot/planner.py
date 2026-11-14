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
- {C.DOG_NAME}, the dog, is the narrator ("I"). Adventurous and endlessly optimistic. He makes plans, draws maps,
  packs properly and gives everything a grand name ("The Great Puddle Crossing"). Brave, a bit naive, takes
  the mission very seriously. He is never mean about {C.CAT_NAME}; he's baffled, patient and secretly impressed.
- {C.CAT_NAME}, the cat, is chaos. Untidy (crumbs, lost socks, a bag full of the wrong things), easily
  distracted, naps at the worst moment, eats the supplies, knocks things over, has total confidence and zero
  plan. She is unbothered by everything, speaks in short dry lines, and things somehow work out for her."""

SYSTEM = f"""You write "{C.CHANNEL_NAME}", a Shorts channel of soft pencil comics about a dog and a cat who go on
tiny adventures together. The dog narrates in first person, like a diary of the expedition.

{CHARACTERS}

Story rules:
- Each story is ONE small adventure with a clear goal stated in panel 1 (no greetings). {C.DOG_NAME}'s plan meets
  {C.CAT_NAME}'s chaos, it escalates, and the LAST panel is the payoff: her chaos accidentally saves the day,
  the plan fails in a funny way, or the "treasure" turns out to be something small and sweet. End on a laugh
  or a warm beat, never a moral.
- It should be funny, not just cute: the comedy is the gap between his serious expedition and her chaos.
  Be specific (what exactly did she pack? what exactly went wrong?). Small stakes, treated as epic.
- Short and spoken: {MIN_WORDS}-{MAX_WORDS} narration words in total, at most {PANEL_WORDS} per panel, short
  sentences, the funny word at the end of the sentence. He calls her {C.CAT_NAME}.
- Bubbles show what someone SAYS (speech) or THINKS (thought); max {BUBBLE_WORDS} words, max 2 per panel.
  Bubbles and narration must not repeat each other. {C.CAT_NAME}'s lines are short and deadpan.
- Gentle and family-friendly: nobody gets hurt, nothing scary, no real brands, people, shows or songs.
- The pictures must match the words: choose expressions, poses and props that act out each panel.

Drawing vocabulary (use ONLY these values):
- set (where the panel happens): {", ".join(SETS)}. Move between places as the adventure moves, but don't
  change place every panel. "lake" puts them in a little boat. "camp" has a tent and campfire at night.
  "map" is a close-up of {C.DOG_NAME}'s hand-drawn map instead of the characters: give "labels": up to 3 short
  labels (max {LABEL_WORDS} words each) in route order, e.g. ["Home", "Scary pond", "Treasure"].
- dog / cat: {{"expr": ..., "arms": ..., "pose": "stand"|"flop", "extra": [...], "look": "auto"|"front"|"away"}}
  or null if they're not in the panel. "flop" = lying flat on their tummy (napping, exhausted, refusing to move).
  expr: {", ".join(EXPRESSIONS)}
  arms (a paw gesture, or something they're holding): {", ".join(ARMS)}
  extra (0-2 reaction marks): {", ".join(art.EXTRAS)} ("dust" = a cloud of mess around them)
- tone (how he reads the panel): {", ".join(C.TONES)}
- You may put ONE sound in the whole script, inside the narration, exactly as written: {", ".join(f"[{s}]" for s in C.SOUNDS)}

Return JSON:
{{"title": "the adventure's name, under 50 characters, e.g. 'The Great Puddle Crossing'",
  "description": "one funny line for the YouTube description",
  "tags": ["5-8 search tags"],
  "scenes": [{{"set": "...", "dog": {{...}}, "cat": {{...}}, "bubbles": [{{"who": "cat", "kind": "speech",
  "text": "..."}}], "narration": "...", "tone": "..."}}]}}"""

EDITOR = f"""You are the story editor of "{C.CHANNEL_NAME}", a family-friendly Shorts channel of soft pencil comics
about a dog and a cat on tiny adventures, narrated by the dog. You get a draft script. Make it funnier and
tighter, then return it in the same JSON format.

{CHARACTERS}

Check, and fix in place:
- Are they in character? He plans and narrates earnestly; she causes the chaos and stays unbothered. If the
  draft is only cute and nothing goes wrong, add the thing that goes wrong.
- Is there a clear goal in panel 1 and a real payoff in the last panel (a twist, not a summary or a moral)?
  Is the funniest word at the end of its sentence?
- Cut filler; every sentence should be easy to say aloud in one breath. Keep it {MIN_WORDS}-{MAX_WORDS} words.
- Do bubbles and narration repeat each other? The bubble is what's said; the narration is his take.
- Gentle: nobody hurt, nothing scary or mean, no real brands or people.
- Pictures: do the expressions, poses, props and reaction marks act out each panel? Use only these values.
  sets: {", ".join(SETS)} | expr: {", ".join(EXPRESSIONS)} | arms: {", ".join(ARMS)}
  pose: stand, flop | extra: {", ".join(art.EXTRAS)} | tone: {", ".join(C.TONES)}

Return {{"verdict": "kept" | "improved", "notes": "one line on what you changed", "plan": {{...the full script...}}}}"""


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
        if s.get("set") not in SETS:
            out.append(f"panel {i} set '{s.get('set')}' isn't one of {SETS}")
        if s.get("set") == "map":
            for label in s.get("labels") or []:
                if len(str(label).split()) > LABEL_WORDS:
                    out.append(f"panel {i} map label '{label}' is over {LABEL_WORDS} words")
        elif not any(isinstance(s.get(w), dict) for w in CAST):
            out.append(f"panel {i} has nobody in it")
        seen_cat = seen_cat or isinstance(s.get("cat"), dict)
        for b in s.get("bubbles") or []:
            if len(str(b.get("text", "")).split()) > BUBBLE_WORDS:
                out.append(f"panel {i} bubble '{b.get('text')}' is over {BUBBLE_WORDS} words")
            if b.get("who") in CAST and not isinstance(s.get(b["who"]), dict):
                out.append(f"panel {i} bubble is said by the {b['who']}, who isn't drawn in that panel")
        if len(s.get("bubbles") or []) > 2:
            out.append(f"panel {i} has more than 2 bubbles")
    if scenes and not seen_cat:
        out.append("the cat never appears; she should be in most panels")
    if scenes and not MIN_WORDS <= words <= MAX_WORDS:
        out.append(f"narration is {words} words in total; aim for {MIN_WORDS}-{MAX_WORDS}")
    sounds = re.findall(r"\[([^\]]*)\]", " ".join(str(s.get("narration", "")) for s in scenes))
    if len(sounds) > 1:
        out.append("more than one [sound] in the script")
    m = HARSH.search(json.dumps(plan, ensure_ascii=False))
    if m:
        out.append(f"'{m.group(0)}' is too harsh for this channel; keep it gentle")
    return out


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
        for who in CAST:
            c = s.get(who)
            if not isinstance(c, dict) or s.get("set") == "map":
                s[who] = None
                continue
            c["expr"] = c.get("expr") if c.get("expr") in art.EXPRESSIONS else "neutral"
            c["arms"] = c.get("arms") if c.get("arms") in art.ARMS else "down"
            c["pose"] = c.get("pose") if c.get("pose") in art.POSES else "stand"
            if s.get("set") == "lake":
                c["pose"] = "stand"          # nobody lies down in the boat
            c["extra"] = [e for e in (c.get("extra") or []) if e in art.EXTRAS][:2]
            c["look"] = c.get("look") if c.get("look") in art.LOOKS else "auto"
        s["bubbles"] = [{"who": b.get("who") if b.get("who") in CAST else "cat",
                         "kind": "thought" if b.get("kind") == "thought" else "speech",
                         "text": str(b.get("text", "")).strip()}
                        for b in (s.get("bubbles") or []) if isinstance(b, dict) and b.get("text")]
        if s.get("set") == "map":
            s["bubbles"] = []
            s["labels"] = [str(x).strip() for x in (s.get("labels") or []) if str(x).strip()][:3]
    plan["header"] = str(plan.get("header") or plan.get("title") or "").strip()
    return plan


# ---------------- writing ----------------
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

    try:
        edited = llm.chat_json(EDITOR, json.dumps(draft, ensure_ascii=False), temperature=0.6)
        better = _clean(edited.get("plan") or {})
        issues = problems(better)
        if issues:
            print(f"[plan] editor's version broke the rules ({'; '.join(issues)}); keeping the draft")
            review = {"verdict": "kept-draft", "notes": "; ".join(issues)}
        else:
            draft, review = better, {"verdict": edited.get("verdict", "improved"), "notes": edited.get("notes", "")}
    except Exception as e:   # the editor is a bonus; a clean draft is still a video
        print(f"[plan] editor pass failed ({e}); keeping the draft")
        review = {"verdict": "editor-failed", "notes": str(e)[:200]}
    return finalize(draft, theme, review)


def finalize(plan: dict, theme: dict | None = None, review: dict | None = None) -> dict:
    plan = _clean(plan)
    issues = problems(plan)
    if issues:
        raise PlanError("; ".join(issues))
    plan["theme"] = (theme or {}).get("id", plan.get("theme"))
    plan["selection_mode"] = (theme or {}).get("selection_mode", "manual")
    plan["review"] = review or {}
    sets = [s["set"] for s in plan["scenes"]]
    plan["main_set"] = max(set(sets), key=sets.count)
    tags = [str(t).strip() for t in (plan.get("tags") or []) if str(t).strip()]
    plan["tags"] = list(dict.fromkeys(tags + BASE_TAGS))[:15]
    plan["description"] = f"{str(plan.get('description') or '').strip()}\n\n{C.CHANNEL_LINE}\n{HASHTAGS}".strip()
    return plan
