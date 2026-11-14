# comedy-bot: Waffle & Crumbs

Makes and uploads one Short a day: a crayon-style comic about a dog and a cat on a tiny adventure, drawn panel by
panel while the dog narrates. Then it learns from how past Shorts did.

**The characters** (names are settings, see Tuning):
- **Waffle, the dog**, narrates. Adventurous and endlessly optimistic: he makes plans, draws maps and gives
  everything a grand name. Round, floppy dark ears, an eye patch, a red neckerchief.
- **Crumbs, the cat**, is chaos. Untidy, easily distracted, naps at the worst moment, eats the supplies, and is
  completely unbothered. Grey with a white face, one bent ear, a scruffy tuft and a crooked whisker.

The comedy is the gap between his serious expedition and her chaos; the ending is usually her chaos accidentally
saving the day, the plan failing in a funny way, or the "treasure" being something small and sweet.

Each run (GitHub Actions, about 9am Singapore time, with a retry that only makes a video if the first run didn't):

1. **Learn**: measures every public Short over its first 4 days (views, % watched, likes, comments, shares, subs)
   and works out which adventures, places and lengths do best (`data/insights.json`).
2. **Choose an adventure** from `data/themes.json` (42 ideas: climbing the hill behind the house, the great
   puddle crossing, looking for the lake monster...). Unused ones go first, then the ones used longest ago; once
   there's enough data it leans toward the kinds that did well about 75% of the time. Ideas come round again,
   and the AI is shown the titles already made from each so it tells a new story.
3. **Write**: Groq's AI writes 4-6 panels: a title, and for each panel the place, what each character is doing
   and feeling, speech or thought bubbles, and the dog's narration with a voice tone. The script is checked
   (length, panel count, bubble length, the cat must appear, nothing harsh, only drawable options) and sent back
   once if it breaks a rule. Then a second AI pass, a **story editor**, makes it funnier, checks both stay in
   character and that something actually goes wrong. If the editor's version breaks a rule, the checked draft
   is used. The verdict is saved in `plan.json` under `review`.
4. **Voice**: Groq's Orpheus voice reads each panel in its tone (`[excited]`, `[deadpan]`, `[dramatic]`...),
   with at most one acted sound per video (`[dramatic gasp]`, `[exasperated sigh]`...). Whisper gives word timings
   for captions. No fallback voice: if Orpheus is unavailable the run stops and the retry tries again.
5. **Draw**: each panel is drawn onto a spiral-bound sketchbook page while he talks: the place first, quickly,
   then the two of them, then the bubbles, with a pencil following the line. The style is soft pencil: thick,
   rounded graphite outlines, smudged graphite shading with the paper grain showing through, clean white left
   as bare paper, soft shadows and blush, and a few pastel-pencil accents (his red neckerchief, a yellow sun).
   Lines gently wobble like hand-drawn animation, then the page scrolls to the next panel like reading a comic.
   Everything is drawn in code (`bot/art.py`), so it costs nothing and they look the same in every video.
6. **Assemble**: FFmpeg joins the panels, adds handwritten word-by-word captions under the panel (clear of
   YouTube's buttons), and levels the voice to YouTube loudness.
7. **Upload** as **private** by default (category Comedy) and log it in `data/history.json`.

**What it can draw**: 12 places (home, kitchen, forest, beach, mountain, camp at night, lake in a boat, market,
snow, rain, cave, and a close-up of Waffle's hand-drawn map), 13 expressions, standing or flopped flat on their
tummy, 16 paw poses and props (map, snack, camera, yarn, flashlight, fishing rod, umbrella, marshmallow, flower,
flag, pointing, waving, facepalm...), 9 reaction marks (sweat drop, zzz, hearts, sparkles, a dust cloud of mess...).

## One-time setup

It's the same as the finance bot, with a new channel and a new repo. The Groq keys can be the same ones, but
both bots then share the daily Orpheus allowance (roughly two to three videos' worth a day), so test runs on
one can stop the other. If that happens, give this bot its own key.

1. **Channel**: create the new YouTube channel (a Brand Account under your Google account is fine).
2. **YouTube API**: in the same Google Cloud project as before, run
   `python scripts/get_refresh_token.py client_secret.json` again and this time **pick the new channel** when
   asked. You get a new refresh token; the client ID and secret stay the same.
3. **Repo**: create a new private repo, push this folder (including `apt-packages/`, about 80 MB of Ubuntu
   packages so slow Ubuntu mirrors can't stall a run).
4. **Secrets** (Settings → Secrets and variables → Actions): `GROQ_API_KEY`, optional `GROQ_API_KEY_2`,
   `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` (the new one).
5. Optional **Variables**: `CHANNEL_NAME`, `DOG_NAME`, `CAT_NAME` and `CHANNEL_LINE` (the names the AI writes
   with, and the line at the end of every description), `UPLOAD_PRIVACY` (`private` / `unlisted` / `public`), `ORPHEUS_VOICE`
   (`austin` default; `daniel`, `troy`), `GROQ_MODEL`.
6. **Actions → daily-short → Run workflow**, tick *test voice* first (robotic voice, doesn't use Orpheus), then
   *dry run* with the real voice. Download the video from the run's artifacts.

## Trying generated pictures (experimental)
The bot can also ask an image generator for the panels instead of drawing them, using pictures of Waffle and
Crumbs cut from the channel logo (`assets/reference/`) as the reference so they stay the same. It uses Cloudflare
Workers AI (FLUX.2), which is free for a daily allowance. To try it: add the secrets `CF_ACCOUNT_ID` and
`CF_API_TOKEN`, run **Actions -> test-images -> Run workflow**, and download `test-images` from the run's page.
The daily videos don't use this yet.

## Run locally (Linux, macOS or WSL; Python 3.12)
```bash
sudo apt install ffmpeg libcairo2-dev pkg-config espeak-ng   # macOS: brew install ffmpeg cairo pkg-config espeak-ng
pip install -r requirements.txt
TTS_ENGINE=espeak python main.py --plan sample_plan.json --dry-run   # no keys needed
GROQ_API_KEY=... python main.py --dry-run                              # AI-written, real voice
```
Tests: `pip install pytest`, then `python -m pytest -q`. They run before every daily run.

## Tuning
- `data/themes.json`: the adventure ideas. Add, edit or delete freely.
- `bot/planner.py`: the writing and editor prompts and the rules a script must pass.
- `bot/art.py`: the characters, expressions, poses, places. `bot/config.py`: colours, voice, caption size.
- `sample_plan.json` shows the script format if you want to write one yourself:
  `python main.py --plan my_script.json --dry-run`.
