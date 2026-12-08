# DeadLink Detective

DeadLink Detective is a local website link auditor. Submit a webpage to extract and check its hyperlinks, review a saved report, search and filter results, and export a report as CSV.

## Overview

The application has a Vite-powered frontend and a FastAPI backend. The backend checks links found in a submitted webpage and stores scan reports in SQLite.

| Component | Technology |
| --- | --- |
| Frontend | Node.js, npm, Vite |
| Backend | Python, FastAPI |
| Database | SQLite |
| Container orchestration | Docker Compose |

### Architecture

- The frontend is served at `http://localhost:5173`; the backend API is available at `http://localhost:8000`.
- Docker Compose starts the frontend and backend as separate services on its default network, where services can reach one another by service name.
- In local development, SQLite is stored at `backend/deadlink.db`. In Docker, SQLite is stored at `/data/deadlink.db`, with `/data` backed by the `deadlink-data` named volume.

## Prerequisites

| For | Requirement |
| --- | --- |
| Local development | Python 3.10 or newer and Node.js 18 or newer |
| Docker setup | Docker Desktop or Docker Engine with the Docker Compose plugin |

## Local development

Use this setup to work on the frontend and backend directly on your machine, without Docker.

### Backend

From the repository root, open a terminal and run:

```bash
cd backend
python -m venv .venv
```

Activate the environment, then install dependencies and start the API:

```powershell
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

On macOS or Linux, activate the environment with `source .venv/bin/activate` instead of the PowerShell command.

### Frontend

Open a second terminal at the repository root:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal (usually `http://localhost:5173`). FastAPI's interactive API documentation is at `http://localhost:8000/docs`. Local scan data is stored in `backend/deadlink.db`.

## Docker Compose

Use this setup to build and run both services together in containers. Compose publishes the frontend and backend ports to your machine and puts both services on a shared network.

### Build and start

From the repository root:

```bash
docker compose build
docker compose up -d
```

Alternatively, build and start in one command with `docker compose up --build -d`.

### Access the application

| Service | URL |
| --- | --- |
| Frontend | [http://localhost:5173](http://localhost:5173) |
| Backend API | [http://localhost:8000](http://localhost:8000) |
| API documentation | [http://localhost:8000/docs](http://localhost:8000/docs) |

### Check status and logs

```bash
docker compose ps
docker compose logs -f
```

Press `Ctrl+C` to stop following logs; this does not stop the containers.

### Stop services and manage data

Stop and remove the containers and Compose network:

```bash
docker compose down
```

Scan history is persisted in the `deadlink-data` Docker named volume and remains available after stopping and restarting the services. To also remove the volume and its stored data:

```bash
docker compose down -v
```

**Warning:** Removing the volume permanently deletes the saved Docker scan history.

### Troubleshooting

- **Docker is unavailable:** Start Docker Desktop or the Docker Engine, then check Compose with `docker compose version`.
- **A port is already in use:** Free port `5173` or `8000`, or change the corresponding published port in `docker-compose.yml`.
- **A service fails to start:** Check its output with `docker compose logs -f`; after changing project files, rebuild with `docker compose up --build -d`.
- **Scan history is missing:** Confirm you did not run `docker compose down -v`, which removes the data volume.
- **Backend image build fails on another platform:** The committed Python wheelhouse targets Linux x86_64 with Python 3.12. Docker builds on a different architecture may not have compatible wheels.

## Safety and scope

Each scan fetches one submitted webpage and checks the links found in its returned HTML. It does not recursively crawl linked pages or execute page JavaScript. Requests are limited to HTTP and HTTPS, reject local and private network destinations (including resolved DNS addresses), use bounded concurrency, cap timeouts and response sizes, and validate redirect destinations. Some sites block automated requests; responses such as 403 and 429 are therefore reported as **Unknown**.
