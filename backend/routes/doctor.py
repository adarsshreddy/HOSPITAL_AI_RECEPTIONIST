from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database.connection import get_db
from schemas import DoctorCreate, DoctorResponse
import crud


router = APIRouter(
    prefix="/doctors",
    tags=["Doctors"]
)


# Register a new doctor
@router.post("/", response_model=DoctorResponse, status_code=201)
def register_doctor(
    doctor: DoctorCreate,
    db: Session = Depends(get_db)
):

    return crud.create_doctor(db, doctor)


# Get all doctors
@router.get("/", response_model=list[DoctorResponse])
def get_doctors(db: Session = Depends(get_db)):

    return crud.get_all_doctors(db)


# Get doctor by ID
@router.get("/{doctor_id}", response_model=DoctorResponse)
def get_doctor_by_id(
    doctor_id: int,
    db: Session = Depends(get_db)
):

    doctor = crud.get_doctor(db, doctor_id)

    if not doctor:
        raise HTTPException(
            status_code=404,
            detail="Doctor not found"
        )

    return doctor
