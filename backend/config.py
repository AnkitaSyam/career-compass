import os

def load_env():
    # Try reading from current folder or parent folder
    paths = [
        os.path.join(os.path.dirname(__file__), ".env"),
        os.path.join(os.path.dirname(__file__), "..", ".env")
    ]
    for path in paths:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
            break

# Load local environment variables
load_env()

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///career_compass.db")
CORS_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("CORS_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500").split(",")
]

# --- Groq AI career generation settings ---
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

# How many days a (path, interests) combo is considered "fresh" before we
# ask the AI again for newly emerging roles. This is what stops us from
# calling the AI on every single page reload.
AI_REFRESH_DAYS = int(os.environ.get("AI_REFRESH_DAYS", "14"))

# How many new careers to ask the AI for per generation round.
AI_CAREERS_PER_BATCH = int(os.environ.get("AI_CAREERS_PER_BATCH", "5"))
