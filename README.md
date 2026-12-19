# Intelligent Complaint Management System (ICMS)

An AI-assisted full-stack complaint management platform built with **Python**, **Django**, **Django REST Framework**, **scikit-learn**, **Bootstrap 5**, and **Chart.js** (with **PostgreSQL** & **Docker Compose** support).

## Key Features

- **Role-Based Access Control (4 Roles)**:
  - **Citizen / Customer**: Register, submit complaints with attachments, track status timelines, reply to information requests, reopen resolved cases, and submit CSAT ratings.
  - **Department Staff**: View assigned & department complaints, inspect AI recommendations (category, confidence, priority, sentiment, extractive summary, similar/duplicate complaints), accept or override AI suggestions, post public replies or internal notes.
  - **Administrator**: Manage users, departments, categories, staff assignments, workload balancing, SLA escalation rules, and analytics exports.
  - **Super Administrator**: Full system visibility plus immutable security/operational audit logs.
- **AI & NLP Triage Engine (`ai_engine/`)**:
  - **Category Classification**: TF-IDF + Logistic Regression baseline with confidence threshold checking (`AI_CONFIDENCE_THRESHOLD`).
  - **Priority Prediction**: Hybrid TF-IDF + Logistic Regression combined with explicit safety/urgency guardrails (`Low`, `Medium`, `High`, `Critical`).
  - **Duplicate Detection**: TF-IDF + cosine similarity against existing complaints (`AI_DUPLICATE_THRESHOLD`).
  - **Sentiment Analysis**: Tone estimation (`Positive`, `Neutral`, `Negative`) decoupled from urgency.
  - **Extractive Summarization**: Concise staff-facing summary preserving the original submission.
  - **Human-in-the-Loop Design**: AI predictions live in `AIPrediction` separately from staff-confirmed category/priority so model guesses never silently overwrite operational decisions.
- **REST API + JWT**: `/api/complaints/`, `/api/departments/`, `/api/categories/`, `/api/notifications/`, and `/api/auth/token/`.
- **Analytics & Exports**: Interactive Chart.js dashboards plus filtered **CSV**, **Excel (`.xlsx`)**, and **PDF** report exports.

## Local Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

python manage.py makemigrations
python manage.py migrate
python manage.py seed_demo_data
python manage.py runserver
```

Open `http://127.0.0.1:8000` and sign in with one of the demo accounts:
- Citizen: `citizen@icms.local` / `DemoPass123!`
- Staff: `staff.util@icms.local` / `DemoPass123!`
- Admin: `admin@icms.local` / `DemoPass123!`
- Super Admin: `superadmin@icms.local` / `DemoPass123!`

## Running Tests

```powershell
.\.venv\Scripts\pytest.exe -v
```

## Docker (PostgreSQL + Gunicorn)

```bash
cp .env.example .env
docker compose up --build
```

## Free Demo Deployment (Render)

Create a Supabase PostgreSQL project, then create a Render **Web Service** from
this GitHub repository. Select the `main` branch, **Docker** runtime, and **Free**
instance type. Choose a Render region close to the Supabase project.

Add these environment variables to the Render service. Use the Supabase
**Session pooler** connection parameters (port `5432`) for this long-running
Docker service:

| Variable | Value |
| --- | --- |
| `POSTGRES_DB` | `postgres` |
| `POSTGRES_USER` | Full user shown by Supabase, e.g. `postgres.<project-ref>` |
| `POSTGRES_PASSWORD` | Supabase database password |
| `POSTGRES_HOST` | Host shown for the Supabase Session pooler |
| `POSTGRES_PORT` | `5432` |
| `POSTGRES_SSLMODE` | `require` |
| `DJANGO_SECRET_KEY` | A newly generated, strong secret |
| `DJANGO_DEBUG` | `False` |
| `DJANGO_ALLOWED_HOSTS` | `<service>.onrender.com,localhost,127.0.0.1` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://<service>.onrender.com` |
| `ICMS_BOOTSTRAP_ADMIN_EMAIL` | Email for the initial administrator |
| `ICMS_BOOTSTRAP_ADMIN_PASSWORD` | A unique password for the initial administrator |

The Dockerfile runs migrations and initializes the app on startup, using
Render's `PORT`; no custom start command is needed. The free web service sleeps
when idle, and uploaded files are stored on an ephemeral filesystem. Supabase's
free database may pause after inactivity. This setup is for demos only:
scheduled SLA checks and real email delivery are not configured. Do not use it
for real complaint data.
