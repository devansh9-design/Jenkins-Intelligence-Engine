# Jenkins Log Intelligence Engine & Dashboard

A full-stack application featuring a Python FastAPI backend and a dynamic React frontend designed to simulate a Jenkins CI/CD environment with intelligent log analysis using LLMs.

## Features
- **FastAPI Backend**: Handles webhooks, manages state in SQLite via SQLAlchemy, and serves an API.
- **Celery Task Queue**: Simulates random CI/CD job arrivals and dynamically assigns them to specialized worker nodes.
- **LLM Integration**: Uses Groq (or Anthropic fallback) to analyze failed build logs and suggest fixes.
- **React Dashboard**: A premium, real-time interface built with Vite and vanilla CSS (Glassmorphism, Dark mode) to visualize the pipeline tracker, worker grid, and intelligence hub.

## Prerequisites
- Python 3.11+
- Node.js (v18+)
- Redis Server (Must be running locally on `redis://localhost:6379/0` or configure `.env`)

## Setup Instructions

### 1. Backend Setup

1. Navigate to the backend directory:
   ```bash
   cd backend
   ```
2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   # On Windows
   .\venv\Scripts\activate
   # On macOS/Linux
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Set up the `.env` file in the `backend/` directory:
   ```env
   GROQ_API_KEY=your_groq_api_key_here
   ANTHROPIC_API_KEY=your_anthropic_api_key_here
   REDIS_URL=redis://localhost:6379/0
   DATABASE_URL=sqlite+aiosqlite:///./jenkins_logs.db
   ```
5. Initialize the database and workers:
   ```bash
   python init_db.py
   ```

### 2. Frontend Setup

1. Navigate to the frontend directory:
   ```bash
   cd frontend
   ```
2. Install dependencies:
   ```bash
   npm install
   ```

## Running the Application

You will need multiple terminal windows to run all services.

**Terminal 1: FastAPI Server**
```bash
cd backend
.\venv\Scripts\activate
uvicorn main:app --reload --port 8000
```

**Terminal 2: Celery Worker**
```bash
cd backend
.\venv\Scripts\activate
# On Windows, you must use threads or eventlet instead of prefork
celery -A core.celery_app worker -l info -P threads
```

**Terminal 3: Celery Beat (Scheduler)**
```bash
cd backend
.\venv\Scripts\activate
celery -A core.celery_app beat -l info
```

**Terminal 4: React Frontend**
```bash
cd frontend
npm run dev
```

Open the dashboard at `http://localhost:5173` to view the simulated CI/CD pipeline!
