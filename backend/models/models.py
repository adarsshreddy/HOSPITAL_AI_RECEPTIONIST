from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    Date,
    Time,
    DateTime,
    ForeignKey,
    Text,
    Boolean
)

from database import Base


# ==========================================
# PATIENT TABLE
# ==========================================
class Patient(Base):
    __tablename__ = "patients"

    patient_id = Column(Integer, primary_key=True, index=True)
    patient_name = Column(String(100), nullable=False)
    age = Column(Integer)
    gender = Column(String(20))
    phone = Column(String(15), unique=True, nullable=False)
    email = Column(String(100))


# ==========================================
# DOCTOR TABLE
# ==========================================
class Doctor(Base):
    __tablename__ = "doctors"

    doctor_id = Column(Integer, primary_key=True, index=True)
    doctor_name = Column(String(100), nullable=False)
    specialization = Column(String(100))
    phone = Column(String(15))


# ==========================================
# APPOINTMENT TABLE
# ==========================================
class Appointment(Base):
    __tablename__ = "appointments"

    appointment_id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.patient_id"))
    doctor_id = Column(Integer, ForeignKey("doctors.doctor_id"))
    appointment_date = Column(Date)
    appointment_time = Column(Time)
    status = Column(String(30), default="Scheduled")


# ==========================================
# CONVERSATION TABLE
# ==========================================

class Conversation(Base):
    __tablename__ = "conversations"

    conversation_id = Column(Integer, primary_key=True, index=True)

    patient_id = Column(
        Integer,
        ForeignKey("patients.patient_id"),
        nullable=True
    )

    message = Column(Text)
    response = Column(Text)

    # Appointment rescheduling state
    reschedule_appointment_id = Column(
        Integer,
        nullable=True
    )

    reschedule_new_date = Column(
        Date,
        nullable=True
    )

    reschedule_new_time = Column(
        Time,
        nullable=True
    )

    reschedule_status = Column(
        String(50),
        nullable=True
    )

# ==========================================
# APPOINTMENT BOOKING SESSION TABLE
# ==========================================
class AppointmentBookingSession(Base):
    __tablename__ = "appointment_booking_sessions"

    booking_session_id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    patient_id = Column(
        Integer,
        ForeignKey("patients.patient_id"),
        nullable=False
    )

    doctor_id = Column(
        Integer,
        ForeignKey("doctors.doctor_id"),
        nullable=True
    )

    appointment_date = Column(Date, nullable=True)

    appointment_time = Column(Time, nullable=True)

    status = Column(
        String(30),
        default="Collecting",
        nullable=False
    )



# ==========================================
# APPOINTMENT RESCHEDULE HISTORY TABLE
# ==========================================

class AppointmentRescheduleHistory(Base):
    __tablename__ = "appointment_reschedule_history"

    history_id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    patient_id = Column(
        Integer,
        ForeignKey("patients.patient_id"),
        nullable=False
    )

    appointment_id = Column(
        Integer,
        ForeignKey("appointments.appointment_id"),
        nullable=False
    )

    old_appointment_date = Column(
        Date,
        nullable=False
    )

    old_appointment_time = Column(
        Time,
        nullable=False
    )

    new_appointment_date = Column(
        Date,
        nullable=False
    )

    new_appointment_time = Column(
        Time,
        nullable=False
    )

    rescheduled_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        nullable=False
    )

# ==========================================
# DOCTOR AVAILABILITY TABLE
# ==========================================
class DoctorAvailability(Base):
    __tablename__ = "doctor_availability"

    availability_id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    doctor_id = Column(
        Integer,
        ForeignKey("doctors.doctor_id"),
        nullable=False
    )

    day_of_week = Column(
        String(20),
        nullable=False
    )

    start_time = Column(
        Time,
        nullable=False
    )

    end_time = Column(
        Time,
        nullable=False
    )

    is_available = Column(
        Boolean,
        default=True,
        nullable=False
    )


# ==========================================
# HOSPITAL INFORMATION TABLE
# ==========================================

class HospitalInfo(Base):
    __tablename__ = "hospital_info"

    info_id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    hospital_name = Column(
        String(150),
        nullable=False
    )

    department = Column(
        String(100),
        nullable=True
    )

    service = Column(
        String(200),
        nullable=True
    )

    opening_hours = Column(
        String(150),
        nullable=True
    )

    address = Column(
        String(300),
        nullable=True
    )

    contact_number = Column(
        String(15),
        nullable=True
    )

