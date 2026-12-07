# DeadLink Detective

DeadLink Detective is a local website link auditor. Submit one webpage to extract and check its hyperlinks, review a saved report, search and filter results, and export a report as CSV.

## Requirements

- Python 3.10 or newer
- Node.js 18 or newer
- Docker Desktop (optional)

## Run locally

Start the API in one terminal:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Start the frontend in another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal (usually `http://localhost:5173`). FastAPI's interactive API documentation is at `http://localhost:8000/docs`. The SQLite database is created at `backend/deadlink.db`.

## Docker

From the repository root, run `docker compose up --build`. The application is available at `http://localhost:5173` and the API at `http://localhost:8000/docs`. Scan data is persisted in the `deadlink-data` volume.

## Safety and scope

Each scan fetches one submitted webpage and checks the links found in its returned HTML. It does not recursively crawl linked pages or execute page JavaScript. Requests are limited to HTTP and HTTPS, reject local and private network destinations (including resolved DNS addresses), use bounded concurrency, cap timeouts and response sizes, and validate redirect destinations. Some sites block automated requests; responses such as 403 and 429 are therefore reported as **Unknown**.

## 🐳 Run with Docker

### Prerequisites
- Docker
- Docker Compose

### Start the application

Clone the repository:

```bash
git clone https://github.com/siri09022006-bot/DeadLink-Detective.git
cd DeadLink-Detective
```

Build and start both containers:

```bash
docker compose up --build -d
```

### Access the application

- Frontend: http://localhost:5173
- Backend API: http://localhost:8000
- API Documentation: http://localhost:8000/docs

### Stop the application

```bash
docker compose down
```

### Stop containers and remove stored data

```bash
docker compose down -v
```

**Note:** The backend uses a Docker named volume to persist scan history across container restarts. The committed dependency wheelhouse is intended for Linux x86_64 with Python 3.12.
