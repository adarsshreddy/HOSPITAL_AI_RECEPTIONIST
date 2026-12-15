from datetime import date

from sqlalchemy.orm import Session
from fastapi import HTTPException

from models.models import (
    Patient,
    Doctor,
    Appointment,
    Conversation,
    AppointmentBookingSession,
    AppointmentRescheduleHistory,
    DoctorAvailability,
    HospitalInfo
)

from schemas import (
    PatientCreate,
    DoctorCreate,
    AppointmentCreate
)

_UNSET = object()



# ==========================================
# PATIENT CRUD OPERATIONS
# ==========================================

def create_patient(db: Session, patient: PatientCreate):
    db_patient = Patient(**patient.model_dump())
    db.add(db_patient)
    db.commit()
    db.refresh(db_patient)
    return db_patient


def get_patient(db: Session, patient_id: int):
    return db.query(Patient).filter(
        Patient.patient_id == patient_id
    ).first()


def get_patient_by_phone(db: Session, phone: str):
    return db.query(Patient).filter(
        Patient.phone == phone
    ).first()


def get_all_patients(db: Session):
    return db.query(Patient).all()


# ==========================================
# DOCTOR CRUD OPERATIONS
# ==========================================

def create_doctor(db: Session, doctor: DoctorCreate):
    db_doctor = Doctor(**doctor.model_dump())
    db.add(db_doctor)
    db.commit()
    db.refresh(db_doctor)
    return db_doctor


def get_doctor(db: Session, doctor_id: int):
    return db.query(Doctor).filter(
        Doctor.doctor_id == doctor_id
    ).first()


def get_all_doctors(db: Session):
    return db.query(Doctor).all()


# ==========================================
# APPOINTMENT CRUD OPERATIONS
# ==========================================

def create_appointment(db: Session, appointment: AppointmentCreate):

    # Step 1: Check patient
    patient = get_patient(db, appointment.patient_id)

    if not patient:
        return None

    # Step 2: Check doctor
    doctor = get_doctor(db, appointment.doctor_id)

    if not doctor:
        return None

    validate_appointment_slot(
        db,
        appointment.doctor_id,
        appointment.appointment_date,
        appointment.appointment_time
    )

    # Step 8: Create appointment
    db_appointment = Appointment(
        patient_id=appointment.patient_id,
        doctor_id=appointment.doctor_id,
        appointment_date=appointment.appointment_date,
        appointment_time=appointment.appointment_time
    )

    try:
        db.add(db_appointment)
        db.commit()
        db.refresh(db_appointment)
        return db_appointment

    except Exception:
        db.rollback()
        raise


def get_appointment(db: Session, appointment_id: int):
    return db.query(Appointment).filter(
        Appointment.appointment_id == appointment_id
    ).first()


def get_all_appointments(db: Session):
    return db.query(Appointment).all()


def validate_appointment_slot(
    db: Session,
    doctor_id: int,
    appointment_date,
    appointment_time,
    exclude_appointment_id: int | None = None
):
    requested_day = appointment_date.strftime("%A")
    day_schedules = [
        schedule
        for schedule in get_doctor_availability(db, doctor_id)
        if (
            schedule.is_available
            and schedule.day_of_week.strip().lower() == requested_day.lower()
        )
    ]

    if not day_schedules:
        raise HTTPException(
            status_code=400,
            detail=f"Doctor is not available on {requested_day}."
        )

    if not any(
        schedule.start_time <= appointment_time < schedule.end_time
        for schedule in day_schedules
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Doctor is not available at the selected time. "
                "Please choose a time within working hours."
            )
        )

    conflicting_appointments = db.query(Appointment).filter(
        Appointment.doctor_id == doctor_id,
        Appointment.appointment_date == appointment_date,
        Appointment.appointment_time == appointment_time,
        Appointment.status != "Cancelled"
    )
    if exclude_appointment_id is not None:
        conflicting_appointments = conflicting_appointments.filter(
            Appointment.appointment_id != exclude_appointment_id
        )

    if conflicting_appointments.first():
        raise HTTPException(
            status_code=409,
            detail=(
                "This doctor already has an appointment "
                "at the selected date and time. "
                "Please choose another time."
            )
        )


