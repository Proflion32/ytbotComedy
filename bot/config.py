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
CHANNEL_NAME = _env("CHANNEL_NAME", "Waffle & Crumb")
DOG_NAME = _env("DOG_NAME", "Waffle")     # the narrator: adventurous, over-prepared, endlessly optimistic
CAT_NAME = _env("CAT_NAME", "Crumb")      # chaotic and untidy, and somehow always fine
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
CAPTION_TEXT = "#2F3035"      # graphite
CAPTION_OUTLINE = "#F4F4F0"   # paper
GOLD = "#E8590C"              # the word being spoken

# --- Palette: soft graphite on textured paper, with a few pastel-pencil accents ---
PAPER = "#EFEFEA"             # cool sketchbook paper
INK = "#3A3B40"               # soft dark graphite for outlines
G_LIGHT = "#C3C4C6"           # graphite shading, light / mid / dark
G_MID = "#97999E"
G_DARK = "#66686F"
CAT_COAT = "#A4A6AC"          # the cat's soft grey
SCARF = "#D97862"             # the dog's neckerchief, and the one warm accent
BLUSH = "#F0A8A2"
WATER = "#B5CDDC"
SUN = "#EDD08A"
LEAF = "#A7C2A0"
PARCHMENT = "#E6DCC6"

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
