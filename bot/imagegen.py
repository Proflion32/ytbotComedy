"""Panels made by an image generator instead of drawn in code (experimental).

Cloudflare Workers AI's FLUX.2 models take reference pictures, so every panel is generated from the same
pictures of Waffle and Crumbs (cut from the channel logo, in assets/reference/) to keep them looking the same.
Free allowance: 10,000 "neurons" a day. FLUX.2 klein 4B costs roughly 110 per picture; FLUX.2 dev roughly 4,700.
"""
import base64
import json
from pathlib import Path

import requests

from . import config

C = config
API = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"
KLEIN, DEV = "@cf/black-forest-labs/flux-2-klein-4b", "@cf/black-forest-labs/flux-2-dev"
REFERENCES = ["waffle.png", "crumbs.png", "logo.png"]   # 0, 1: the clean reference sheet; 2: the two-armed logo

# These four pieces are word for word what the first test run used, which gave the most consistent characters.
# Longer, stricter versions (lists of things NOT to draw, extra detail about the eye patch) made it worse: the
# small model started giving both animals the patch and bandana. Change one thing at a time and test it with
# Actions -> test-images before trusting it.
STYLE = ("A children's storybook illustration drawn in soft wax crayon and watercolour on cream textured paper, "
         "with thick dark-brown crayon outlines, warm pastel colours and cute chubby characters. "
         "Keep exactly the art style and the two characters of the reference images.")
DOG = ("The dog (the dog in image 0): a round white puppy with big floppy dark-brown ears, a dark-brown "
       "patch over one eye, a small black nose, pink cheeks, a short white tail and a red bandana tied round his neck")
CAT = ("The cat (the cat in image 1): a small scruffy grey cat with a white muzzle and white paws, messy "
       "tufts of fur on her head, one folded ear, pink inner ears and long whiskers")
ENDING = "Square picture filling the whole frame. No words, no letters, no speech bubbles, no border, no logo."

PLACES = {
    "home": "inside a cosy living room with a window, a rug and a small messy pile of toys in one corner",
    "kitchen": "in a cosy kitchen with a counter, shelves of jars, a steaming pot and spilt flour",
    "forest": "in a sunny pine forest clearing with grass and bushes",
    "beach": "on a sandy beach with gentle blue waves, a sandcastle and a bright sun",
    "mountain": "on a grassy hillside in front of two snow-capped mountains, a small red flag on one peak",
    "camp": "at a campsite at night with a yellow tent, a small campfire, a crescent moon and stars",
    "lake": "sitting together in a small wooden rowing boat on a calm blue lake with reeds",
    "market": "at an outdoor market with a striped fruit stall and colourful bunting",
    "snow": "on snowy hills with a snowman, a pine tree and falling snowflakes",
    "rain": "on a rainy street under grey clouds, with puddles on the ground",
    "cave": "at the mouth of a dark cave with stalactites and a few blue crystals",
    "map": "A close-up of a hand-drawn treasure map on old parchment: a little house, a dotted route past "
           "a pond and pine trees, and a red X. No characters.",
}
FEELINGS = {
    "neutral": "calm", "happy": "happy, mouth open in a big smile", "excited": "thrilled, eyes sparkling",
    "proud": "proud, eyes closed and smiling", "determined": "determined, brows down", "mischief": "smug and sly",
    "annoyed": "unimpressed, eyes half closed", "shocked": "shocked, eyes wide and mouth open", "sad": "sad",
    "crying": "crying big tears", "sleepy": "asleep, eyes closed", "nervous": "nervous, with a sweat drop",
    "dizzy": "dizzy",
}
DOING = {
    "down": "standing", "up": "with both paws up in the air", "point": "pointing ahead", "wave": "waving a paw",
    "facepalm": "with a paw over their face", "crossed": "with arms crossed", "map": "holding up a treasure map",
    "snack": "holding a big cookie with a bite taken out", "camera": "holding a camera",
    "yarn": "holding a red ball of yarn", "flashlight": "holding a flashlight", "rod": "holding a fishing rod",
    "umbrella": "holding a red umbrella", "marshmallow": "toasting a marshmallow on a stick",
    "flower": "holding a pink flower", "flag": "holding a small red flag",
}


