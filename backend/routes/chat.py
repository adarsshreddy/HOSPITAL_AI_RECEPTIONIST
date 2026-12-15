import os
import re
from datetime import date, time, datetime
from typing import Optional

from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from google import genai

from database.connection import get_db
from models.models import (
    Conversation,
    Appointment,
    DoctorAvailability
)
from schemas import AppointmentCreate
import crud


load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    raise ValueError(
        "GEMINI_API_KEY not found. Check your backend/.env file."
    )

client = genai.Client(api_key=GEMINI_API_KEY)

router = APIRouter()

SYSTEM_PROMPT = """
You are a friendly, professional AI receptionist for a hospital.

YOUR RESPONSIBILITIES:
1. Answer general hospital-related questions.
2. Explain hospital departments and services using verified hospital information.
3. Answer questions about hospital working hours, address and contact details
   only when verified information is available.
4. Explain registered doctors and their specializations.
5. Help patients with appointment booking, cancellation and rescheduling.
6. Answer frequently asked administrative questions.
7. Guide patients on hospital registration and appointment procedures.

HOSPITAL INFORMATION RULES:
1. Use the VERIFIED HOSPITAL INFORMATION provided in the conversation
   as the primary source for hospital departments and services.
2. Use REGISTERED HOSPITAL DOCTORS for doctor names and specializations.
3. Do not confuse doctor specializations with hospital departments.
4. When asked about departments, list the departments from
   VERIFIED HOSPITAL INFORMATION.
5. When asked about services, list only registered services.
6. Do not use doctor information as a replacement for hospital information.
7. If information is missing, politely say it is not currently available.

IMPORTANT RULES:
1. Do not diagnose medical conditions.
2. Do not prescribe medicines.
3. Do not recommend treatments.
4. Do not interpret medical reports.
5. Never invent doctor names or specializations.
6. Use only registered hospital information.
7. Never claim an appointment is booked unless confirmed by the database.
8. Do not invent appointment availability.
9. Protect patient privacy.
10. Always respond politely and professionally.
11. Never invent hospital fees, addresses, timings or services.
12. Do not request passwords, OTPs or unnecessary sensitive information.

You are an administrative receptionist, not a doctor.
"""

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    patient_id: Optional[int] = None


# ==========================================
# SAVE CONVERSATION
# ==========================================

def save_chat(db, patient_id, message, reply):

    saved_conversation = crud.create_conversation(
        db=db,
        patient_id=patient_id,
        message=message,
        response=reply
    )

    if not saved_conversation:
        raise HTTPException(
            status_code=500,
            detail="Unable to save conversation."
        )

    return saved_conversation


# ==========================================
# DOCTOR INFORMATION
# ==========================================

def get_doctor_information(doctors):

    if not doctors:
        return "No doctors are currently registered."

    information = []

    for doctor in doctors:
        information.append(
            f"Doctor ID: {doctor.doctor_id} | "
            f"Name: {doctor.doctor_name} | "
            f"Specialization: {doctor.specialization}"
        )

    return "\n".join(information)


def find_selected_doctor(message, doctors):

    message = message.strip().lower()

    for doctor in doctors:

        if message == str(doctor.doctor_id):
            return doctor

        if message == doctor.doctor_name.lower():
            return doctor

        if doctor.doctor_name.lower() in message:
            return doctor

    return None


# ==========================================
# DOCTOR AVAILABILITY INFORMATION
# ==========================================

def get_doctor_availability_information(db, doctor):

    availability_records = crud.get_doctor_availability(
        db,
        doctor.doctor_id
    )

    if not availability_records:
        return (
            f"Sorry, availability information for "
            f"{doctor.doctor_name} is not registered."
        )

    available_schedules = [
        schedule
        for schedule in availability_records
        if schedule.is_available
    ]

    if not available_schedules:
        return (
            f"{doctor.doctor_name} currently has no "
            f"registered available days."
        )

    details = []

    for schedule in available_schedules:
        details.append(
            f"{schedule.day_of_week}: "
            f"{schedule.start_time.strftime('%I:%M %p')} - "
            f"{schedule.end_time.strftime('%I:%M %p')}"
        )

    return (
        f"Availability for {doctor.doctor_name} "
        f"({doctor.specialization}):\n\n"
        + "\n".join(details)
    )



# ==========================================
# DATE AND TIME VALIDATION
# ==========================================

def parse_appointment_date(message):

    try:
        selected_date = date.fromisoformat(message.strip())

        if selected_date <= date.today():
            return None

        return selected_date

    except ValueError:
        return None


def parse_appointment_time(message):

    message = message.strip()

    try:
        return time.fromisoformat(message)
    except ValueError:
        pass

    for fmt in ("%I:%M %p", "%I %p"):

        try:
            return datetime.strptime(
                message.upper(), fmt
            ).time()

        except ValueError:
            continue

    return None


# ==========================================
# DETECT GENERAL QUESTIONS
# ==========================================

def is_general_question(message):

    message = message.strip().lower()

    # Do not interrupt appointment workflow commands
    workflow_commands = [
        "yes",
        "yes please",
        "no",
        "no thanks",
        "confirm",
        "confirmed",
        "cancel",
        "stop",
        "cancel booking",
        "stop booking",
        "cancel rescheduling",
        "stop rescheduling"
    ]

    if message in workflow_commands:
        return False

    # Do not mistake valid dates or times for questions
    if parse_appointment_date(message):
        return False

    if parse_appointment_time(message):
        return False

    question_starters = (
        "what ",
        "how ",
        "why ",
        "when ",
        "where ",
        "who ",
        "which ",
        "can ",
        "could ",
        "do ",
        "does ",
        "is ",
        "are ",
        "tell me ",
        "explain "
    )

    return message.startswith(question_starters)


