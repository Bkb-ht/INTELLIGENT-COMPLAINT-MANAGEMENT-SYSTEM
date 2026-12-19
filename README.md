# Intelligent Complaint Management System

An AI-assisted web application for submitting, assigning, and resolving
community complaints. It includes a citizen portal, staff workspaces, admin
tools, REST APIs, analytics, and an AI-assisted triage workflow.

> This repository is a demonstration project. Do not use it to store real
> personal, financial, or sensitive complaint data.

## Features

- **Four user roles:** citizens, department staff, administrators, and super
  administrators, with role-based access controls.
- **Complaint workflows:** submissions, status timelines, staff assignment,
  information requests, replies, reopenings, and satisfaction ratings.
- **AI-assisted triage:** category and priority suggestions, sentiment,
  summaries, and duplicate detection. Staff can review and override suggestions.
- **Operations:** departments, categories, workload balancing, SLA rules,
  escalation tasks, and audit history.
- **Reports:** dashboards and CSV, Excel, and PDF exports.
- **REST API:** complaint, department, category, notification, and JWT
  authentication endpoints.

## Technology

- Python and Django
- Django REST Framework and Simple JWT
- scikit-learn and NumPy
- PostgreSQL (Docker deployment) or SQLite (local development)
- Bootstrap, Chart.js, and WhiteNoise
- Docker Compose, Redis, and Celery for the multi-service setup

## Run locally

You need Python 3.12 or 3.13 and pip. The default local configuration uses
SQLite, so PostgreSQL and Redis are not required for this setup.

### Windows PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo_data
python manage.py runserver
```

If you use Python 3.12 instead, replace `py -3.13` with `py -3.12`.

If PowerShell blocks virtual-environment activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### macOS or Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo_data
python manage.py runserver
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The demo seeding command
creates sample users and complaints and trains the local AI models. The demo
accounts use the password `DemoPass123!`:

| Role | Email |
| --- | --- |
| Citizen | `citizen@icms.local` |
| Staff | `staff.util@icms.local` |
| Administrator | `admin@icms.local` |
| Super administrator | `superadmin@icms.local` |

These are predictable demo credentials. Use them only on a local development
database, and do not run `seed_demo_data` on a public deployment.

## Run tests

With the virtual environment activated:

```bash
python -m pytest -v
```

## Run with Docker Compose

Install and start Docker Desktop (Windows/macOS) or Docker Engine (Linux), then
run:

```bash
docker compose up --build
```

Compose starts PostgreSQL, Redis, the Django web app, a Celery worker, and Celery
Beat. The web app is available at [http://localhost:8000](http://localhost:8000).
Database and uploaded media are stored in Docker volumes. To stop the services,
press `Ctrl+C`; then run `docker compose down` to remove the containers while
keeping the named volumes.

To create an administrator, open a second terminal while Compose is running and
run:

```bash
docker compose exec web python manage.py createsuperuser
```

For local environment-variable examples, see [`.env.example`](./.env.example).

## Deploy to Vercel

Vercel detects Django from `manage.py` and runs it with the Python runtime.
This project includes a Vercel build configuration; you do not need to choose
Docker or run `collectstatic` yourself.

### 1. Create a persistent PostgreSQL database

This guide uses Supabase. In the Supabase project, open the database connection
details and choose the **Session pooler**. Use its host and full username as
shown. Do not add a URL scheme or brackets around the host.

### 2. Import the GitHub repository

In Vercel, create a project from this repository. Keep the Root Directory at the
repository root and use the detected Django/Python framework. Do not select the
Docker runtime.

### 3. Add Production environment variables

In the Vercel project, open **Settings → Environment Variables** and add these
values for the **Production** environment:

| Name | Value |
| --- | --- |
| `POSTGRES_DB` | `postgres` |
| `POSTGRES_USER` | The full Supabase Session pooler username (often `postgres.<project-ref>`) |
| `POSTGRES_PASSWORD` | The database password set in Supabase |
| `POSTGRES_HOST` | The Supabase Session pooler host |
| `POSTGRES_PORT` | `5432` |
| `POSTGRES_SSLMODE` | `require` |
| `DJANGO_SECRET_KEY` | A new, long random secret |
| `DJANGO_DEBUG` | `False` |
| `ICMS_BOOTSTRAP_ADMIN_EMAIL` | Email address for the initial super administrator |
| `ICMS_BOOTSTRAP_ADMIN_PASSWORD` | A unique, strong password for that account |

You can generate a Django secret locally with:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Use the separate `POSTGRES_*` settings above rather than `DATABASE_URL`.
`POSTGRES_DB` takes precedence if both are set. Enable Vercel's **System
Environment Variables** in project settings; Django uses Vercel's deployment
hostnames for allowed-host and CSRF checks.

### 4. Deploy

Deploy the Production branch. During a Production build, `vercel_build.py` runs
Django migrations and initializes the system, including the first administrator
if both bootstrap credentials are set. Vercel collects and serves static files.
Preview builds skip database setup and are not ready for use; use the Production
deployment unless you configure an isolated preview database and migrations.

## Deployment limitations

- Vercel Functions do not have persistent local storage. Complaint attachments
  currently use local disk, so they are not supported reliably on Vercel. Add
  external object storage before using attachments.
- The Vercel setup does not run the separate Celery Beat service, so scheduled
  SLA escalation is not active.
- The default email backend writes messages to the console; it does not send
  email.
- Supabase free-tier projects may pause after inactivity.

For a complete deployment with persistent media and background workers, use a
host that supports a persistent filesystem or configure managed object storage
and a separate task worker.