def unname(text: str) -> str:
    """The characters' names never go to the image generator: given "Crumbs", it sometimes writes the word on
    a bucket or signs it in a corner (short-18). The script's "Waffle" and "Crumbs" become "the dog"/"the cat"."""
    import re
    for name, plain in ((C.DOG_NAME, "the dog"), (C.CAT_NAME, "the cat")):
        text = re.sub(rf"\b{re.escape(name)}['’]s\b", plain + "'s", text)
        text = re.sub(rf"\b{re.escape(name)}\b", plain, text)
    return re.sub(r"(^|[.!?]\s+)the (dog|cat)", lambda m: f"{m.group(1)}The {m.group(2)}", text)


def panel_prompt(scene: dict) -> str:
    """Turns one panel of a script into a description for the image generator: the place and the picture as
    the script describes them, plus how each character looks (so they stay themselves) and their mood."""
    place = unname(str(scene.get("place") or "").strip().rstrip(".")) or PLACES.get(scene.get("set"), PLACES["home"])
    picture = unname(str(scene.get("picture") or "").strip().rstrip("."))
    who = [f"{look}, looking {FEELINGS.get(scene[name].get('expr'), 'calm').split(',')[0]}"
           for name, look in (("dog", DOG), ("cat", CAT)) if isinstance(scene.get(name), dict)]
    side = " The dog is on the left and the cat is on the right, full bodies visible." if len(who) == 2 else ""
    cast = f" {'. '.join(who)}.{side}" if who else " There are no animals in this picture."
    action = f" What is happening: {picture}." if picture else ""
    return f"{STYLE} The scene: {place}.{cast}{action} {ENDING}"


def tidy(path: Path, size: int = 960) -> Path:
    """Trims any plain paper margin the generator left round the picture and makes it exactly size x size."""
    import numpy as np
    from PIL import Image
    im = Image.open(path).convert("RGB")
    a = np.asarray(im, float)
    h, w = a.shape[:2]
    grey = a.mean(axis=2)

    def margin(lines):   # how many rows/columns from this edge are flat, pale paper
        n = 0
        for line in lines[: int(0.14 * len(lines))]:
            if line.std() < 9 and line.mean() > 215:
                n += 1
            else:
                break
        return n

    top, bottom = margin(grey), margin(grey[::-1])
    left, right = margin(grey.T), margin(grey.T[::-1])
    trim = max(top, bottom, left, right)
    if trim > 3:
        trim += 4
        im = im.crop((trim, trim, w - trim, h - trim))
    im.resize((size, size), Image.LANCZOS).save(path)
    return path


CHECK = """You are checking a children's-book illustration against its brief. Look carefully and answer in JSON:
{"dogs": how many dogs are in the picture, "cats": how many cats are in the picture,
 "dog_faces": how many dog faces you can see, "cat_faces": how many cat faces you can see,
 "dog_eye_patches": how many of the dog's eyes are covered by a dark eye patch (0, 1 or 2; 0 if no dog),
 "bodies_ok": true only if every animal has exactly one head and one face, the normal number of legs and paws,
   and no merged, doubled, floating or missing body parts,
 "body_problem": if not, a few words on what is wrong (for example "the dog has two faces"),
 "clothes": true if the dog wears anything other than his red bandana, or the cat wears anything at all
   (a bandana, collar, bow, hat, shoes, glasses),
 "cat_grey": true if the cat's fur is grey (with a white muzzle and paws), false if it is another colour,
 "people": how many humans or living human-like figures you see (a child, a man, a woman); a statue or toy
   that clearly looks like an object doesn't count,
 "writing": true if the picture contains any written words or letters}"""

