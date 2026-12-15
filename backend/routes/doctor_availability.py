from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import time
from pydantic import BaseModel, Field

from database.connection import get_db
import crud


router = APIRouter(
    prefix="/doctor-availability",
    tags=["Doctor Availability"]
)


# ==========================================
# REQUEST SCHEMA
# ==========================================

class DoctorAvailabilityCreate(BaseModel):
    doctor_id: int
    day_of_week: str = Field(
        min_length=3,
        max_length=20
    )
    start_time: time
    end_time: time


# ==========================================
# CREATE DOCTOR AVAILABILITY
# ==========================================

@router.post("/")
def create_availability(
    availability: DoctorAvailabilityCreate,
    db: Session = Depends(get_db)
):
    if availability.start_time >= availability.end_time:
        raise HTTPException(
            status_code=400,
            detail="End time must be later than start time."
        )

    result = crud.create_doctor_availability(
        db=db,
        doctor_id=availability.doctor_id,
        day_of_week=availability.day_of_week,
        start_time=availability.start_time,
        end_time=availability.end_time
    )

    if not result:
        raise HTTPException(
            status_code=404,
            detail="Doctor not found."
        )

    return {
        "status": "success",
        "message": "Doctor availability added successfully.",
        "availability": result
    }


# ==========================================
# GET AVAILABILITY FOR A DOCTOR
# ==========================================

@router.get("/{doctor_id}")
def get_availability(
    doctor_id: int,
    db: Session = Depends(get_db)
):
    doctor = crud.get_doctor(db, doctor_id)

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Doctor not found."
        )

    return crud.get_doctor_availability(
        db,
        doctor_id
    )


# ==========================================
# GET AVAILABLE DOCTORS BY DAY
# ==========================================

@router.get("/day/{day_of_week}")
def get_available_doctors(
    day_of_week: str,
    db: Session = Depends(get_db)
):
    return crud.get_available_doctors_by_day(
        db,
        day_of_week
    )