def update_appointment_status(
    db: Session,
    appointment_id: int,
    status: str
):
    appointment = get_appointment(db, appointment_id)

    if not appointment:
        return None

    appointment.status = status
    db.commit()
    db.refresh(appointment)
    return appointment


# ==========================================
# APPOINTMENT CANCELLATION
# ==========================================

def cancel_patient_appointment(
    db: Session,
    appointment_id: int,
    patient_id: int
):
    appointment = db.query(Appointment).filter(
        Appointment.appointment_id == appointment_id,
        Appointment.patient_id == patient_id
    ).first()

    if not appointment:
        return None

    if appointment.status == "Cancelled":
        return "already_cancelled"

    if (appointment.status or "").lower() != "scheduled":
        return "not_scheduled"

    appointment.status = "Cancelled"
    db.commit()
    db.refresh(appointment)
    return appointment



# ==========================================
# UPDATE EXISTING APPOINTMENT DATE AND TIME
# SAVE RESCHEDULE HISTORY
# ==========================================

def reschedule_patient_appointment(
    db: Session,
    appointment_id: int,
    patient_id: int,
    new_date,
    new_time
):
    appointment = db.query(Appointment).filter(
        Appointment.appointment_id == appointment_id,
        Appointment.patient_id == patient_id
    ).first()

    if not appointment:
        return None

    if (appointment.status or "").lower() != "scheduled":
        raise HTTPException(
            status_code=409,
            detail="Only scheduled appointments can be rescheduled."
        )

    if new_date <= date.today():
        raise HTTPException(
            status_code=400,
            detail="Appointment date must be in the future."
        )

    validate_appointment_slot(
        db,
        appointment.doctor_id,
        new_date,
        new_time,
        exclude_appointment_id=appointment_id
    )

    try:
        # Store the original appointment details
        history = AppointmentRescheduleHistory(
            patient_id=appointment.patient_id,
            appointment_id=appointment.appointment_id,
            old_appointment_date=appointment.appointment_date,
            old_appointment_time=appointment.appointment_time,
            new_appointment_date=new_date,
            new_appointment_time=new_time
        )

        # Update the appointment
        appointment.appointment_date = new_date
        appointment.appointment_time = new_time

        # Save both changes together
        db.add(history)
        db.commit()

        db.refresh(appointment)
        return appointment

    except Exception:
        db.rollback()
        raise


# ==========================================
# CONVERSATION CRUD OPERATIONS
# ==========================================

def create_conversation(
    db: Session,
    patient_id: int | None,
    message: str,
    response: str
):
    if patient_id is not None:
        patient = get_patient(db, patient_id)

        if not patient:
            return None

    db_conversation = Conversation(
        patient_id=patient_id,
        message=message,
        response=response
    )

    db.add(db_conversation)
    db.commit()
    db.refresh(db_conversation)
    return db_conversation


def get_all_conversations(db: Session):
    return db.query(Conversation).all()


def get_patient_conversations(db: Session, patient_id: int):
    return db.query(Conversation).filter(
        Conversation.patient_id == patient_id
    ).all()


def get_conversation(db: Session, conversation_id: int):
    return db.query(Conversation).filter(
        Conversation.conversation_id == conversation_id
    ).first()


# ==========================================
# APPOINTMENT BOOKING SESSION CRUD
# ==========================================

def create_booking_session(db: Session, patient_id: int):
    patient = get_patient(db, patient_id)

    if not patient:
        return None

    booking_session = AppointmentBookingSession(
        patient_id=patient_id,
        status="Collecting"
    )

    db.add(booking_session)
    db.commit()
    db.refresh(booking_session)
    return booking_session


def get_active_booking_session(db: Session, patient_id: int):
    return db.query(AppointmentBookingSession).filter(
        AppointmentBookingSession.patient_id == patient_id,
        AppointmentBookingSession.status.in_([
            "Collecting",
            "Awaiting Confirmation"
        ])
    ).order_by(
        AppointmentBookingSession.booking_session_id.desc()
    ).first()


