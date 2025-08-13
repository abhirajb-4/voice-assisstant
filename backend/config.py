import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    GROQ_API_KEY = os.getenv("GROQ_API_KEY")
    UPLOAD_DIR = "uploaded_files"
    ALLOWED_FILE_TYPES = {".txt", ".pdf", ".docx", ".md"}
    MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB
    GROQ_MODEL = "llama3-8b-8192"  # Options: "llama3-8b-8192", "mixtral-8x7b-32768"
    MAX_CONVERSATION_HISTORY = 5  # Number of messages to retain
    CACHE_SIZE = 100  # Number of queries to cache
    CACHE_TTL = 300  # Cache time-to-live in seconds

config = Config()