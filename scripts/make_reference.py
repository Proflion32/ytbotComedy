"""One-off: asks the image generator for clean reference pictures of Waffle and Crumbs (whole body, empty
paws, plain background), starting from the current ones. Pick the best and send it to replace the reference.

  CF_ACCOUNT_ID=... CF_API_TOKEN=... python scripts/make_reference.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bot import config, imagegen  # noqa: E402

REF = config.ASSETS_DIR / "reference"
STYLE = ("A children's storybook illustration drawn in soft wax crayon and watercolour on cream textured paper, "
         "with thick dark-brown crayon outlines and warm pastel colours. Keep exactly the art style and the "
         "character of the reference image.")
JOBS = {
    "waffle": (REF / "waffle.png",
               "Character reference picture of the puppy from the reference image: the same round white puppy with "
               "big floppy dark-brown ears, a dark-brown patch over one eye, pink cheeks, a short white tail and a "
               "red bandana. Whole body, standing on all fours, facing the viewer, both front legs and both back "
               "legs clearly visible, his paws empty, nothing in his paws, a calm happy smile. Alone in the "
               "middle of a plain cream background, nothing else in the picture. No words, no letters."),
    "crumbs": (REF / "crumbs.png",
               "Character reference picture of the cat from the reference image: the same small scruffy grey cat "
               "with a white muzzle and white paws, messy tufts of fur on her head, one folded ear and long "
               "whiskers. Whole body, sitting, facing the viewer, all four paws and her long grey tail clearly "
               "visible, an unimpressed expression. Alone in the middle of a plain cream background, nothing "
               "else in the picture. No words, no letters."),
}


def main():
    out = config.OUT_DIR / "reference_candidates"
    out.mkdir(parents=True, exist_ok=True)
    made = []
    for name, (ref, prompt) in JOBS.items():
        for v in range(4):
            target = out / f"{name}_{v + 1}.png"
            try:
                imagegen.generate(f"{STYLE} {prompt}", target, seed=500 + v, references=[ref])
                made.append(target)
                print(f"[ref] {target.name} done")
            except Exception as e:
                print(f"[ref] {target.name} FAILED: {e}")
    if not made:
        sys.exit(1)
    from PIL import Image
    tiles = [Image.open(p).convert("RGB").resize((400, 400)) for p in made]
    sheet = Image.new("RGB", (400 * 4, 400 * ((len(tiles) + 3) // 4)), "white")
    for k, t in enumerate(tiles):
        sheet.paste(t, ((k % 4) * 400, (k // 4) * 400))
    sheet.save(out / "all_candidates.jpg", quality=90)


if __name__ == "__main__":
    main()
