import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[3] / ".env")
ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
MAX_BYTES = 20 * 1024**2
MAX_PIXELS = 12_500_000
ORIGINAL = "original-images"
DERIVED = "derived-images"
ART = "analysis-artifacts"
