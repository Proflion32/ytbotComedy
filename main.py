"""Daily run: learn from past videos -> write -> voice -> draw -> assemble -> upload -> log.

  python main.py                     # full run (needs all secrets)
  python main.py --dry-run           # everything except upload / history update
  python main.py --plan sample_plan.json --dry-run   # skip the AI, render a saved script
  python main.py --once-a-day        # what the schedule runs: does nothing if today's video is already up
"""
import argparse
import datetime as dt
import json
import math
import shutil
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from bot import analytics, assemble, config, planner, scenes, tts


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def shift_words(words, offset):
    return [{**w, "start": None if w.get("start") is None else w["start"] + offset,
             "end": None if w.get("end") is None else w["end"] + offset} for w in words]


def today():
    return dt.datetime.now(ZoneInfo(config.TIMEZONE)).date().isoformat()


def write_plan(themes, history, insights):
    """The AI invents today's adventure itself, shown everything already made; the starter list is the backup.
    An adventure that won't come out clean gets swapped for another one."""
    fresh = planner.invent_theme(themes, history)
    tried = []
    for attempt in range(3):
        pool = [t for t in themes if t["id"] not in tried] or themes
        theme = fresh if fresh and attempt == 0 else planner.choose_theme(pool, history, insights)
        try:
            return planner.write(themes, history, insights, theme)
        except Exception as e:
            print(f"[plan] '{theme['id']}' didn't work out ({e}); trying another adventure")
            tried.append(theme["id"])
            fresh = None
    sys.exit("[plan] no usable script after three adventures")


def save_plan(plan, path):
    Path(path).write_text(json.dumps(plan, indent=2, default=str, ensure_ascii=False))


def voice_panels(plan, out):
    """The narration, one clip per panel, all in the same voice (any failure stops the run)."""
    voiced, used = [], set()
    try:
        for i, s in enumerate(plan["scenes"]):
            path = out / f"voice_{i:02d}.wav"
            length, words, voice = tts.synthesize(s["narration"], path, s.get("tone", ""))
            voiced.append((path, length, words))
            used.add(voice)
    except Exception as e:
        sys.exit(f"[tts] the voice is unavailable ({e}). No video this run rather than a different voice; "
                 "the retry run will try again.")
    plan["voice"] = used.pop() if len(used) == 1 else ",".join(sorted(used))
    return voiced


