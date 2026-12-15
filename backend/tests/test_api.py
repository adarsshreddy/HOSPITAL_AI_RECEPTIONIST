from datetime import date, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base
from database.connection import get_db
from main import app
from models.models import (
    AppointmentRescheduleHistory,
    Doctor,
    DoctorAvailability,
    HospitalInfo,
)


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestingSessionLocal() as db:
        day = date.today() + timedelta(days=1)
        doctor = Doctor(
            doctor_name="Dr Test Doctor",
            specialization="Test specialization",
        )
        db.add(doctor)
        db.flush()
        db.add(
            DoctorAvailability(
                doctor_id=doctor.doctor_id,
                day_of_week=day.strftime("%A"),
                start_time=time(9, 0),
                end_time=time(17, 0),
                is_available=True,
            )
        )
        db.add(
            HospitalInfo(
                hospital_name="Test Hospital",
                department="Test department",
                service="Test service",
            )
        )
        db.commit()

    with TestClient(app) as test_client:
        test_client.app.state.testing_session_factory = TestingSessionLocal
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def register_patient(client: TestClient) -> dict:
    response = client.post(
        "/patients/",
        json={
            "patient_name": "Test Patient",
            "age": 34,
            "gender": "Other",
            "phone": "+1 (555) 234-5678",
            "email": "patient@example.com",
        },
    )
    assert response.status_code == 201
    return response.json()


def get_booking_date() -> str:
    return (date.today() + timedelta(days=1)).isoformat()


def booking_payload(patient_id: int, appointment_time: str = "10:00:00") -> dict:
    return {
        "patient_id": patient_id,
        "doctor_id": 1,
        "appointment_date": get_booking_date(),
        "appointment_time": appointment_time,
    }


def test_patient_registration_validation_and_listing(client: TestClient):
    invalid = client.post(
        "/patients/",
        json={
            "patient_name": "  ",
            "age": 34,
            "gender": "Other",
            "phone": "123",
        },
    )
    assert invalid.status_code == 422

    patient = register_patient(client)
    assert patient["patient_name"] == "Test Patient"
    assert client.get("/patients/").json()[0]["patient_id"] == patient["patient_id"]


def test_doctor_availability_and_hospital_information(client: TestClient):
    doctors = client.get("/doctors/")
    assert doctors.status_code == 200
    assert doctors.json()[0]["doctor_name"] == "Dr Test Doctor"

    availability = client.get("/doctor-availability/1")
    assert availability.status_code == 200
    assert availability.json()[0]["is_available"] is True

    information = client.get("/hospital-info/")
    assert information.status_code == 200
    assert information.json()[0]["department"] == "Test department"
    filtered = client.get("/hospital-info/", params={"department": "Test"})
    assert len(filtered.json()) == 1


def test_booking_checks_availability_and_duplicate_slots(client: TestClient):
    patient = register_patient(client)
    booking = client.post("/appointments/", json=booking_payload(patient["patient_id"]))
    assert booking.status_code == 201
    assert booking.json()["status"] == "Scheduled"

    duplicate = client.post(
        "/appointments/",
        json=booking_payload(patient["patient_id"]),
    )
    assert duplicate.status_code == 409

    unavailable_time = client.post(
        "/appointments/",
        json=booking_payload(patient["patient_id"], "18:00:00"),
    )
    assert unavailable_time.status_code == 400


def test_cancellation_requires_confirmation_and_preserves_patient_scope(client: TestClient):
    patient = register_patient(client)
    booking = client.post("/appointments/", json=booking_payload(patient["patient_id"]))
    appointment_id = booking.json()["appointment_id"]

    unconfirmed = client.post(
        f"/appointments/{appointment_id}/cancel",
        json={"patient_id": patient["patient_id"], "confirmed": False},
    )
    assert unconfirmed.status_code == 400

    cancelled = client.post(
        f"/appointments/{appointment_id}/cancel",
        json={"patient_id": patient["patient_id"], "confirmed": True},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "Cancelled"

    repeated = client.post(
        f"/appointments/{appointment_id}/cancel",
        json={"patient_id": patient["patient_id"], "confirmed": True},
    )
    assert repeated.status_code == 409


def test_reschedule_checks_availability_and_updates_history(client: TestClient):
    patient = register_patient(client)
    booking = client.post("/appointments/", json=booking_payload(patient["patient_id"]))
    appointment_id = booking.json()["appointment_id"]

    rescheduled = client.post(
        f"/appointments/{appointment_id}/reschedule",
        json={
            "patient_id": patient["patient_id"],
            "appointment_date": get_booking_date(),
            "appointment_time": "11:00:00",
        },
    )
    assert rescheduled.status_code == 200
    assert rescheduled.json()["appointment_time"] == "11:00:00"
    with client.app.state.testing_session_factory() as db:
        assert db.query(AppointmentRescheduleHistory).count() == 1

    outside_hours = client.post(
        f"/appointments/{appointment_id}/reschedule",
        json={
            "patient_id": patient["patient_id"],
            "appointment_date": get_booking_date(),
            "appointment_time": "18:00:00",
        },
    )
    assert outside_hours.status_code == 400


def test_reschedule_rejects_an_occupied_doctor_slot(client: TestClient):
    patient = register_patient(client)
    first = client.post(
        "/appointments/",
        json=booking_payload(patient["patient_id"], "10:00:00"),
    ).json()
    client.post(
        "/appointments/",
        json=booking_payload(patient["patient_id"], "11:00:00"),
    )

    conflict = client.post(
        f"/appointments/{first['appointment_id']}/reschedule",
        json={
            "patient_id": patient["patient_id"],
            "appointment_date": get_booking_date(),
            "appointment_time": "11:00:00",
        },
    )
    assert conflict.status_code == 409
    assert client.get(f"/appointments/{first['appointment_id']}").json()[
        "appointment_time"
    ] == "10:00:00"


def test_appointment_history_filters_and_chat_persistence(client: TestClient):
    patient = register_patient(client)
    booking = client.post("/appointments/", json=booking_payload(patient["patient_id"]))
    assert booking.status_code == 201
    appointments = client.get(
        "/appointments/",
        params={"patient_id": patient["patient_id"], "status": "scheduled"},
    )
    assert len(appointments.json()) == 1

    chat = client.post(
        "/chat",
        json={"patient_id": patient["patient_id"], "message": "Show doctor list"},
    )
    assert chat.status_code == 200
    assert "Dr Test Doctor" in chat.json()["reply"]
    history = client.get(f"/conversations/patient/{patient['patient_id']}")
    assert len(history.json()) == 1
    assert history.json()[0]["message"] == "Show doctor list"


def test_cors_allows_vite_development_origin(client: TestClient):
    response = client.options(
        "/patients/",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
