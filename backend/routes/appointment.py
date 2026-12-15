from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database.connection import get_db
from models.models import Appointment
from schemas import (
    AppointmentCreate,
    AppointmentResponse,
    AppointmentCancellation,
    AppointmentReschedule,
    AppointmentStatusUpdate
)
import crud

router = APIRouter(
    prefix="/appointments",
    tags=["Appointments"]
)


# Book an appointment
@router.post("/", response_model=AppointmentResponse, status_code=201)
def book_appointment(
    appointment: AppointmentCreate,
    db: Session = Depends(get_db)
):
    result = crud.create_appointment(db, appointment)

    if not result:
        raise HTTPException(
            status_code=404,
            detail="Patient or Doctor not found"
        )

    return result


# Get all appointments
@router.get("/", response_model=list[AppointmentResponse])
def get_appointments(
    patient_id: int | None = None,
    status: str | None = None,
    db: Session = Depends(get_db)
):
    query = db.query(Appointment)
    if patient_id is not None:
        query = query.filter(Appointment.patient_id == patient_id)
    if status:
        query = query.filter(Appointment.status.ilike(status))
    return query.order_by(
        Appointment.appointment_date,
        Appointment.appointment_time
    ).all()


@router.post(
    "/{appointment_id}/cancel",
    response_model=AppointmentResponse
)
def cancel_appointment(
    appointment_id: int,
    cancellation: AppointmentCancellation,
    db: Session = Depends(get_db)
):
    if not cancellation.confirmed:
        raise HTTPException(
            status_code=400,
            detail="Appointment cancellation was not confirmed."
        )

    appointment = crud.cancel_patient_appointment(
        db,
        appointment_id,
        cancellation.patient_id
    )
    if appointment is None:
        raise HTTPException(
            status_code=404,
            detail="Appointment not found for this patient."
        )
    if isinstance(appointment, str):
        raise HTTPException(
            status_code=409,
            detail=(
                "Appointment is already cancelled."
                if appointment == "already_cancelled"
                else "Only scheduled appointments can be cancelled."
            )
        )
    return appointment


@router.post(
    "/{appointment_id}/reschedule",
    response_model=AppointmentResponse
)
def reschedule_appointment(
    appointment_id: int,
    reschedule: AppointmentReschedule,
    db: Session = Depends(get_db)
):
    appointment = crud.get_appointment(db, appointment_id)
    if appointment is None or appointment.patient_id != reschedule.patient_id:
        raise HTTPException(
            status_code=404,
            detail="Appointment not found for this patient."
        )
    if (appointment.status or "").lower() != "scheduled":
        raise HTTPException(
            status_code=409,
            detail="Only scheduled appointments can be rescheduled."
        )

    return crud.reschedule_patient_appointment(
        db,
        appointment_id,
        reschedule.patient_id,
        reschedule.appointment_date,
        reschedule.appointment_time
    )


# Get appointment by ID
@router.get("/{appointment_id}", response_model=AppointmentResponse)
def get_appointment(
    appointment_id: int,
    db: Session = Depends(get_db)
):
    appointment = crud.get_appointment(db, appointment_id)

    if not appointment:
        raise HTTPException(
            status_code=404,
            detail="Appointment not found"
        )

    return appointment


# Update appointment status
@router.patch("/{appointment_id}/status", response_model=AppointmentResponse)
def update_appointment_status(
    appointment_id: int,
    update_data: AppointmentStatusUpdate,
    db: Session = Depends(get_db)
):
    appointment = crud.update_appointment_status(
        db,
        appointment_id,
        update_data.status
    )

    if not appointment:
        raise HTTPException(
            status_code=404,
            detail="Appointment not found"
        )

    return appointment