MATCH = """
The brief for this picture says: "{picture}"
Waffle is the white dog and Crumbs is the grey cat. Also answer in the same JSON:
 "matches": false only if the main action of the brief is missing, or it is happening to the wrong animal.
   Ignore props, background objects and small details (a pot instead of a gnome still matches),
 "mismatch": if not, a few words on what is wrong (for example "the sock is on the dog, not the cat")
Something the brief says an animal wears or holds does not count as clothes."""


PERSON_WORDS = __import__("re").compile(
    r"\b(person|people|man|woman|men|women|child|children|kid|kids|boy|girl|baby|farmer|chef|grandma|grandpa|"
    r"owner|human|humans|crowd)\b", __import__("re").I)   # a brief that asks for a person may show one


def check_prompt(scene: dict) -> str:
    """The question for the vision model: the usual character checks, plus, when the panel describes what is
    happening, whether the picture actually shows it happening to the right character."""
    picture = str(scene.get("picture") or "").strip().replace('"', "'")
    return CHECK + (MATCH.replace("{picture}", picture) if picture else "")


CHECK_GAP_S = 20          # Groq's free vision limit is 7,000 input tokens a minute; one check uses ~2,000
CHECK_TOKENS = 900        # answer length; the free limit is 1,000 output tokens a minute
_last_check = [0.0]


def _ask_vision(payload: dict) -> "requests.Response":
    """One check request, spaced out from the last one, waiting and retrying if Groq says the minute's
    allowance is used up. Thinking is switched off when the model allows it, so the short answer fits."""
    import time
    from . import keys
    r = None
    for attempt in range(4):
        wait = CHECK_GAP_S - (time.time() - _last_check[0])
        if wait > 0:
            time.sleep(wait)
        _last_check[0] = time.time()
        r = requests.post("https://api.groq.com/openai/v1/chat/completions", timeout=90,
                          headers={"Authorization": f"Bearer {keys.current('vision')}"}, json=payload)
        if r.status_code == 400 and "reasoning" in r.text.lower() and "reasoning_effort" in payload:
            payload = {k: v for k, v in payload.items() if k != "reasoning_effort"}   # model can't switch it off
            continue
        if r.status_code != 429:
            return r
        try:
            pause = float(r.headers.get("retry-after", 0))
        except ValueError:
            pause = 0
        pause = min(max(pause, 15), 65)
        print(f"[art] vision check rate-limited; waiting {pause:.0f}s and trying again")
        time.sleep(pause)
    return r


