"""The Muse workflow: an AI reviewer looks at every panel and asks for redraws before the video is made.

  python muse.py draft                       # write a story and draw its panels into muse/draft/
  python muse.py redraw --panel 2 --picture "The dog ..." [--place "..."]   # redraw one panel
  python muse.py publish                     # voice, render and upload muse/draft/, then log it
  python muse.py request muse/request.json   # run whatever step that file asks for

Every step writes muse/status.md with what happened, so the reviewer can read the result from the repo.
See MUSE.md for the reviewer's instructions.
"""
import argparse
import datetime as dt
import json
import random
import shutil
import sys
import traceback
from pathlib import Path

from PIL import Image

from bot import config, imagegen, planner
from main import load_json, render_and_upload, save_plan, voice_panels, write_plan

ROOT = Path(__file__).resolve().parent
DRAFT = ROOT / "muse" / "draft"
STATUS = ROOT / "muse" / "status.md"
PLAN = DRAFT / "plan.json"


def panel_file(n: int) -> Path:
    return DRAFT / f"panel{n}.jpg"


def keep_panel(src: Path, n: int) -> None:
    Image.open(src).convert("RGB").save(panel_file(n), "JPEG", quality=95)


def write_review(plan: dict) -> None:
    """muse/draft/REVIEW.md: everything the reviewer needs to judge each panel."""
    lines = [f"# {plan['title']}", "", f"Joke: {plan.get('joke', '')}", ""]
    for n, s in enumerate(plan["scenes"], 1):
        check = plan["art_notes"][n - 1]
        bubbles = "; ".join(f"{b.get('who')}: {b.get('text')}" for b in s.get("bubbles") or []) or "none"
        lines += [f"## Panel {n}: panel{n}.jpg", "",
                  f"- Place: {s.get('place', '')}",
                  f"- Picture: {s.get('picture', '')}",
                  f"- Narration: {s.get('narration', '')}",
                  f"- Bubbles: {bubbles}",
                  f"- Automatic check: {'clean' if check == [] else 'could not run' if check is None else '; '.join(check)}",
                  f"- Redraws so far: {plan['redraws'][n - 1]}", ""]
    (DRAFT / "REVIEW.md").write_text("\n".join(lines))


def save_draft(plan: dict) -> None:
    plan["art"] = [str(panel_file(n).relative_to(ROOT)) for n in range(1, len(plan["scenes"]) + 1)]
    save_plan(plan, PLAN)
    write_review(plan)


def load_draft() -> dict:
    if not PLAN.exists():
        sys.exit("there is no draft in muse/draft/; run the draft step first")
    return json.loads(PLAN.read_text())


def draft(tries: int) -> str:
    history = load_json(config.HISTORY_FILE, [])
    insights = load_json(config.INSIGHTS_FILE, {})
    themes = load_json(config.THEMES_FILE, {}).get("themes", [])
    plan = write_plan(themes, history, insights)
    plan["made_by"] = "muse"
    out = config.OUT_DIR
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    imagegen.TRIES = tries
    paths = imagegen.make_panels(plan, out)
    shutil.rmtree(DRAFT, ignore_errors=True)
    DRAFT.mkdir(parents=True)
    for n, p in enumerate(paths, 1):
        keep_panel(Path(p), n)
    plan["redraws"] = [0] * len(paths)
    save_draft(plan)
    return f"drafted '{plan['title']}' with {len(paths)} panels; see muse/draft/REVIEW.md"


def redraw(n: int, picture: str | None, place: str | None) -> str:
    plan = load_draft()
    if not 1 <= n <= len(plan["scenes"]):
        sys.exit(f"panel {n} doesn't exist; the draft has {len(plan['scenes'])} panels")
    scene = plan["scenes"][n - 1]
    if picture:
        scene["picture"] = picture.strip()
    if place:
        scene["place"] = place.strip()
    out = config.OUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    trial = out / f"redraw_{n}.png"
    imagegen.generate(imagegen.panel_prompt(scene), trial, seed=random.randrange(100000))
    imagegen.tidy(trial)
    faults = imagegen.inspect(trial, scene)
    keep_panel(trial, n)
    plan["art_notes"][n - 1] = faults
    plan["redraws"][n - 1] += 1
    save_draft(plan)
    check = "clean" if faults == [] else "could not run" if faults is None else "; ".join(faults)
    return f"redrew panel {n} (redraw {plan['redraws'][n - 1]}); automatic check: {check}"


def publish() -> str:
    plan = load_draft()
    issues = planner.problems(plan)
    if issues:
        sys.exit("the draft's script has problems, fix plan.json first: " + "; ".join(issues))
    out = config.OUT_DIR
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    plan["art"] = [str(ROOT / a) for a in plan["art"]]
    plan["art_style"] = "generated"
    plan["art_checked"] = True       # the reviewer looked at every panel before asking for this step
    voiced = voice_panels(plan, out)
    history = load_json(config.HISTORY_FILE, [])
    vid = render_and_upload(plan, voiced, out, history)
    shutil.rmtree(DRAFT)
    return f"uploaded https://youtube.com/shorts/{vid} ({config.UPLOAD_PRIVACY}); the draft is cleared"


def run(step: str, panel: int | None, picture: str | None, place: str | None, tries: int) -> str:
    if step == "draft":
        return draft(tries)
    if step == "redraw":
        if not panel:
            sys.exit("redraw needs a panel number")
        return redraw(panel, picture, place)
    if step == "publish":
        return publish()
    sys.exit(f"unknown step '{step}'; use draft, redraw or publish")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["draft", "redraw", "publish", "request"])
    ap.add_argument("file", nargs="?", help="the request file, for the request step")
    ap.add_argument("--panel", type=int)
    ap.add_argument("--picture")
    ap.add_argument("--place")
    ap.add_argument("--tries", type=int, default=3, help="automatic tries per panel in the draft step")
    a = ap.parse_args()
    if a.step == "request":
        r = load_json(a.file or ROOT / "muse" / "request.json", {})
        a.step, a.panel, a.picture, a.place = r.get("step"), r.get("panel"), r.get("picture"), r.get("place")
        a.tries = int(r.get("tries") or a.tries)
    STATUS.parent.mkdir(exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    try:
        result = run(a.step, a.panel, a.picture, a.place, a.tries)
        STATUS.write_text(f"{stamp}: {a.step} done. {result}\n")
        print(f"[muse] {result}")
    except SystemExit as e:
        STATUS.write_text(f"{stamp}: {a.step} FAILED. {e}\n")
        raise
    except Exception as e:
        STATUS.write_text(f"{stamp}: {a.step} FAILED. {e}\n\n```\n{traceback.format_exc()[-1500:]}\n```\n")
        raise


if __name__ == "__main__":
    main()
