from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database.connection import get_db
from schemas import PatientCreate, PatientResponse
import crud


router = APIRouter(
    prefix="/patients",
    tags=["Patients"]
)


# Register a new patient
@router.post(
    "/",
    response_model=PatientResponse,
    status_code=status.HTTP_201_CREATED
)
def register_patient(
    patient: PatientCreate,
    db: Session = Depends(get_db)
):

    # Check whether phone number already exists
    existing_patient = crud.get_patient_by_phone(
        db, patient.phone
    )

    if existing_patient:
        raise HTTPException(
            status_code=409,
            detail="Patient with this phone number already exists"
        )

    return crud.create_patient(db, patient)


# Get all patients
@router.get(
    "/",
    response_model=list[PatientResponse]
)
def get_patients(db: Session = Depends(get_db)):

    return crud.get_all_patients(db)


# Get patient by ID
@router.get(
    "/{patient_id}",
    response_model=PatientResponse
)
def get_patient_by_id(
    patient_id: int,
    db: Session = Depends(get_db)
):

    patient = crud.get_patient(db, patient_id)

    if not patient:
        raise HTTPException(
            status_code=404,
            detail="Patient not found"
        )

    return patient