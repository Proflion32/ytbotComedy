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
REFERENCES = ["waffle.png", "crumbs.png", "both.png"]     # sent as image 0, image 1, image 2

STYLE = ("A children's storybook illustration drawn in soft wax crayon and watercolour on cream textured paper, "
         "with thick dark-brown crayon outlines, warm pastel colours and cute chubby characters. "
         "Keep exactly the art style and the two characters of the reference images.")
DOG = ("Waffle the dog (the dog in image 0): a round white puppy with big floppy dark-brown ears, a dark-brown "
       "patch over one eye, a small black nose, pink cheeks and a red bandana tied round his neck")
CAT = ("Crumbs the cat (the cat in image 1): a small scruffy grey cat with a white muzzle and white paws, messy "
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


def panel_prompt(scene: dict) -> str:
    """Turns one panel of a script into a description for the image generator."""
    kind = scene.get("set")
    if kind == "map":
        return f"{STYLE} {PLACES['map']} {ENDING}"
    who = []
    for name, look in (("dog", DOG), ("cat", CAT)):
        c = scene.get(name)
        if not isinstance(c, dict):
            continue
        doing = "lying flat on the tummy" if c.get("pose") == "flop" else DOING.get(c.get("arms"), "standing")
        who.append(f"{look}, {doing}, looking {FEELINGS.get(c.get('expr'), 'calm')}")
    side = " Waffle is on the left and Crumbs is on the right, full bodies visible." if len(who) == 2 else ""
    return f"{STYLE} The scene: {PLACES.get(kind, PLACES['home'])}. {'. '.join(who)}.{side} {ENDING}"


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