def render_and_upload(plan, voiced, out, history, dry_run=False):
    """Panels + voice -> final.mp4, then upload and log it (unless dry_run)."""
    all_words, clips, audios, t0 = [], [], [], 0.0
    last = len(plan["scenes"]) - 1
    for i, (s, (voice, length, words)) in enumerate(zip(plan["scenes"], voiced)):
        hold = config.END_HOLD_S if i == last else config.SCENE_PAD_S
        dur = math.ceil(max(length + hold, scenes.min_duration(s)) * config.FPS) / config.FPS
        s["duration"] = dur
        all_words += shift_words(words, t0)
        clips.append(scenes.render(plan, i, dur, out))
        wav = out / f"voice_{i:02d}_padded.wav"
        assemble.pad_audio(voice, dur, wav)
        audios.append(wav)
        t0 += dur
        print(f"[render] panel {i + 1}/{len(plan['scenes'])} {s['set']:<10} {dur:5.2f}s")

    assemble.concat_list(clips, out / "video.txt")
    assemble.concat_list(audios, out / "audio.txt")
    assemble.write_captions(all_words, out / "captions.ass")
    final = out / "final.mp4"
    if t0 > 175:
        sys.exit(f"video is {t0:.0f}s; Shorts must be under 3 minutes")
    assemble.final_render(out / "video.txt", out / "audio.txt", out / "captions.ass", final, t0)
    save_plan(plan, out / "plan.json")
    print(f"[done] {final} ({t0:.1f}s, voice: {plan['voice']})")

    if dry_run:
        return None
    if plan["art_style"] != "generated":
        sys.exit("[upload] refusing to upload a video without generated pictures; unset the PANEL_ART variable")
    if plan.get("art_checked") is not True:
        sys.exit("[upload] refusing to upload: not every picture could be checked")
    if plan["voice"] != "orpheus":
        sys.exit(f"[upload] refusing to upload a video voiced with '{plan['voice']}' (test voice); "
                 "unset the TTS_ENGINE variable")

    from bot import youtube
    vid = youtube.upload(final, plan["title"], plan.get("description", ""), plan.get("tags", []))
    print(f"[upload] https://youtube.com/shorts/{vid} ({config.UPLOAD_PRIVACY})")
    history.append({
        "date": today(), "video_id": vid, "title": plan["title"], "theme": plan.get("theme"), "idea": plan.get("idea"),
        "main_set": plan.get("main_set"), "n_panels": len(plan["scenes"]), "duration_s": round(t0, 1),
        "length_bucket": "under_25s" if t0 < 25 else "25_40s" if t0 < 40 else "over_40s",
        "selection_mode": plan.get("selection_mode"), "art_style": plan.get("art_style"), "privacy": config.UPLOAD_PRIVACY,
        "voice": plan["voice"], "made_by": plan.get("made_by", "daily"),
    })
    config.HISTORY_FILE.write_text(json.dumps(history, indent=2, ensure_ascii=False))
    return vid


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="render only; no upload, no history write")
    ap.add_argument("--plan", help="use a saved script JSON instead of calling the AI")
    ap.add_argument("--skip-analytics", action="store_true")
    ap.add_argument("--once-a-day", action="store_true",
                    help="exit quietly if a video was already uploaded today (used by the scheduled runs)")
    args = ap.parse_args()

    out = config.OUT_DIR
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)

    history = load_json(config.HISTORY_FILE, [])
    insights = load_json(config.INSIGHTS_FILE, {})
    themes = load_json(config.THEMES_FILE, {}).get("themes", [])   # starter ideas: examples and a backup
    if args.once_a_day and not args.dry_run and any(h.get("date") == today() for h in history):
        print(f"[skip] today's video ({today()}) is already up; nothing to do")
        return

    if not args.skip_analytics and not args.dry_run and history:
        try:
            insights = analytics.update(history)
            config.INSIGHTS_FILE.write_text(json.dumps(insights, indent=2))
            print(f"[analytics] scored {insights.get('n_scored', 0)} videos")
        except Exception as e:
            print(f"[analytics] skipped: {e}")

    if args.plan:
        raw = load_json(args.plan, None)
        if raw is None:
            sys.exit(f"could not read plan {args.plan}")
        plan = planner.finalize(raw)
    else:
        plan = write_plan(themes, history, insights)
    print(f"[plan] {plan['title']}  ({plan.get('theme')}, {len(plan['scenes'])} panels, editor: "
          f"{plan.get('review', {}).get('verdict', '-')})")
    save_plan(plan, out / "plan.json")     # saved now so a run that stops later still leaves its script behind

    voiced = voice_panels(plan, out)

    ready = plan.get("art") or []          # a saved script can bring its own pictures (for testing)
    plan["art"] = ready if ready and all(Path(a).exists() for a in ready) else None
    if not plan["art"] and config.PANEL_ART == "generated":
        from bot import imagegen
        try:
            plan["art"] = imagegen.make_panels(plan, out)
        except Exception as e:
            save_plan(plan, out / "plan.json")     # with the record of every try, for out/tries/
            sys.exit(f"[art] no video this run: {e}. The retry run will try again.")
    plan["art_style"] = "generated" if plan["art"] else "drawn"
    print(f"[art] this video's panels are {plan['art_style']}")

    render_and_upload(plan, voiced, out, history, args.dry_run)


if __name__ == "__main__":
    main()
