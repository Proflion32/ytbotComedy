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
REFERENCES = ["waffle.png", "crumbs.png"]     # sent as image 0 and image 1

STYLE = ("A children's storybook illustration drawn in soft wax crayon and watercolour on cream textured paper, "
         "with thick dark-brown crayon outlines, bright warm pastel colours and cute chubby characters. "
         "Keep exactly the art style and the two characters of the reference images.")
DOG = ("Waffle the dog (the dog in image 0): a round puppy with an all-white body and legs, big floppy dark-brown "
       "ears, exactly one dark-brown patch covering one eye while the other eye is a plain black dot on white fur, "
       "a small black nose, pink cheeks, and a red bandana tied round his neck. He wears nothing else: no "
       "trousers, no shoes, no glasses")
CAT = ("Crumbs the cat (the cat in image 1): a small scruffy grey cat with a white muzzle and white paws, messy "
       "tufts of fur on her head, one folded ear, pink inner ears and long whiskers. She wears no clothes")
ENDING = ("The picture fills the whole square frame right to the edges, with no margin and no border. "
          "No words, no letters, no speech bubbles, no logo.")
NO_MAP = "He is not holding a map"
MARKS = {"sweat": "a sweat drop beside the head", "anger": "a small red anger mark on the head",
         "zzz": "sleepy z marks floating above", "question": "a question mark floating above",
         "exclaim": "an exclamation mark floating above", "heart": "a small red heart floating above",
         "sparkle": "little yellow sparkles around", "music": "a music note floating beside",
         "dust": "a cloud of dust and mess around the feet"}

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


def panel_prompt(scene: dict) -> str:
    """Turns one panel of a script into a description for the image generator: the place and the picture as
    the script describes them, plus how each character looks (so they stay themselves) and their mood."""
    place = str(scene.get("place") or "").strip().rstrip(".") or PLACES.get(scene.get("set"), PLACES["home"])
    picture = str(scene.get("picture") or "").strip().rstrip(".")
    who = []
    for name, look in (("dog", DOG), ("cat", CAT)):
        c = scene.get(name)
        if not isinstance(c, dict):
            continue
        line = f"{look}, looking {FEELINGS.get(c.get('expr'), 'calm')}"
        if name == "dog" and "map" not in picture.lower():
            line += f". {NO_MAP}"     # the reference picture shows him with one, and it creeps in otherwise
        who.append(line)
    if not who:
        cast = " No animals or characters in this picture."
    else:
        cast = " " + ". ".join(who) + "."
        cast += " Waffle is on the left and Crumbs is on the right, full bodies visible." if len(who) == 2 else ""
    action = f" What is happening: {picture}." if picture else ""
    return f"{STYLE} The place: {place}.{cast}{action} {ENDING}"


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


def make_panels(plan: dict, out_dir: Path) -> list[str]:
    """One generated picture per panel. Raises if any panel can't be made after three tries: there is no
    second style to fall back on, so the run stops and the next scheduled run tries again."""
    import time
    if not (C.CF_ACCOUNT_ID and C.CF_API_TOKEN):
        raise RuntimeError("the CF_ACCOUNT_ID and CF_API_TOKEN secrets are not set")
    seed = sum(map(ord, plan.get("title", ""))) % 100000
    paths = []
    for i, scene in enumerate(plan["scenes"]):
        target, error = out_dir / f"art_{i:02d}.png", None
        for attempt in range(3):
            try:
                generate(panel_prompt(scene), target, seed=seed + i + 1000 * attempt)
                tidy(target)
                break
            except Exception as e:
                error = e
                time.sleep(8 * (attempt + 1))
        else:
            raise RuntimeError(f"panel {i + 1} couldn't be generated: {error}")
        paths.append(str(target))
        print(f"[art] panel {i + 1}/{len(plan['scenes'])} generated")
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
