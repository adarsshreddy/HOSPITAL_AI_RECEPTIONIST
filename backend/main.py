
import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from google import genai

# Route imports
from routes.patient import router as patient_router
from routes.doctor import router as doctor_router
from routes.appointment import router as appointment_router
from routes.conversation import router as conversation_router
from routes.chat import router as chat_router
from routes.doctor_availability import router as doctor_availability_router
from routes.hospital_info import router as hospital_info_router

# Database imports
from database.connection import engine
from database import Base

# Import database models
from models.models import (
    Patient,
    Doctor,
    Appointment,
    Conversation,
    DoctorAvailability
)


load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY not found. Check your .env file.")

client = genai.Client(api_key=GEMINI_API_KEY)


app = FastAPI(
    title="Hospital AI Receptionist",
    description="AI-powered hospital receptionist API",
    version="1.0.0"
)

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ==========================================
# CREATE DATABASE TABLES
# ==========================================

Base.metadata.create_all(bind=engine)

print("Hospital database tables created successfully!")


# ==========================================
# REGISTER API ROUTERS
# ==========================================

app.include_router(chat_router)

app.include_router(patient_router)

app.include_router(doctor_router)

app.include_router(appointment_router)

app.include_router(conversation_router)

app.include_router(doctor_availability_router)

app.include_router(hospital_info_router)


# ==========================================
# HOME API
# ==========================================

@app.get("/")
def home():
    return {
        "message": "Welcome to Hospital AI Receptionist!",
        "status": "Running successfully"
    }


# ==========================================
# HEALTH CHECK API
# ==========================================

@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }


# ==========================================
# GEMINI TEST API
# ==========================================

@app.get("/gemini-test")
def gemini_test():
    try:
        response = client.models.generate_content(
            model="gemini-3.8-flash",
            contents="Introduce yourself as a friendly hospital receptionist in one sentence."
        )

        return {
            "status": "success",
            "gemini_response": response.text
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )