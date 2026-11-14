"""Try the image generator: makes the sample story's panels from the logo's characters and saves them in
out/test_images/ with a contact sheet, so you can judge whether Waffle and Crumbs stay consistent.

  CF_ACCOUNT_ID=... CF_API_TOKEN=... python scripts/test_images.py            # 4 panels, cheap model
  ... python scripts/test_images.py --compare                                  # plus 1 with the big model
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bot import config, imagegen  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default=str(config.ROOT / "sample_plan.json"))
    ap.add_argument("--compare", action="store_true", help="also make panel 2 with the larger FLUX.2 dev model")
    ap.add_argument("--variations", type=int, default=1, help="pictures per panel (different seeds)")
    args = ap.parse_args()
    out = config.OUT_DIR / "test_images"
    out.mkdir(parents=True, exist_ok=True)
    scenes = json.loads(Path(args.plan).read_text())["scenes"]
    jobs = [(f"panel{i + 1}_v{v + 1}_klein.png", s, imagegen.KLEIN, 100 + v)
            for i, s in enumerate(scenes) for v in range(args.variations)]
    if args.compare:
        jobs.append(("panel2_dev.png", scenes[1], imagegen.DEV, 100))
    made, failed = [], 0
    for name, scene, model, seed in jobs:
        prompt = imagegen.panel_prompt(scene)
        (out / (name[:-4] + ".txt")).write_text(prompt)
        try:
            made.append(imagegen.generate(prompt, out / name, model=model, seed=seed))
            print(f"[image] {name} done")
        except Exception as e:
            failed += 1
            print(f"[image] {name} FAILED: {e}")
    if made:
        from PIL import Image
        tiles = [Image.open(p).convert("RGB").resize((512, 512)) for p in made]
        sheet = Image.new("RGB", (512 * len(tiles), 512), "white")
        for k, t in enumerate(tiles):
            sheet.paste(t, (k * 512, 0))
        sheet.save(out / "all_panels.jpg", quality=90)
    print(f"[image] {len(made)} made, {failed} failed -> {out}")
    if not made:
        sys.exit(1)


if __name__ == "__main__":
    main()
