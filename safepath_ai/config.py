import os
from pathlib import Path

# Base Directory
BASE_DIR = Path(__file__).resolve().parent

# SQLite Database
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR}/safepath_ai.db")

# Vector Database Path
CHROMA_DB_DIR = os.getenv("CHROMA_DB_DIR", str(BASE_DIR / "chroma_db"))

# Uploads Folder
UPLOAD_DIR = os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads"))

# Logging Config
LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "app.log"

# ── Local LLM Configuration ──────────────────────────────────────────────────
# Model to use for local inference (HuggingFace model ID or local path)
# Recommended options:
#   "TinyLlama/TinyLlama-1.1B-Chat-v1.0"   — fastest, lowest RAM (~2GB)
#   "microsoft/phi-2"                         — better quality, needs ~6GB RAM
#   "google/gemma-2b-it"                      — good quality, needs ~5GB RAM
SAFEPATH_MODEL = os.getenv("SAFEPATH_MODEL", "TinyLlama/TinyLlama-1.1B-Chat-v1.0")

# Whether to run local LLM generation or use RAG-only template engine (instant, CPU-friendly)
SAFEPATH_USE_LLM = os.getenv("SAFEPATH_USE_LLM", "True").lower() == "true"

# Generation parameters
SAFEPATH_TEMPERATURE = float(os.getenv("SAFEPATH_TEMPERATURE", "0.7"))

SAFEPATH_MAX_TOKENS = int(os.getenv("SAFEPATH_MAX_TOKENS", "150"))
SAFEPATH_TOP_P = float(os.getenv("SAFEPATH_TOP_P", "0.9"))
SAFEPATH_TOP_K = int(os.getenv("SAFEPATH_TOP_K", "50"))

# Conversation context window (number of past messages to include)
SAFEPATH_CONTEXT_WINDOW = int(os.getenv("SAFEPATH_CONTEXT_WINDOW", "15"))

# RAG retrieval — number of chunks to fetch from ChromaDB
SAFEPATH_RAG_TOP_K = int(os.getenv("SAFEPATH_RAG_TOP_K", "2"))

# Create directories if they do not exist
LOG_DIR.mkdir(parents=True, exist_ok=True)
Path(UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
Path(CHROMA_DB_DIR).mkdir(parents=True, exist_ok=True)
