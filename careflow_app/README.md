# CareFlow AI - Flask + PostgreSQL Application

A modern hospital management system built with **Flask**, **PostgreSQL**, **SQLAlchemy**, and **vanilla JavaScript/CSS**.

## Tech Stack

- **Backend**: Flask 3.0, SQLAlchemy 2.0, Flask-Migrate, Flask-Login
- **Database**: PostgreSQL (production) / SQLite (development)
- **Frontend**: Vanilla JavaScript (ES6+), Custom CSS (CSS Variables), Chart.js
- **Architecture**: Modular blueprints, RESTful API, Server-side rendering with Jinja2

## Features

- **Role-Based Access Control**: Admin, Head Nurse, Doctor, Assistant Doctor, Nurse, Family
- **Patient Management**: Admission, discharge, transfer, clinical records
- **Bed Management**: Real-time ward maps, allocation, cleaning workflow
- **AI Clinical Assistant**: NLP-based clinical note generation with doctor approval workflow
- **Nursing Operations**: Task management, vitals tracking, medication administration, handovers
- **Communications**: Multi-channel staff chat (ER, ICU, Pharmacy, General)
- **Reports & Analytics**: Operations, clinical outcomes, financial, quality metrics
- **Real-time Updates**: Polling-based KPI refresh, notifications, bed status

## Quick Start

### Prerequisites
- Python 3.11+
- PostgreSQL 14+ (or use SQLite for development)
- Git

### Installation

```bash
# Clone repository
git clone https://github.com/Akhi-crypto/CAREFLOW-AI-DEVL.git
cd CAREFLOW-AI-DEVL/careflow_app

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your database URL and secret key

# Initialize database
flask init-db
flask seed-demo

# Run development server
flask run
```

Visit `http://localhost:5000` - Login with any demo account (PIN: `admin123`):
- Admin: `ADM001`
- Head Nurse: `HN001`
- Doctor: `DOC001`
- Assistant Doctor: `ADOC001`
- Nurse: `NUR001`
- Family: `FAM001`

## Project Structure

```
careflow_app/
├── app/
│   ├── __init__.py          # App factory, extensions
│   ├── models.py            # SQLAlchemy models
│   ├── routes/              # Blueprint routes
│   │   ├── main.py          # Landing, health
│   │   ├── auth.py          # Login, logout, profile
│   │   ├── dashboard.py     # Role-based dashboards
│   │   ├── patients.py      # Patient CRUD
│   │   ├── beds.py          # Bed/ward management
│   │   ├── nursing.py       # Tasks, vitals, meds, handovers
│   │   ├── ai_assistant.py  # AI clinical notes
│   │   ├── comms.py         # Chat, announcements
│   │   ├── reports.py       # Analytics, exports
│   │   └── api.py           # REST API endpoints
│   ├── templates/           # Jinja2 templates
│   │   ├── base.html
│   │   ├── auth/
│   │   ├── dashboard/
│   │   ├── patients/
│   │   ├── beds/
│   │   ├── nursing/
│   │   ├── ai/
│   │   ├── comms/
│   │   ├── reports/
│   │   └── errors/
│   └── static/
│       ├── css/main.css
│       └── js/main.js
├── migrations/              # Flask-Migrate versions
├── run.py                   # Entry point + CLI commands
├── requirements.txt
├── .env.example
└── .gitignore
```

## Key Models

- **User** - Staff & family with RBAC
- **Patient** - Demographics, clinical, admission
- **Visit** - Clinical encounters with vitals
- **Bed/Ward** - 3-state lifecycle (Available→Occupied→Cleaning)
- **ClinicalNote** - AI-generated + doctor approval
- **NursingTask/Medication** - Task & medication management
- **Billing/Service** - Financial tracking
- **ChatMessage/Notification** - Communications

## API Endpoints

All API routes under `/api/`:
- `GET /api/patients` - List patients (paginated, filtered)
- `GET /api/patients/:id` - Patient details
- `POST /api/visits` - Record vitals
- `GET /api/beds` - Bed status
- `POST /api/beds/:id/allocate` - Allocate bed
- `GET /api/tasks` - Nursing tasks
- `POST /api/medications/:id/administer` - Give medication
- `GET /api/kpis` - Dashboard KPIs
- `GET /api/chat/messages/:channel` - Chat messages
- `POST /api/chat/messages` - Send message

## Database Migrations

```bash
# Create migration
flask db migrate -m "Description"

# Apply migrations
flask db upgrade
```

## Deployment

### Production Checklist
- [ ] Set `FLASK_ENV=production`
- [ ] Use strong `SECRET_KEY`
- [ ] Configure PostgreSQL with connection pooling
- [ ] Set up reverse proxy (nginx)
- [ ] Use Gunicorn/uWSGI
- [ ] Enable HTTPS
- [ ] Configure logging
- [ ] Set up backups

### Docker (Optional)
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
EXPOSE 5000
CMD ["gunicorn", "-b", "0.0.0.0:5000", "run:app"]
```

## Data Engineering Pipeline

The `data_engineering/` folder contains a complete ETL pipeline:
- **Ingestion** → **Quality Assessment** → **Transformation** → **Storage (SQLite/PostgreSQL)** → **BI (Metabase)**
- Run: `cd data_engineering && python scripts/01_ingest.py && python scripts/02_quality.py && python scripts/03_transform.py`
- Launch BI: `python scripts/run_metabase.py` (requires Java 11+)

## License

MIT License - See LICENSE file

## Team

- Akhilesh Patil
- Atharva Dalvi
- Arjun Deshmukh