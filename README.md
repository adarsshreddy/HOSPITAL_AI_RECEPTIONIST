# Hospital AI Receptionist

A hospital reception dashboard with a FastAPI and MySQL backend, a React/Vite frontend, and a Gemini-powered administrative receptionist. It supports patient and doctor records, appointment scheduling, recorded doctor availability, conversation history, and hospital information sourced from the database.

The receptionist is for administrative support only. It does not provide medical diagnosis, prescriptions, or treatment recommendations. The application does not seed fake patients, doctors, or hospital details.

## Technology

- Backend: Python, FastAPI, SQLAlchemy, MySQL
- AI: Google Gemini API
- Frontend: React, Vite, Tailwind CSS, Axios, Lucide icons

## Project layout

```text
Hospital_AI_Receptionist/
├── backend/
│   ├── database/          # SQLAlchemy connection and session dependency
│   ├── models/            # Patient, doctor, appointment, and hospital models
│   ├── routes/            # FastAPI route handlers
│   ├── tests/             # Backend API tests
│   ├── crud.py
│   ├── main.py
│   ├── schemas.py
│   └── requirements.txt
├── frontend/
│   ├── src/               # React pages, API client, and styles
│   ├── package.json
│   └── vite.config.js
└── README.md
```

## Prerequisites

- Python 3.10 or later
- Node.js 20 or later and npm
- MySQL 8 or compatible MySQL server
- A Google Gemini API key for AI responses

## MySQL setup

Create the database if it does not already exist:

```sql
CREATE DATABASE hospital_ai_receptionist
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
```

The backend creates missing SQLAlchemy model tables at startup. It does not insert example patient, doctor, or hospital information. Populate existing records through your trusted database process; the UI and API display only stored records.

## Backend setup

From the project directory, create and activate a virtual environment and install dependencies:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` with your own database URL and Gemini API key. Keep this file private and do not commit it:

```dotenv
DATABASE_URL=mysql+pymysql://root:your_password@localhost:3306/hospital_ai_receptionist
GEMINI_API_KEY=your_Gemini_API_key
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

Start the API from the `backend` directory:

```powershell
uvicorn main:app --reload
```

The backend listens at `http://127.0.0.1:8000`. Interactive API documentation is available at `http://127.0.0.1:8000/docs`; the OpenAPI JSON is at `/openapi.json`.

## Frontend setup

In another terminal:

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Vite serves the dashboard at `http://localhost:5173`. The Axios base URL defaults to `http://127.0.0.1:8000`; override it in `frontend/.env` with `VITE_API_BASE_URL` when needed. Configure `CORS_ORIGINS` in the backend environment to allow the frontend origin.

## Main features

- Dashboard totals and upcoming scheduled visits use live API records.
- Patient registration, search, and patient record listing.
- Registered doctor information and availability listing.
- Appointment booking with date, working-hours, and duplicate-time validation.
- Appointment cancellation requiring confirmation and appointment rescheduling.
- Appointment history with patient, status, and date filters.
- AI receptionist chat, patient-linked conversation history, appointment workflows, and FAQ-style administrative questions.
- Registered hospital departments, services, and optional details. Unavailable data is clearly marked rather than invented.

## API overview

- `GET/POST /patients/`, `GET /patients/{patient_id}`
- `GET/POST /doctors/`, `GET /doctors/{doctor_id}`
- `GET/POST /appointments/`, `GET /appointments/{appointment_id}`
- `POST /appointments/{appointment_id}/cancel`
- `POST /appointments/{appointment_id}/reschedule`
- `GET /doctor-availability/{doctor_id}`
- `GET /hospital-info/`
- `POST /chat`
- `GET /conversations/patient/{patient_id}`

See `/docs` for request fields, response models, and the complete route list.

## Testing

Run backend tests from `backend`:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest
```

Build the frontend from `frontend`:

```powershell
npm run build
```

API tests use an isolated SQLite test database; they do not require or modify the configured MySQL database. The test suite checks patient validation, doctor and hospital-information reads, booking availability and duplicate-slot rejection, cancellation, rescheduling, appointment filters, conversation persistence, and CORS.

