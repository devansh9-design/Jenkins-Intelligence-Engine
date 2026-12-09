import os
import sys

# Run against a throwaway SQLite database and a known webhook secret.
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test_jenkins.db")
os.environ.setdefault("WEBHOOK_SECRET", "test-secret")
os.environ.setdefault("GROQ_API_KEY", "test")
os.environ.setdefault("OLLAMA_URL", "")  # tests never reach a local LLM

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
