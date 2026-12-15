import re
from datetime import date, time
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


# Patient Registration Schema
class PatientCreate(BaseModel):

    patient_name: str = Field(
        ..., min_length=2, max_length=100
    )

    age: int = Field(
        ..., ge=0, le=120
    )

    gender: str = Field(
        ..., min_length=1, max_length=20
    )

    phone: str = Field(
        ..., min_length=10, max_length=25
    )

    email: Optional[EmailStr] = None

    @field_validator("patient_name", "gender")
    @classmethod
    def strip_text_fields(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be blank.")
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        value = value.strip()
        if not re.fullmatch(r"[0-9+().\-\s]+", value):
            raise ValueError("Phone number contains unsupported characters.")
        normalized_phone = re.sub(r"\D", "", value)
        if not 10 <= len(normalized_phone) <= 15:
            raise ValueError("Phone number must contain 10 to 15 digits.")
        return normalized_phone


# Patient Response Schema
class PatientResponse(BaseModel):

    patient_id: int
    patient_name: str
    age: Optional[int] = None
    gender: Optional[str] = None
    phone: str
    email: Optional[EmailStr] = None

    model_config = ConfigDict(from_attributes=True)

# Doctor Registration Schema
class DoctorCreate(BaseModel):

    doctor_name: str = Field(
        ..., min_length=2, max_length=100
    )

    specialization: Optional[str] = Field(
        None, max_length=100
    )

    phone: Optional[str] = Field(
        None, min_length=10, max_length=15
    )


# Doctor Response Schema
class DoctorResponse(BaseModel):

    doctor_id: int
    doctor_name: str
    specialization: Optional[str] = None
    phone: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)

# Create Appointment Schema
class AppointmentCreate(BaseModel):
    patient_id: int = Field(gt=0)
    doctor_id: int = Field(gt=0)
    appointment_date: date
    appointment_time: time

    @field_validator("appointment_date")
    @classmethod
    def validate_appointment_date(cls, value: date) -> date:
        if value <= date.today():
            raise ValueError("Appointment date must be in the future.")
        return value


class AppointmentCancellation(BaseModel):
    patient_id: int = Field(gt=0)
    confirmed: bool


class AppointmentReschedule(BaseModel):
    patient_id: int = Field(gt=0)
    appointment_date: date
    appointment_time: time

    @field_validator("appointment_date")
    @classmethod
    def validate_appointment_date(cls, value: date) -> date:
        if value <= date.today():
            raise ValueError("Appointment date must be in the future.")
        return value

# Appointment Response Schema
class AppointmentResponse(BaseModel):
    appointment_id: int
    patient_id: int
    doctor_id: int
    appointment_date: date
    appointment_time: time
    status: str

    model_config = ConfigDict(from_attributes=True)


# Update Appointment Status Schema
class AppointmentStatusUpdate(BaseModel):
    status: str = Field(..., min_length=2, max_length=30)


class ConversationResponse(BaseModel):
    conversation_id: int
    patient_id: Optional[int] = None
    message: str
    response: str

    model_config = ConfigDict(from_attributes=True)


class HospitalInfoResponse(BaseModel):
    info_id: int
    hospital_name: str
    department: Optional[str] = None
    service: Optional[str] = None
    opening_hours: Optional[str] = None
    address: Optional[str] = None
    contact_number: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)

    