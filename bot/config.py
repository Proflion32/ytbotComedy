"""Central settings. Everything can be overridden with environment variables
(set them as GitHub Actions secrets/variables or in a local .env)."""
import os
from pathlib import Path


def _env(name: str, default: str = "") -> str:
    """Like os.getenv, but GitHub Actions passes unset secrets/variables as "" - treat that as unset."""
    value = os.environ.get(name, "").strip()
    return value if value else default


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "out"
ASSETS_DIR = ROOT / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"

HISTORY_FILE = DATA_DIR / "history.json"
INSIGHTS_FILE = DATA_DIR / "insights.json"
THEMES_FILE = DATA_DIR / "themes.json"

# --- LLM (Groq, OpenAI-compatible API) ---
GROQ_API_KEY = _env("GROQ_API_KEY", "")
GROQ_API_KEY_2 = _env("GROQ_API_KEY_2", "")   # optional backup, used only when the main key hits a daily limit
GROQ_MODEL = _env("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_FALLBACK_MODEL = _env("GROQ_FALLBACK_MODEL", "qwen/qwen3.8-27b")  # preview model; auto-skipped if gone

# --- Image generator (experimental: panels generated instead of drawn) ---
CF_ACCOUNT_ID = _env("CF_ACCOUNT_ID", "")
CF_API_TOKEN = _env("CF_API_TOKEN", "")
VISION_MODEL = _env("VISION_MODEL", "qwen/qwen3.8-27b")   # Groq model that looks at each picture to check it
# "generated" = every panel comes from the image generator; if it can't, the run stops (no video that day
# rather than a different-looking one). "drawn" = the old drawn-in-code look, for offline testing only.
PANEL_ART = _env("PANEL_ART", "generated")

# --- Voice: the boyfriend narrates every video, always the same voice ---
TTS_ENGINE = _env("TTS_ENGINE", "orpheus")    # "espeak" = robotic offline test voice, never uploaded
ORPHEUS_MODEL = _env("ORPHEUS_MODEL", "canopylabs/orpheus-v1-english")
ORPHEUS_VOICE = _env("ORPHEUS_VOICE", "austin")   # male voices: austin, daniel, troy
ORPHEUS_MIN_GAP_S = float(_env("ORPHEUS_MIN_GAP_S", "6.5"))  # free plan: 10 requests/minute
# Orpheus vocal directions from Groq's docs (there's no official full list; these are its own examples)
TONES = ["casual", "deadpan", "sarcastic", "dramatic", "excited", "cheerful", "whisper", "mock sympathy",
         "fast paced", "building suspense", "friendly", "warm"]
TONE_ALIASES = {"serious": "deadpan", "flat": "deadpan", "tired": "deadpan", "nervous": "fast paced",
                "panicked": "fast paced", "suspense": "building suspense", "happy": "cheerful", "calm": "casual",
                "whispering": "whisper", "ironic": "sarcastic", "enthusiastic": "excited"}
# sounds Orpheus performs instead of reading out (Groq's documented examples); any other [tag] is removed
SOUNDS = ["exasperated sigh", "dramatic gasp", "giggling", "dark chuckle"]

# --- Channel ---
CHANNEL_NAME = _env("CHANNEL_NAME", "Waffle & Crumbs")
DOG_NAME = _env("DOG_NAME", "Waffle")     # the narrator: adventurous, over-prepared, endlessly optimistic
CAT_NAME = _env("CAT_NAME", "Crumbs")      # chaotic and untidy, and somehow always fine
CHANNEL_LINE = _env("CHANNEL_LINE", "A dog with a plan. A cat with crumbs. One tiny adventure a day.")

# --- Schedule ---
TIMEZONE = _env("TIMEZONE", "Asia/Singapore")   # what "today" means for the one-video-a-day check

# --- Video ---
WIDTH, HEIGHT, FPS = 1080, 1920, 30
SCENE_PAD_S = 0.35            # a beat after each panel's narration
END_HOLD_S = 0.9              # the last panel stays up a moment so the punchline lands
FONT = _env("VIDEO_FONT", "Patrick Hand")       # captions, header and speech bubbles
FONT_FILE = FONTS_DIR / "PatrickHand-Regular.ttf"
TITLE_FONT = "Kalam"                            # the "When..." header
TITLE_FONT_FILE = FONTS_DIR / "Kalam-Bold.ttf"
MUSIC_VOLUME = float(_env("MUSIC_VOLUME", "0.06"))

# --- Captions (narration, word by word, under the panel) ---
CAPTION_SIZE = 96
CAPTION_MARGIN_V = 430        # px from the bottom: just under the panel, above YouTube's title and buttons
CAPTION_TEXT = "#4A2F22"      # brown crayon
CAPTION_OUTLINE = "#FFF9EC"   # paper
GOLD = "#E8590C"              # the word being spoken

# --- Palette: brown crayon outlines on cream paper, warm storybook colours ---
PAPER = "#FBF3E4"             # cream paper; also the white of their fur
INK = "#5A3A2B"               # brown crayon for outlines and writing
G_LIGHT = "#CFC6C0"           # warm greys: rocks, clouds, shadows
G_MID = "#A69D98"
G_DARK = "#73665F"
DOG_EAR = "#6E4A3A"           # the dog's brown ears and tail
DOG_PATCH = "#C39A72"         # his tan eye patch
CAT_COAT = "#9E9794"          # the cat's warm grey
SCARF = "#E2553F"             # his red neckerchief
BLUSH = "#F3A199"
WATER = "#9CCBEA"
SKY = "#BFE0F6"
SUN = "#F6C247"
LEAF = "#8DB86C"
GRASS = "#BBDB9B"
SAND = "#F4DFA6"
PARCHMENT = "#F3D9A2"

# --- YouTube ---
YT_CLIENT_ID = _env("YT_CLIENT_ID", "")
YT_CLIENT_SECRET = _env("YT_CLIENT_SECRET", "")
YT_REFRESH_TOKEN = _env("YT_REFRESH_TOKEN", "")
UPLOAD_PRIVACY = _env("UPLOAD_PRIVACY", "private")  # private | unlisted | public
YT_CATEGORY = "23"            # 23 = Comedy
YT_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
# Cartoon drawings aren't "realistic altered or synthetic content", so YouTube doesn't require the label.
DISCLOSE_SYNTHETIC = _env("DISCLOSE_SYNTHETIC", "false").lower() == "true"

# --- Learning loop ---
METRICS_WINDOW_DAYS = int(_env("METRICS_WINDOW_DAYS", "4"))   # every video judged on its first N days public
ANALYTICS_LAG_DAYS = int(_env("ANALYTICS_LAG_DAYS", "3"))     # YouTube Analytics data arrives ~2-3 days late
MIN_VIDEOS_FOR_INSIGHTS = int(_env("MIN_VIDEOS_FOR_INSIGHTS", "4"))
EXPLORE_RATE = float(_env("EXPLORE_RATE", "0.25"))
