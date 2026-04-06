import os
from dotenv import load_dotenv

load_dotenv()

# LLM 配置
LLM_API_KEY = os.getenv("DEEPSEEK_API_KEY") or os.getenv("LLM_API_KEY", "")
LLM_API_BASE = os.getenv("DEEPSEEK_API_BASE") or os.getenv("LLM_API_BASE", "https://api.deepseek.com/v1")
LLM_MODEL = os.getenv("DEEPSEEK_MODEL") or os.getenv("LLM_MODEL", "deepseek-chat")

# GitHub
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")

# Flask
FLASK_PORT = int(os.getenv("FLASK_PORT", 5000))
FLASK_DEBUG = os.getenv("FLASK_DEBUG", "true").lower() == "true"

# Storage
DATABASE_PATH = os.getenv("DATABASE_PATH", "storage/analyzer.db")
CACHE_DIR = os.getenv("CACHE_DIR", "storage/cache")
DEMO_DIR = os.getenv("DEMO_DIR", "storage/demos")

# 确保目录存在
os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
os.makedirs(CACHE_DIR, exist_ok=True)
os.makedirs(DEMO_DIR, exist_ok=True)