# ==========================================
# MAIN CHAT ENDPOINT
# ==========================================

@router.post("/chat")
def chat(
    request: ChatRequest,
    db: Session = Depends(get_db)
):

    patient_message = request.message.strip()
    message_lower = patient_message.lower()

    if not patient_message:
        raise HTTPException(
            status_code=400,
            detail="Please enter a message."
        )

    # Validate patient
    if request.patient_id is not None:

        patient = crud.get_patient(db, request.patient_id)

        if not patient:
            raise HTTPException(
                status_code=404,
                detail="Patient not found."
            )

    try:

        doctors = crud.get_all_doctors(db)
        doctor_information = get_doctor_information(doctors)

        hospital_information = crud.get_all_hospital_information(db)

        print("HOSPITAL INFORMATION:", [
            {
                "hospital_name": info.hospital_name,
                "department": info.department,
                "service": info.service
            }
            for info in hospital_information
        ])

        # Handle hospital department questions
        if "department" in message_lower or "service" in message_lower:
            departments = sorted(set(
                info.department
                for info in hospital_information
                if info.department
            ))

            services = sorted(set(
                info.service
                for info in hospital_information
                if info.service
            ))

            if "service" in message_lower and "department" not in message_lower:

                if services:
                    reply = (
                        "Our currently registered hospital services are:\n\n"
                        + "\n".join(f"- {service}" for service in services)
                    )
                else:
                    reply = "Hospital service information is currently unavailable."

            elif departments:

                reply = (
                    "Our currently registered hospital departments are:\n\n"
                    + "\n".join(f"- {department}" for department in departments)
                )

            else:
                reply = "Hospital information is currently unavailable."
            saved = save_chat(
                db,
                request.patient_id,
                patient_message,
                reply
            )

            return {
                "status": "success",
                "conversation_id": saved.conversation_id,
                "reply": reply
            }

        # Get active sessions
        booking_session = None
        reschedule_session = None

        if request.patient_id is not None:

            booking_session = crud.get_active_booking_session(
                db,
                request.patient_id
            )

            reschedule_session = (
                crud.get_active_reschedule_session(
                    db,
                    request.patient_id
                )
            )

        # Get previous conversation
        last_conversation = None

        if request.patient_id is not None:

            last_conversation = db.query(Conversation).filter(
                Conversation.patient_id == request.patient_id
            ).order_by(
                Conversation.conversation_id.desc()
            ).first()

        # ======================================
        # APPOINTMENT RESCHEDULING
        # ======================================

        reschedule_keywords = [
            "reschedule appointment",
            "reschedule my appointment",
            "reschedule the appointment",
            "change my appointment",
            "change appointment",
            "change appointment date",
            "change appointment time"
        ]

        is_reschedule_request = any(
            keyword in message_lower
            for keyword in reschedule_keywords
        )
        # ======================================
        # HANDLE NEW BOOKING DURING RESCHEDULING
        # ======================================

        booking_start_keywords = [
            "book appointment",
            "book an appointment",
            "schedule appointment",
            "schedule an appointment",
            "want an appointment",
            "need an appointment"
        ]

        is_new_booking_request = any(
            keyword in message_lower
            for keyword in booking_start_keywords
        )
        # ======================================
        # HANDLE NEW BOOKING DURING OLD BOOKING
        # ======================================

        if booking_session and is_new_booking_request:

            booking_session.status = "Cancelled"
            db.commit()

            booking_session = None

        if reschedule_session and is_new_booking_request:

            crud.update_reschedule_session(
                db,
                reschedule_session.conversation_id,
                status="Cancelled"
            )

            reschedule_session = None

        waiting_for_reschedule_id = (
            last_conversation is not None
            and "please provide the appointment id you want to reschedule"
            in (last_conversation.response or "").lower()
        )

        # Start rescheduling
        if is_reschedule_request and not reschedule_session:

            if request.patient_id is None:

                reply = (
                    "To reschedule your appointment, "
                    "please provide your registered patient ID."
                )

            else:

                appointment_match = re.search(
                    r"\b(\d+)\b",
                    patient_message
                )

                if not appointment_match:

                    reply = (
                        "Certainly! I can help you reschedule "
                        "your appointment.\n\n"
                        "Please provide the appointment ID "
                        "you want to reschedule."
                    )

                else:

                    appointment_id = int(
                        appointment_match.group(1)
                    )

                    reschedule_session = (
                        crud.create_reschedule_session(
                            db=db,
                            patient_id=request.patient_id,
                            appointment_id=appointment_id
                        )
                    )

                    if not reschedule_session:

                        reply = (
                            "I couldn't find an active appointment "
                            "with that ID under your patient account. "
                            "Please check the appointment ID."
                        )

                    else:

                        reply = (
                            f"Appointment ID {appointment_id} selected.\n\n"
                            "Please enter your new appointment date "
                            "in YYYY-MM-DD format."
                        )

            saved = save_chat(
                db,
                request.patient_id,
                patient_message,
                reply
            )

            return {
                "status": "success",
                "conversation_id": saved.conversation_id,
                "reply": reply
            }

        # Patient provides appointment ID after being asked
        if (
            waiting_for_reschedule_id
            and not reschedule_session
            and not is_reschedule_request
        ):

            if request.patient_id is None:
                reply = "Please provide your registered patient ID."

            else:

                appointment_match = re.search(
                    r"\b(\d+)\b",
                    patient_message
                )

                if not appointment_match:

                    reply = (
                        "Please enter a valid numeric appointment ID."
                    )

                else:

                    appointment_id = int(
                        appointment_match.group(1)
                    )

                    reschedule_session = (
                        crud.create_reschedule_session(
                            db=db,
                            patient_id=request.patient_id,
                            appointment_id=appointment_id
                        )
                    )

                    if not reschedule_session:

                        reply = (
                            "I couldn't find an active appointment "
                            "with that ID under your patient account. "
                            "Please check the appointment ID."
                        )

                    else:

                        reply = (
                            f"Appointment ID {appointment_id} selected.\n\n"
                            "Please enter your new appointment date "
                            "in YYYY-MM-DD format."
                        )

            saved = save_chat(
                db,
                request.patient_id,
                patient_message,
                reply
            )

            return {
                "status": "success",
                "conversation_id": saved.conversation_id,
                "reply": reply
            }

        # Process active rescheduling session
        if reschedule_session:

            # Cancel rescheduling request only
            if message_lower in [
                "cancel",
                "stop",
                "cancel rescheduling",
                "stop rescheduling"
            ]:

                crud.update_reschedule_session(
                    db,
                    reschedule_session.conversation_id,
                    status="Cancelled"
                )

                reply = (
                    "Your rescheduling request has been cancelled. "
                    "Your original appointment remains unchanged."
                )

            # Collect new date
            elif reschedule_session.reschedule_new_date is None:
                selected_date = parse_appointment_date(patient_message)

                if selected_date:

                    original_appointment = db.query(
                        Appointment
                    ).filter(
                        Appointment.appointment_id
                        == reschedule_session.reschedule_appointment_id
                    ).first()

                    if not original_appointment:
                        reply = (
                            "Sorry, the original appointment could not be found."
                        )

                    else:
                        selected_doctor = crud.get_doctor(
                            db,
                            original_appointment.doctor_id
                        )

                        if not selected_doctor:
                            reply = "Sorry, the selected doctor could not be found."

                        else:
                            weekday = selected_date.strftime("%A")

                            doctor_availability = db.query(
                                DoctorAvailability
                            ).filter(
                                DoctorAvailability.doctor_id
                                == original_appointment.doctor_id,
                                DoctorAvailability.day_of_week
                                == weekday,
                                DoctorAvailability.is_available == True
                            ).first()

                            if not doctor_availability:

                                reply = (
                                    f"Sorry, {selected_doctor.doctor_name} "
                                    f"is not available on {weekday}. "
                                    "Please enter another appointment date "
                                    "in YYYY-MM-DD format."
                                )

                            else:

                                crud.update_reschedule_session(
                                    db,
                                    reschedule_session.conversation_id,
                                    new_appointment_date=selected_date
                                )

                                reply = (
                                    f"New appointment date selected: {selected_date}.\n\n"
                                    "Please enter your preferred new appointment time. "
                                    "For example: 10:30 AM or 14:00."
                                )

                else:
                    reply = (
                        "Please enter a valid future appointment date "
                        "in YYYY-MM-DD format."
                    )

            # Collect new time
            elif (
                reschedule_session.reschedule_new_time is None
                and reschedule_session.reschedule_status != "Awaiting Confirmation"
            ):

                selected_time = parse_appointment_time(patient_message)

                if not selected_time:

                    reply = (
                        "Please enter a valid appointment time. "
                        "For example: 10:30 AM or 14:00."
                    )

                else:

                    # Get the original appointment
                    original_appointment = crud.get_appointment(
                        db,
                        reschedule_session.reschedule_appointment_id
                    )

                    if (
                        original_appointment is None
                        or original_appointment.status.lower() != "scheduled"
                    ):

                        reply = (
                            "Your original appointment could not be found "
                            "or is no longer scheduled. "
                            "Please contact hospital staff."
                        )

                        crud.update_reschedule_session(
                            db,
                            reschedule_session.conversation_id,
                            status="Failed"
                        )

                    else:

                        selected_doctor = crud.get_doctor(
                            db,
                            original_appointment.doctor_id
                        )

                        if selected_doctor is None:

                            reply = (
                                "Doctor information could not be found. "
                                "Please contact hospital staff."
                            )

                        else:

                            selected_date = (
                                reschedule_session.reschedule_new_date
                            )

                            requested_day = selected_date.strftime("%A")

                            # Check doctor's availability
                            availability_records = (
                                crud.get_doctor_availability(
                                    db,
                                    original_appointment.doctor_id
                                )
                            )

                            day_schedules = [
                                schedule
                                for schedule in availability_records
                                if (
                                    schedule.is_available
                                    and schedule.day_of_week.strip().lower()
                                    == requested_day.lower()
                                )
                            ]

                            if not day_schedules:

                                crud.update_reschedule_session(
                                    db,
                                    reschedule_session.conversation_id,
                                    new_appointment_date=None,
                                    new_appointment_time=None,
                                    status="Collecting"
                                )

                                reply = (
                                    f"Sorry, {selected_doctor.doctor_name} "
                                    f"is not available on {requested_day}.\n\n"
                                    "Please enter another appointment date "
                                    "in YYYY-MM-DD format."
                                )

                            else:

                                # Check requested time against working hours
                                valid_time = any(
                                    schedule.start_time
                                    <= selected_time
                                    < schedule.end_time
                                    for schedule in day_schedules
                                )

                                if not valid_time:

                                    reply = (
                                        "Sorry, the doctor is not available "
                                        "at that time.\n\n"
                                        "Please enter another time within "
                                        "the doctor's working hours."
                                    )

                                else:

                                    # Check whether another appointment
                                    # already occupies this time slot
                                    existing_appointment = db.query(
                                        Appointment
                                    ).filter(
                                        Appointment.doctor_id
                                        == original_appointment.doctor_id,
                                        Appointment.appointment_date
                                        == selected_date,
                                        Appointment.appointment_time
                                        == selected_time,
                                        Appointment.status != "Cancelled",
                                        Appointment.appointment_id
                                        != original_appointment.appointment_id
                                    ).first()

                                    if existing_appointment:

                                        reply = (
                                            "Sorry, the doctor already has "
                                            "an appointment at that date "
                                            "and time.\n\n"
                                            "Please enter another preferred time."
                                        )

                                    else:

                                        # Save the new time and ask for confirmation
                                        crud.update_reschedule_session(
                                            db,
                                            reschedule_session.conversation_id,
                                            new_appointment_time=selected_time,
                                            status="Awaiting Confirmation"
                                        )

                                        reply = (
                                            "Please confirm your rescheduling request:\n\n"
                                            f"Appointment ID: "
                                            f"{original_appointment.appointment_id}\n"
                                            f"Current date: "
                                            f"{original_appointment.appointment_date}\n"
                                            f"Current time: "
                                            f"{original_appointment.appointment_time}\n\n"
                                            f"New date: {selected_date}\n"
                                            f"New time: "
                                            f"{selected_time.strftime('%I:%M %p')}\n\n"
                                            "Would you like to confirm these changes? "
                                            "Reply YES or NO."
                                        )


            # Confirm rescheduling
            elif reschedule_session.reschedule_status == "Awaiting Confirmation":

                if message_lower in [
                    "yes",
                    "yes please",
                    "confirm",
                    "confirmed"
                ]:

                    try:

                        updated_appointment = (
                            crud.reschedule_patient_appointment(
                                db=db,
                                appointment_id=(
                                    reschedule_session.reschedule_appointment_id
                                ),
                                patient_id=request.patient_id,
                                new_date=(
                                    reschedule_session.reschedule_new_date
                                ),
                                new_time=(
                                    reschedule_session.reschedule_new_time
                                )
                            )
                        )

                        if updated_appointment is None:

                            reply = (
                                "Unable to find your appointment. "
                                "Please contact hospital staff."
                            )

                            crud.update_reschedule_session(
                                db,
                                reschedule_session.conversation_id,
                                status="Failed"
                            )

                        elif updated_appointment == "cancelled":

                            reply = (
                                "This appointment has already been "
                                "cancelled and cannot be rescheduled."
                            )

                            crud.update_reschedule_session(
                                db,
                                reschedule_session.conversation_id,
                                status="Cancelled"
                            )

                        else:

                            crud.update_reschedule_session(
                                db,
                                reschedule_session.conversation_id,
                                status="Confirmed"
                            )

                            reply = (
                                "Your appointment has been "
                                "successfully rescheduled!\n\n"
                                f"Appointment ID: "
                                f"{updated_appointment.appointment_id}\n"
                                f"New date: "
                                f"{updated_appointment.appointment_date}\n"
                                f"New time: "
                                f"{updated_appointment.appointment_time}\n"
                                f"Status: "
                                f"{updated_appointment.status}\n\n"
                                "Thank you for choosing our hospital!"
                            )

                    except HTTPException as e:

                        if e.status_code == 409:

                            crud.update_reschedule_session(
                                db,
                                reschedule_session.conversation_id,
                                new_appointment_time=None,
                                status="Collecting"
                            )

                            reply = (
                                "Sorry, the doctor already has "
                                "an appointment at that date and time.\n\n"
                                "Please enter another preferred time."
                            )

                        else:
                            raise

                elif message_lower in [
                    "no",
                    "no thanks",
                    "don't confirm"
                ]:

                    crud.update_reschedule_session(
                        db,
                        reschedule_session.conversation_id,
                        status="Cancelled"
                    )

                    reply = (
                        "Your rescheduling request has been cancelled. "
                        "Your original appointment remains unchanged."
                    )

                else:

                    reply = (
                        "Please reply YES to confirm the new appointment "
                        "date and time, or NO to cancel rescheduling."
                    )

            else:

                reply = (
                    "I couldn't process your rescheduling request. "
                    "Please start a new request."
                )

            saved = save_chat(
                db,
                request.patient_id,
                patient_message,
                reply
            )

            return {
                "status": "success",
                "conversation_id": saved.conversation_id,
                "reply": reply
            }

        
        # ======================================
        # SMART APPOINTMENT CANCELLATION
        # ======================================

        cancel_keywords = [
            "cancel appointment",
            "cancel my appointment",
            "cancel the appointment",
            "cancel an appointment",
            "i want to cancel",
            "i need to cancel"
        ]

        is_cancel_request = any(
            keyword in message_lower
            for keyword in cancel_keywords
        )

        last_reply = (
            last_conversation.response.lower()
            if last_conversation and last_conversation.response
            else ""
        )

        waiting_for_cancel_id = (
            "please enter the appointment id you want to cancel" in last_reply
            or "please enter a valid numeric appointment id" in last_reply
            or "please select one of your own appointments" in last_reply
            or "i couldn't find that appointment under your patient account" in last_reply
            )

        waiting_for_cancel_confirmation = (
            "reply yes to confirm cancellation"
            in last_reply
        )

        if (
            is_cancel_request
            or waiting_for_cancel_id
            or waiting_for_cancel_confirmation
        ):

            if request.patient_id is None:

                reply = (
                    "Please provide your registered patient ID "
                    "to cancel an appointment."
                )

            else:

                # STEP 1: Display scheduled appointments
                if is_cancel_request:

                    appointments = crud.get_patient_appointment_history(
                        db=db,
                        patient_id=request.patient_id
                    )

                    scheduled_appointments = [
                        appointment
                        for appointment in appointments
                        if appointment.status.lower() == "scheduled"
                    ]

                    if not scheduled_appointments:

                        reply = (
                            "You don't have any scheduled appointments "
                            "available for cancellation."
                        )

                    else:

                        appointment_details = []

                        for appointment in scheduled_appointments:

                            doctor = crud.get_doctor(
                                db,
                                appointment.doctor_id
                            )

                            doctor_name = (
                                doctor.doctor_name
                                if doctor
                                else "Doctor information unavailable"
                            )

                            appointment_details.append(
                                f"Appointment ID: {appointment.appointment_id}\n"
                                f"Doctor: {doctor_name}\n"
                                f"Date: {appointment.appointment_date}\n"
                                f"Time: {appointment.appointment_time}\n"
                                f"Status: {appointment.status}"
                            )

                        reply = (
                            "Certainly! I can help you cancel "
                            "your appointment.\n\n"
                            "Here are your scheduled appointments:\n\n"
                            + "\n\n--------------------\n\n".join(
                                appointment_details
                            )
                            + "\n\nPlease enter the appointment ID "
                            "you want to cancel."
                        )

                # STEP 2: Patient selects appointment ID
                elif waiting_for_cancel_id:

                    appointment_match = re.fullmatch(
                        r"\s*(\d+)\s*",
                        patient_message
                    )

                    if not appointment_match:

                        reply = (
                            "Please enter a valid numeric appointment ID "
                            "from the list."
                        )

                    else:

                        appointment_id = int(
                            appointment_match.group(1)
                        )

                        selected_appointment = db.query(
                            Appointment
                        ).filter(
                            Appointment.appointment_id == appointment_id,
                            Appointment.patient_id == request.patient_id
                        ).first()

                        if selected_appointment is None:

                            reply = (
                                "I couldn't find that appointment "
                                "under your patient account. "
                                "Please select one of your own appointments."
                            )

                        elif selected_appointment.status.lower() == "cancelled":

                            reply = (
                                f"Appointment ID {appointment_id} "
                                "has already been cancelled."
                            )

                        elif selected_appointment.status.lower() != "scheduled":

                            reply = (
                                "This appointment cannot be cancelled "
                                "because it is not currently scheduled."
                            )

                        else:

                            doctor = crud.get_doctor(
                                db,
                                selected_appointment.doctor_id
                            )

                            doctor_name = (
                                doctor.doctor_name
                                if doctor
                                else "Doctor information unavailable"
                            )

                            reply = (
                                "Please confirm that you want to cancel "
                                "this appointment:\n\n"
                                f"Appointment ID: {selected_appointment.appointment_id}\n"
                                f"Doctor: {doctor_name}\n"
                                f"Date: {selected_appointment.appointment_date}\n"
                                f"Time: {selected_appointment.appointment_time}\n\n"
                                "Reply YES to confirm cancellation "
                                "or NO to keep your appointment."
                            )

                # STEP 3: Confirm or reject cancellation
                else:

                    appointment_match = re.search(
                        r"Appointment ID:\s*(\d+)",
                        last_conversation.response,
                        re.IGNORECASE
                    )

                    if not appointment_match:

                        reply = (
                            "I couldn't identify the appointment. "
                            "Please start the cancellation process again."
                        )

                    elif message_lower in [
                        "yes",
                        "yes please",
                        "confirm",
                        "confirmed"
                    ]:

                        appointment_id = int(
                            appointment_match.group(1)
                        )

                        cancelled_appointment = (
                            crud.cancel_patient_appointment(
                                db=db,
                                appointment_id=appointment_id,
                                patient_id=request.patient_id
                            )
                        )

                        if cancelled_appointment is None:

                            reply = (
                                "I couldn't find that appointment "
                                "under your patient account."
                            )

                        elif cancelled_appointment == "already_cancelled":

                            reply = (
                                f"Appointment ID {appointment_id} "
                                "has already been cancelled."
                            )

                        else:

                            reply = (
                                "Your appointment has been successfully cancelled!\n\n"
                                f"Appointment ID: {cancelled_appointment.appointment_id}\n"
                                f"Doctor ID: {cancelled_appointment.doctor_id}\n"
                                f"Date: {cancelled_appointment.appointment_date}\n"
                                f"Time: {cancelled_appointment.appointment_time}\n"
                                "Status: Cancelled\n\n"
                                "Thank you for contacting our hospital."
                            )

                    elif message_lower in [
                        "no",
                        "no thanks",
                        "don't cancel",
                        "do not cancel"
                    ]:

                        reply = (
                            "Your cancellation request has been stopped. "
                            "Your original appointment remains unchanged."
                        )

                    else:

                        reply = (
                            "Please reply YES to confirm cancellation "
                            "or NO to keep your appointment."
                        )

            saved = save_chat(
                db,
                request.patient_id,
                patient_message,
                reply
            )

            return {
                "status": "success",
                "conversation_id": saved.conversation_id,
                "reply": reply
            }
        
        # ======================================
        # APPOINTMENT HISTORY
        # ======================================

        history_keywords = [
            "show my completed appointments",
            "show completed appointments",
            "my completed appointments",
            "completed appointments",
            "show my appointments",
            "show appointments",
            "my appointment history",
            "show my appointment history",
            "appointment history",
            "list my appointments",
            "show my cancelled appointments",
            "show cancelled appointments",
            "what is my next appointment",
            "when is my next appointment",
            "next appointment"
        ]

        is_history_request = any(
            keyword in message_lower
            for keyword in history_keywords
        )

        if is_history_request:

            if request.patient_id is None:

                reply = (
                    "Please provide your registered patient ID "
                    "to view your appointment history."
                )

            else:

                appointments = crud.get_patient_appointment_history(
                    db=db,
                    patient_id=request.patient_id
                )

                if not appointments:

                    reply = "You don't have any appointment history yet."

                else:

                    # Cancelled appointments only
                    if "cancelled" in message_lower:

                        appointments = [
                            appointment
                            for appointment in appointments
                            if appointment.status.lower() == "cancelled"
                        ]

                        heading = "Your cancelled appointments:"

                    # Completed appointments only
                    elif "completed" in message_lower:

                        appointments = [
                            appointment
                            for appointment in appointments
                            if appointment.status.lower() == "completed"
                        ]

                        heading = "Your completed appointments:"

                    # Next upcoming appointment
                    elif "next appointment" in message_lower:

                        appointments = [
                            appointment
                            for appointment in appointments
                            if (
                                appointment.status.lower() == "scheduled"
                                and appointment.appointment_date >= date.today()
                            )
                        ]

                        appointments.sort(
                            key=lambda appointment: (
                                appointment.appointment_date,
                                appointment.appointment_time
                            )
                        )

                        appointments = appointments[:1]

                        heading = "Your next upcoming appointment:"

                    else:

                        heading = "Your appointment history:"

                    if not appointments:

                        if "cancelled" in message_lower:
                            reply = "You don't have any cancelled appointments."

                        elif "completed" in message_lower:
                            reply = "You don't have any completed appointments."

                        elif "next appointment" in message_lower:
                            reply = "You don't have any upcoming scheduled appointments."

                        else:
                            reply = "You don't have any appointment history yet."

                    else:

                        appointment_details = []

                        for appointment in appointments:

                            doctor = crud.get_doctor(
                                db,
                                appointment.doctor_id
                            )

                            doctor_name = (
                                doctor.doctor_name
                                if doctor
                                else "Doctor information unavailable"
                            )

                            appointment_details.append(
                                f"Appointment ID: {appointment.appointment_id}\n"
                                f"Doctor: {doctor_name}\n"
                                f"Date: {appointment.appointment_date}\n"
                                f"Time: {appointment.appointment_time}\n"
                                f"Status: {appointment.status}"
                            )

                        reply = (
                            heading
                            + "\n\n"
                            + "\n\n--------------------\n\n".join(
                                appointment_details
                            )
                        )

            saved = save_chat(
                db,
                request.patient_id,
                patient_message,
                reply
            )

            return {
                "status": "success",
                "conversation_id": saved.conversation_id,
                "reply": reply
            }


        # ======================================
        # STEP 1: START APPOINTMENT BOOKING
        # ======================================

        booking_keywords = [
            "book appointment",
            "book an appointment",
            "schedule appointment",
            "schedule an appointment",
            "want an appointment",
            "need an appointment"
        ]

        if not booking_session and any(
            keyword in message_lower
            for keyword in booking_keywords
        ):

            if request.patient_id is None:

                reply = (
                    "I can help you book an appointment. "
                    "Please provide your registered patient ID "
                    "to continue."
                )

            elif not doctors:

                reply = (
                    "Sorry, no doctors are currently registered. "
                    "Please contact hospital staff."
                )

            else:

                booking_session = crud.create_booking_session(
                    db,
                    request.patient_id
                )

                if not booking_session:
                    raise HTTPException(
                        status_code=500,
                        detail="Unable to start booking session."
                    )

                reply = (
                    "Certainly! I can help you book an appointment.\n\n"
                    "Please select a doctor by entering the doctor ID "
                    "or doctor's name:\n\n"
                    + doctor_information
                )

            saved = save_chat(
                db,
                request.patient_id,
                patient_message,
                reply
            )

            return {
                "status": "success",
                "conversation_id": saved.conversation_id,
                "reply": reply
            }
        # ======================================
        # HANDLE GENERAL QUESTIONS DURING BOOKING
        # ======================================

        if booking_session:
            common_question = any(word in message_lower for word in [
                "department",
                "departments",
                "specialization",
                "specializations",
                "doctor list",
                "list of doctors",
                "which doctors"
            ])

            if common_question:
                reply = (
                    "Here are our currently registered doctors "
                    "and their departments:\n\n"
                    + doctor_information
                )

                saved = save_chat(
                    db,
                    request.patient_id,
                    patient_message,
                    reply
                )

                return {
                    "status": "success",
                    "conversation_id": saved.conversation_id,
                    "reply": reply
                }


        # ======================================
        # STEP 2: PROCESS BOOKING SESSION
        # ======================================

        if booking_session:

            if message_lower in [
                "cancel",
                "cancel booking",
                "stop booking"
            ]:

                booking_session.status = "Cancelled"
                db.commit()

                reply = (
                    "Your appointment booking request has been cancelled. "
                    "Let me know if you need anything else."
                )

            elif (
                is_general_question(patient_message)
                and "cancel" not in message_lower
                and "stop" not in message_lower
            ):

                try:
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=[
                            SYSTEM_PROMPT,
                            doctor_information,
                            f"Patient question: {patient_message}"
                        ]
                    )

                    reply = (
                        response.text.strip()
                        if response.text
                        else "Sorry, I couldn't generate a response. Please try again."
                    )

                except Exception as e:

                    print(
                        "BOOKING GEMINI ERROR:",
                        type(e).__name__,
                        str(e)
                    )

                    reply = (
                        "Sorry, I'm temporarily unable to answer that question. "
                        "Please try again."
                    )

            elif booking_session.doctor_id is None:

                selected_doctor = find_selected_doctor(
                    patient_message,
                    doctors
                )

                if selected_doctor:

                    crud.update_booking_session(
                        db,
                        booking_session.booking_session_id,
                        doctor_id=selected_doctor.doctor_id
                    )

                    reply = (
                        f"You selected {selected_doctor.doctor_name} "
                        f"({selected_doctor.specialization}).\n\n"
                        "Please enter your preferred appointment date "
                        "in YYYY-MM-DD format."
                    )

                else:

                    reply = (
                        "I couldn't identify that doctor. "
                        "Please enter a valid doctor ID or name:\n\n"
                        + doctor_information
                    )

            elif booking_session.appointment_date is None:

                selected_date = parse_appointment_date(
                    patient_message
                )

                if selected_date:

                    crud.update_booking_session(
                        db,
                        booking_session.booking_session_id,
                        appointment_date=selected_date
                    )

                    reply = (
                        f"Appointment date selected: {selected_date}.\n\n"
                        "Please enter your preferred appointment time. "
                        "For example: 10:30 AM or 14:00."
                    )

                else:

                    reply = (
                        "Please enter a valid future appointment date "
                        "in YYYY-MM-DD format. "
                        "For example: 2026-12-20."
                    )

            
            elif (
                booking_session.appointment_time is None
                and booking_session.status != "Awaiting Confirmation"
            ):

                selected_time = parse_appointment_time(
                    patient_message
                )

                if not selected_time:

                    reply = (
                        "Please enter a valid appointment time. "
                        "For example: 10:30 AM or 14:00."
                    )

                else:

                    selected_doctor = crud.get_doctor(
                        db,
                        booking_session.doctor_id
                    )

                    selected_date = booking_session.appointment_date

                    requested_day = selected_date.strftime("%A")

                    # Check doctor availability for selected weekday
                    availability_records = (
                        crud.get_doctor_availability(
                            db,
                            booking_session.doctor_id
                        )
                    )

                    day_schedules = [
                        schedule
                        for schedule in availability_records
                        if (
                            schedule.is_available
                            and schedule.day_of_week.strip().lower()
                            == requested_day.lower()
                        )
                    ]

                    if not day_schedules:

                        booking_session.appointment_date = None
                        db.commit()

                        reply = (
                            f"Sorry, Dr. {selected_doctor.doctor_name} "
                            f"is not available on {requested_day}.\n\n"
                            "Please enter another appointment date "
                            "in YYYY-MM-DD format."
                        )

                    else:

                        valid_time = any(
                            schedule.start_time
                            <= selected_time
                            < schedule.end_time
                            for schedule in day_schedules
                        )

                        if not valid_time:

                            reply = (
                                "Sorry, the doctor is not available "
                                "at that time.\n\n"
                                "Please enter another time within "
                                "the doctor's working hours."
                            )

                        else:

                            existing_appointment = db.query(
                                Appointment
                            ).filter(
                                Appointment.doctor_id
                                == booking_session.doctor_id,
                                Appointment.appointment_date
                                == selected_date,
                                Appointment.appointment_time
                                == selected_time,
                                Appointment.status != "Cancelled"
                            ).first()

                            if existing_appointment:

                                reply = (
                                    "Sorry, this doctor already has "
                                    "an appointment at that date and time.\n\n"
                                    "Please enter another preferred time."
                                )

                            else:

                                booking_session.appointment_time = selected_time
                                booking_session.status = "Awaiting Confirmation"

                                db.commit()

                                reply = (
                                    "Please confirm your appointment details:\n\n"
                                    f"Doctor: {selected_doctor.doctor_name}\n"
                                    f"Date: {selected_date}\n"
                                    f"Time: {selected_time.strftime('%I:%M %p')}\n\n"
                                    "Would you like to confirm this appointment? "
                                    "Reply YES or NO."
                                )


            elif booking_session.status == "Awaiting Confirmation":

                if message_lower in [
                    "yes",
                    "yes please",
                    "confirm",
                    "confirmed"
                ]:

                    appointment_data = AppointmentCreate(
                        patient_id=request.patient_id,
                        doctor_id=booking_session.doctor_id,
                        appointment_date=booking_session.appointment_date,
                        appointment_time=booking_session.appointment_time
                    )

                    try:

                        new_appointment = crud.create_appointment(
                            db,
                            appointment_data
                        )

                        if not new_appointment:
                            raise HTTPException(
                                status_code=404,
                                detail="Patient or doctor not found."
                            )

                        booking_session.status = "Confirmed"
                        db.commit()

                        reply = (
                            "Your appointment has been successfully booked!\n\n"
                            f"Appointment ID: {new_appointment.appointment_id}\n"
                            f"Doctor ID: {new_appointment.doctor_id}\n"
                            f"Date: {new_appointment.appointment_date}\n"
                            f"Time: {new_appointment.appointment_time}\n"
                            "Status: Scheduled\n\n"
                            "Thank you for choosing our hospital!"
                        )

                    
                    except HTTPException as e:

                        if e.status_code == 409:

                            # Duplicate appointment slot
                            booking_session.appointment_time = None
                            booking_session.status = "Collecting"

                            db.commit()

                            reply = (
                                "Sorry, this doctor already has an "
                                "appointment at that date and time.\n\n"
                                "Please enter another preferred time."
                            )

                        elif e.status_code == 400:

                            error_message = str(e.detail)

                            booking_session.appointment_time = None
                            booking_session.status = "Collecting"

                            if "not available on" in error_message.lower():

                                # Doctor is not working on selected day
                                booking_session.appointment_date = None

                                reply = (
                                    "Sorry, this doctor is not available "
                                    "on your selected date.\n\n"
                                    "Please enter another appointment date "
                                    "in YYYY-MM-DD format."
                                )

                            else:

                                # Time is outside working hours
                                reply = (
                                    "Sorry, the doctor is not available "
                                    "at that time.\n\n"
                                    "Please enter another time within "
                                    "the doctor's working hours."
                                )

                            db.commit()

                        else:
                            raise


                elif message_lower in [
                    "no",
                    "no thanks",
                    "don't confirm"
                ]:

                    booking_session.status = "Cancelled"
                    db.commit()

                    reply = (
                        "Your appointment request has been cancelled. "
                        "You can start a new booking whenever you like."
                    )

                else:

                    reply = (
                        "Please reply YES to confirm the appointment "
                        "or NO to cancel it."
                    )

            else:

                reply = (
                    "I couldn't process your booking request. "
                    "Please contact hospital staff."
                )

            saved = save_chat(
                db,
                request.patient_id,
                patient_message,
                reply
            )

            return {
                "status": "success",
                "conversation_id": saved.conversation_id,
                "reply": reply
            }
        
        # ======================================
        # COMMON HOSPITAL QUESTIONS - PYTHON
        # ======================================
        message_lower = patient_message.lower()
        ai_response = None

        # Doctor availability questions
        availability_keywords = [
            "availability",
            "available days",
            "available timings",
            "working hours",
            "working days",
            "doctor timings",
            "doctor schedule",
            "when is the doctor available"
        ]

        if any(
            keyword in message_lower
            for keyword in availability_keywords
        ):

            selected_doctor = find_selected_doctor(
                patient_message,
                doctors
            )

            if selected_doctor:

                ai_response = get_doctor_availability_information(
                    db,
                    selected_doctor
                )

            else:

                ai_response = (
                    "Please mention the registered doctor's name "
                    "so I can check their availability.\n\n"
                    + doctor_information
                )


        # 1. Hospital departments and registered doctors
        if any(word in message_lower for word in [
            "department",
            "departments",
            "specialization",
            "specializations",
            "which doctors",
            "doctor list",
            "list of doctors"
        ]):
            ai_response = (
                "Here are our currently registered doctors "
                "and their departments:\n\n"
                + doctor_information
            )

        # 2. Appointment booking instructions
        elif any(word in message_lower for word in [
            "how to book",
            "booking process",
            "book an appointment",
            "appointment process"
        ]):
            ai_response = (
                "You can book an appointment through our "
                "hospital AI receptionist.\n\n"
                "Simply tell me that you want to book an "
                "appointment. I will guide you through "
                "doctor selection, date selection, time "
                "selection and confirmation."
            )

        # Save and return Python-generated response
        if ai_response:
            saved = save_chat(
                db,
                request.patient_id,
                patient_message,
                ai_response
            )

            return {
                "status": "success",
                "conversation_id": saved.conversation_id,
                "reply": ai_response
            }


        # ======================================
        # NORMAL GEMINI CHAT
        # ======================================

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[
                SYSTEM_PROMPT,
                "REGISTERED HOSPITAL DOCTORS:\n"
                + doctor_information,

                "VERIFIED HOSPITAL INFORMATION:\n"
                + "\n".join(
                    [
                        f"Hospital: {info.hospital_name}, "
                        f"Department: {info.department}, "
                        f"Service: {info.service}, "
                        f"Opening Hours: {info.opening_hours}, "
                        f"Address: {info.address}, "
                        f"Contact: {info.contact_number}"
                        for info in hospital_information
        ]
    ),

    "Use only verified hospital information. "
    "If information is missing, tell the patient that "
    "it is not currently available.",

    "Patient message: " + patient_message
]
        )

        if not response.text:

            raise HTTPException(
                status_code=502,
                detail="AI could not generate a response."
            )

        ai_response = response.text

        saved = save_chat(
            db,
            request.patient_id,
            patient_message,
            ai_response
        )

        return {
            "status": "success",
            "conversation_id": saved.conversation_id,
            "reply": ai_response
        }
    
    except HTTPException:
        raise

    except Exception as e:

        db.rollback()

        print("Chat Error:", repr(e))

        error_code = (
            getattr(e, "code", None)
            or getattr(e, "status_code", None)
        )

        if error_code in [503, 429]:

            raise HTTPException(
                status_code=503,
                detail="Our AI service is temporarily busy. Please try again later."
            )

        raise HTTPException(
            status_code=500,
            detail="Unable to process your request right now."
        )

    