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

This Docker image can also run as a Render Web Service. Create a new Web Service
from this GitHub repository, choose **Docker** as the runtime and the **Free**
instance type. The image runs migrations and initializes the app at startup.

Set these environment variables in Render (replace the hostname after Render
assigns the service URL):

| Variable | Value |
| --- | --- |
| `DJANGO_SECRET_KEY` | A newly generated, strong secret |
| `DJANGO_DEBUG` | `False` |
| `DJANGO_ALLOWED_HOSTS` | `<service>.onrender.com,localhost,127.0.0.1` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://<service>.onrender.com` |
| `ICMS_BOOTSTRAP_ADMIN_EMAIL` | Email for the initial administrator |
| `ICMS_BOOTSTRAP_ADMIN_PASSWORD` | A unique password for the initial administrator |

Render provides the `PORT` variable used by the container. No custom start
command is required. Free services can sleep when idle and have an ephemeral
filesystem, so this configuration is for demos only: the SQLite database and
uploaded files can be lost when the service restarts or redeploys.

## Free Demo Deployment (Vercel)

Vercel runs Django as a serverless Python function. Create a Supabase PostgreSQL
project first, then import this GitHub repository into Vercel and select the
Django/Python framework preset. Add these environment variables before the
first deployment:

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | Supabase shared transaction-pooler URI (port `6543`) with SSL enabled |
| `DJANGO_SECRET_KEY` | A newly generated, strong secret |
| `DJANGO_DEBUG` | `False` |
| `DJANGO_ALLOWED_HOSTS` | `<project>.vercel.app` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://<project>.vercel.app` |
| `ICMS_BOOTSTRAP_ADMIN_EMAIL` | Email for the initial administrator |
| `ICMS_BOOTSTRAP_ADMIN_PASSWORD` | A unique password for the initial administrator |

Set the project hostname to the Vercel URL assigned to the project. The Vercel
build command collects static files, applies database migrations, initializes
system data, and trains the AI models for the function bundle. The free demo
does not provide durable local file uploads or a continuously running Celery
worker/beat; SLA checks are not scheduled, and the console email backend does
not send real email. Do not use it for real complaint data.

For Vercel, use the Supabase connection parameters as separate environment
variables instead of `DATABASE_URL`: `POSTGRES_DB=postgres`,
`POSTGRES_USER` (copy the full user value shown by Supabase),
`POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT=6543`, and
`POSTGRES_SSLMODE=require`. These settings take precedence over `DATABASE_URL`.