def inspect(path: Path, scene: dict) -> list[str] | None:
    """Has a vision model look at a generated picture and lists what's wrong with it (an extra cat, Waffle's
    eye patch missing or doubled, a broken body or extra face, clothes, writing, or the panel's action not
    shown). Returns None if the check itself couldn't be done."""
    import io
    from PIL import Image
    try:
        buf = io.BytesIO()
        Image.open(path).convert("RGB").resize((640, 640)).save(buf, "JPEG", quality=85)
        data = base64.b64encode(buf.getvalue()).decode()
        r = _ask_vision({"model": C.VISION_MODEL, "temperature": 0, "max_completion_tokens": CHECK_TOKENS,
                         "reasoning_effort": "none",
                         "messages": [{"role": "user", "content": [
                             {"type": "text", "text": check_prompt(scene)},
                             {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}}]}]})
        if not r.ok:
            raise RuntimeError(f"{r.status_code}: {r.text[:200]}")
        from .llm import _extract_json      # copes with the model thinking aloud before its answer
        seen = _extract_json(r.json()["choices"][0]["message"].get("content") or "")
        if not isinstance(seen, dict):
            return None
    except Exception as e:
        print(f"[art] couldn't check the picture ({str(e)[:300]}); it counts as unchecked")
        return None
    want_dog, want_cat = int(isinstance(scene.get("dog"), dict)), int(isinstance(scene.get("cat"), dict))
    faults = []
    if seen.get("bodies_ok") is not True:
        faults.append(f"body drawn wrong: {str(seen.get('body_problem') or 'heads, faces or limbs are off')[:120]}")
    if seen.get("dog_faces", want_dog) != want_dog:
        faults.append(f"{seen.get('dog_faces')} dog faces instead of {want_dog}")
    if seen.get("cat_faces", want_cat) != want_cat:
        faults.append(f"{seen.get('cat_faces')} cat faces instead of {want_cat}")
    if seen.get("dogs") != want_dog:
        faults.append(f"{seen.get('dogs')} dogs instead of {want_dog}")
    if seen.get("cats") != want_cat:
        faults.append(f"{seen.get('cats')} cats instead of {want_cat}")
    if want_dog and seen.get("dogs") == 1 and seen.get("dog_eye_patches") != 1:
        faults.append(f"Waffle has {seen.get('dog_eye_patches')} eye patches instead of 1")
    if want_cat and seen.get("cat_grey") is False:
        faults.append("the cat isn't grey")
    if (seen.get("people") or 0) and not PERSON_WORDS.search(str(scene.get("picture") or "")):
        n = seen.get("people")
        faults.append("a person in the picture" if n == 1 else f"{n} people in the picture")
    if seen.get("clothes"):
        faults.append("someone is wearing clothes")
    if seen.get("writing"):
        faults.append("there is writing in the picture")
    if scene.get("picture") and seen.get("matches") is False:
        faults.append(f"doesn't show the story: {str(seen.get('mismatch') or 'the action is wrong')[:120]}")
    return faults


TRIES = 5     # pictures made per panel at most; the first one that is checked and has nothing wrong is used

# how bad each kind of fault is when choosing the best of the tries (a broken body or an extra animal is far
# worse than a missed eye patch, which is worse than a prop that doesn't match the story)
SEVERITY = (("body drawn wrong", 10), ("faces instead of", 10), ("dogs instead of", 10), ("cats instead of", 10),
            ("in the picture", 5), ("eye patches", 3), ("wearing clothes", 3), ("isn't grey", 3), ("writing", 3),
            ("doesn't show the story", 1))


def badness(faults: list[str]) -> int:
    return sum(next((w for key, w in SEVERITY if key in f), 3) for f in faults)


class ArtRejected(RuntimeError):
    """A panel couldn't be drawn or checked at all (an outside service refused or was down): nothing is posted."""


def keep_evidence(plan: dict, out_dir: Path, picture: Path, panel: int, attempt: int,
                  faults: list[str] | None) -> None:
    """Saves a small JPEG of every try in out/tries/ (uploaded with the run, even when nothing is posted) and
    notes in plan["art_tries"] what the check said about it, so a rejected picture can be looked at later."""
    from PIL import Image
    try:
        folder = out_dir / "tries"
        folder.mkdir(exist_ok=True)
        name = f"panel{panel}_try{attempt}.jpg"
        Image.open(picture).convert("RGB").resize((640, 640)).save(folder / name, "JPEG", quality=85)
        plan.setdefault("art_tries", []).append(
            {"panel": panel, "try": attempt, "file": f"tries/{name}",
             "check": "couldn't be checked" if faults is None else (faults or "clean")})
    except Exception as e:      # evidence is a bonus; never let it stop a video
        print(f"[art] couldn't keep a copy of panel {panel} try {attempt} ({e})")