def update_booking_session(
    db: Session,
    booking_session_id: int,
    doctor_id=None,
    appointment_date=None,
    appointment_time=None,
    status=None
):
    booking_session = db.query(AppointmentBookingSession).filter(
        AppointmentBookingSession.booking_session_id
        == booking_session_id
    ).first()

    if not booking_session:
        return None

    if doctor_id is not None:
        booking_session.doctor_id = doctor_id

    if appointment_date is not None:
        booking_session.appointment_date = appointment_date

    if appointment_time is not None:
        booking_session.appointment_time = appointment_time

    if status is not None:
        booking_session.status = status

    try:
        db.commit()
        db.refresh(booking_session)
        return booking_session

    except Exception:
        db.rollback()
        raise



# ==========================================
# APPOINTMENT RESCHEDULING STATE
# ==========================================

def get_active_reschedule_session(db: Session, patient_id: int):

    return db.query(Conversation).filter(
        Conversation.patient_id == patient_id,
        Conversation.reschedule_status.in_([
            "Collecting",
            "Awaiting Confirmation"
        ])
    ).order_by(
        Conversation.conversation_id.desc()
    ).first()


def create_reschedule_session(
    db: Session,
    patient_id: int,
    appointment_id: int
):

    appointment = db.query(Appointment).filter(
        Appointment.appointment_id == appointment_id,
        Appointment.patient_id == patient_id
    ).first()

    if not appointment or (appointment.status or "").lower() != "scheduled":
        return None

    session = Conversation(
        patient_id=patient_id,
        message="Rescheduling started",
        response="Please enter your new appointment date.",
        reschedule_appointment_id=appointment_id,
        reschedule_status="Collecting"
    )

    db.add(session)
    db.commit()
    db.refresh(session)

    return session



def update_reschedule_session(
    db: Session,
    reschedule_session_id: int,
    new_appointment_date=_UNSET,
    new_appointment_time=_UNSET,
    status=None
):

    session = db.query(Conversation).filter(
        Conversation.conversation_id == reschedule_session_id
    ).first()

    if not session:
        return None

    if new_appointment_date is not _UNSET:
        session.reschedule_new_date = new_appointment_date

    if new_appointment_time is not _UNSET:
        session.reschedule_new_time = new_appointment_time

    if status is not None:
        session.reschedule_status = status

    try:
        db.commit()
        db.refresh(session)
        return session

    except Exception:
        db.rollback()
        raise

# ==========================================
# PATIENT APPOINTMENT HISTORY
# ==========================================

def get_patient_appointment_history(db: Session, patient_id: int):
    return (
        db.query(Appointment)
        .filter(Appointment.patient_id == patient_id)
        .order_by(
            Appointment.appointment_date.desc(),
            Appointment.appointment_time.desc()
        )
        .all()
    )


# ==========================================
# DOCTOR AVAILABILITY CRUD OPERATIONS
# ==========================================

def create_doctor_availability(
    db: Session,
    doctor_id: int,
    day_of_week: str,
    start_time,
    end_time
):
    doctor = get_doctor(db, doctor_id)

    if not doctor:
        return None

    availability = DoctorAvailability(
        doctor_id=doctor_id,
        day_of_week=day_of_week,
        start_time=start_time,
        end_time=end_time,
        is_available=True
    )

    try:
        db.add(availability)
        db.commit()
        db.refresh(availability)
        return availability

    except Exception:
        db.rollback()
        raise


def get_doctor_availability(db: Session, doctor_id: int):
    return db.query(DoctorAvailability).filter(
        DoctorAvailability.doctor_id == doctor_id
    ).all()


def get_available_doctors_by_day(db: Session, day_of_week: str):
    return db.query(DoctorAvailability).filter(
        DoctorAvailability.day_of_week == day_of_week,
        DoctorAvailability.is_available == True
    ).all()

# ==========================================
# HOSPITAL INFORMATION CRUD OPERATIONS
# ==========================================

def get_all_hospital_information(db: Session):
    return db.query(HospitalInfo).all()


def get_hospital_information_by_department(
    db: Session,
    department: str
):
    return db.query(HospitalInfo).filter(
        HospitalInfo.department.ilike(f"%{department}%")
    ).all()