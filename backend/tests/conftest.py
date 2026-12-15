import os


os.environ["DATABASE_URL"] = "sqlite://"
os.environ["GEMINI_API_KEY"] = "test-key-not-a-real-credential"
os.environ["CORS_ORIGINS"] = "http://localhost:5173,http://127.0.0.1:5173"