def make_panels(plan: dict, out_dir: Path) -> list[str]:
    """One generated picture per panel. Each picture is checked by a vision model and redone (up to TRIES
    times) until one is checked and has nothing wrong. If none comes out clean, the checked try with the least
    serious faults is used. The run only stops (nothing posted) when an outside service gets in the way: the
    generator refuses or is down for every try, or the check can't look at any of the tries."""
    import shutil
    import time
    if not (C.CF_ACCOUNT_ID and C.CF_API_TOKEN):
        raise RuntimeError("the CF_ACCOUNT_ID and CF_API_TOKEN secrets are not set")
    seed = sum(map(ord, plan.get("title", ""))) % 100000
    paths, notes = [], []
    for i, scene in enumerate(plan["scenes"]):
        target, error, best, unchecked = out_dir / f"art_{i:02d}.png", None, None, 0   # best = (score, faults, path)
        for attempt in range(TRIES):
            trial = out_dir / f"art_{i:02d}_try{attempt + 1}.png"
            try:
                generate(panel_prompt(scene), trial, seed=seed + i + 1000 * attempt)
                tidy(trial)
            except Exception as e:
                error = e
                print(f"[art] panel {i + 1} try {attempt + 1}: couldn't be generated ({str(e)[:200]})")
                time.sleep(8 * (attempt + 1))
                continue
            faults = inspect(trial, scene)
            keep_evidence(plan, out_dir, trial, i + 1, attempt + 1, faults)
            if faults is None:
                unchecked += 1
                print(f"[art] panel {i + 1} try {attempt + 1}: couldn't be checked; trying another picture")
                continue
            if best is None or badness(faults) < best[0]:
                best = (badness(faults), faults, trial)
            if not faults:    # checked and nothing wrong
                break
            print(f"[art] panel {i + 1} try {attempt + 1}: {'; '.join(faults)}; trying again")
        if best is None:
            why = (f"the picture check couldn't run ({unchecked} pictures unchecked)" if unchecked
                   else f"the generator failed every time (last error: {error})")
            raise ArtRejected(f"panel {i + 1}: {why}")
        shutil.copy(best[2], target)
        paths.append(str(target))
        notes.append(best[1])
        still = f" (best of {TRIES}, still: {'; '.join(best[1])})" if best[1] else ""
        print(f"[art] panel {i + 1}/{len(plan['scenes'])} ready{still}")
    plan["art_notes"] = notes
    plan["art_checked"] = True        # every picture used was looked at by the check (faults are in art_notes)
    return paths


def generate(prompt: str, out: Path, model: str = KLEIN, size: int = 1024, seed: int | None = None,
             references: list[Path] | None = None) -> Path:
    """Asks Cloudflare for one picture and saves it. Raises with Cloudflare's own message if it refuses."""
    account, token = C.CF_ACCOUNT_ID, C.CF_API_TOKEN
    if not account or not token:
        raise RuntimeError("CF_ACCOUNT_ID and CF_API_TOKEN are not set")
    refs = references if references is not None else [C.ASSETS_DIR / "reference" / r for r in REFERENCES]
    fields = {"prompt": (None, prompt), "width": (None, str(size)), "height": (None, str(size))}
    if seed is not None:
        fields["seed"] = (None, str(seed))
    if model == DEV:
        fields["steps"] = (None, "25")
    for k, ref in enumerate(refs[:4]):
        fields[f"input_image_{k}"] = (ref.name, ref.read_bytes(), "image/png")
    r = requests.post(API.format(account=account, model=model), headers={"Authorization": f"Bearer {token}"},
                      files=fields, timeout=300)
    kind = r.headers.get("content-type", "")
    if r.ok and kind.startswith("image/"):
        out.write_bytes(r.content)
        return out
    try:
        body = r.json()
    except ValueError:
        raise RuntimeError(f"Cloudflare {r.status_code}: {r.text[:300]}")
    image = (body.get("result") or {}).get("image") if isinstance(body.get("result"), dict) else body.get("image")
    if not r.ok or not image:
        errors = "; ".join(str(e.get("message", e)) for e in body.get("errors") or []) or json.dumps(body)[:300]
        raise RuntimeError(f"Cloudflare {r.status_code}: {errors}")
    out.write_bytes(base64.b64decode(image))
    return out
