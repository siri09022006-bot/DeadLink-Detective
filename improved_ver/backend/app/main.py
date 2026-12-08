from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import Base, engine
from .migrations import upgrade_schema
from .routes.scans import router

Base.metadata.create_all(bind=engine)
upgrade_schema(engine)  # adds columns introduced after the MVP to an existing database

app = FastAPI(title="DeadLink Detective API", version="1.1.0", description="Local webpage link auditing API")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_credentials=False, allow_methods=["GET", "POST", "DELETE"], allow_headers=["*"])
app.include_router(router)


@app.get("/api/health", tags=["health"])
def health():
    return {"status": "ok"}
