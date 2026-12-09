# Jenkins Log Intelligence Engine & Dashboard
## Complete Installation & Running Guide

This guide covers step-by-step instructions on how to set up and run the application after downloading or cloning it from GitHub.

---

### Prerequisites
Before you begin, ensure you have the following installed on your machine:
1. **Python 3.11+** (Make sure Python is added to your PATH)
2. **Node.js (v18+)** and **npm**

---

### Step 1: Extract and Open the Project
1. If you downloaded a `.zip` file from GitHub, extract it to a folder on your computer.
2. Open your terminal (or Command Prompt / PowerShell) and navigate into the extracted root folder.

---

### Step 2: Backend Setup
The backend requires a Python Virtual Environment to keep dependencies isolated.

1. **Navigate to the backend directory:**
   ```bash
   cd backend
   ```
2. **Create the virtual environment:**
   ```bash
   python -m venv venv
   ```
3. **Activate the virtual environment:**
   - **Windows:**
     ```bash
     .\venv\Scripts\activate
     ```
   - **Mac/Linux:**
     ```bash
     source venv/bin/activate
     ```
   *(You should see `(venv)` appear at the start of your terminal prompt).*

4. **Install backend dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
5. **Set up your Environment Variables:**
   - Copy `backend/.env.example` to `backend/.env` and open it in any text editor.
   - Fill in a GitHub token to analyse real CI failures, and optionally a free LLM (Groq free tier, or a local Ollama model; no paid API is used):
     ```env
     GITHUB_TOKEN=your_fine_grained_token_with_actions_read
     SIMULATION_MODE=false
     GROQ_API_KEY=your_free_groq_api_key_here
     OLLAMA_URL=http://localhost:11434
     REDIS_URL=sqla+sqlite:///celery_broker.sqlite
     CELERY_RESULT_BACKEND=db+sqlite:///celery_results.sqlite
     DATABASE_URL=sqlite+aiosqlite:///./jenkins_logs.db
     ```
     *(Note: Keep the SQLite URLs as they are configured to bypass the need for Redis).*

6. **Initialize the Database & Workers:**
   ```bash
   python init_db.py
   ```
   *(This creates the database files and populates your simulated worker nodes).*

---

### Step 3: Frontend Setup
1. Open a **new, separate terminal window**.
2. **Navigate to the frontend directory:**
   ```bash
   cd frontend
   ```
3. **Install the Node dependencies:**
   ```bash
   npm install
   ```

---

### Step 4: Running the Application
You will need **4 separate terminal windows** open simultaneously to run the full simulated CI/CD architecture.

**Terminal 1: FastAPI Backend Server**
```bash
cd backend
.\venv\Scripts\activate
uvicorn main:app --reload --port 8000
```

**Terminal 2: React Frontend Dashboard**
```bash
cd frontend
npm run dev
```

**Terminal 3: Celery Worker Nodes**
This process simulates the physical computers (nodes) that execute the CI/CD jobs.
```bash
cd backend
.\venv\Scripts\activate
celery -A core.celery_app worker -l info -P threads
```

**Terminal 4: Celery Beat Scheduler**
This process assigns queued jobs to workers every 5 seconds. With `SIMULATION_MODE=true` it also simulates developers randomly pushing code (the dashboard then shows a SIMULATION MODE badge).
```bash
cd backend
.\venv\Scripts\activate
celery -A core.celery_app beat -l info
```

---

### Step 5: View the Application
Once all 4 terminals are running successfully, open your web browser and go to:
**http://localhost:5173**

You will see the pipeline filling up with jobs, worker nodes claiming tasks and experiencing load, and the Intelligence Hub analyzing failed logs in real-time!
