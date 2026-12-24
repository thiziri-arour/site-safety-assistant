import json
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data"))

WEIGHTS = Path(os.getenv("PPE_WEIGHTS", ROOT / "weights" / "ppe_best.pt"))
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{(DATA_DIR / 'safety.db').as_posix()}")

UPLOAD_DIR = DATA_DIR / "uploads"
SNAPSHOT_DIR = DATA_DIR / "snapshots"
MEDIA_DIR = DATA_DIR / "media"
RULES_DIR = Path(os.getenv("RULES_DIR", DATA_DIR / "rules"))
INDEX_DIR = DATA_DIR / "index"
ZONES_FILE = Path(os.getenv("ZONES_FILE", ROOT / "config" / "zones.json"))

DETECT_CONF = float(os.getenv("DETECT_CONF", "0.35"))
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

for folder in (UPLOAD_DIR, SNAPSHOT_DIR, MEDIA_DIR, RULES_DIR, INDEX_DIR):
    folder.mkdir(parents=True, exist_ok=True)


def load_areas():
    # area name -> {"danger_zones": [{"name": ..., "polygon": [[x, y], ...]}]}
    # polygon points are relative to the frame (0..1), so they work for any resolution
    if not ZONES_FILE.exists():
        return {}
    with open(ZONES_FILE, encoding="utf-8") as f:
        return json.load(f).get("areas", {})
