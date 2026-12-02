import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/fixtogether")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
UPLOAD_DIR = ROOT / os.getenv("UPLOAD_DIR", "uploads")
MODEL_PATH = ROOT / os.getenv("MODEL_PATH", "ai/weights/road_damage.pt")
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.6"))
SMS_MODE = os.getenv("SMS_MODE", "console")
MAX_UPLOAD_MB = 8

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
