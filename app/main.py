from fastapi import FastAPI, Depends
from sqlmodel import Session, text

from app.auth.router import router as auth_router
from app.routes.ai import router as ai_router
from app.routes.inspections import router as inspections_router
from app.routes.activities import router as activities_router
from app.routes.devices import router as devices_router
from app.routes.files import router as files_router
from app.routes.support import router as support_router
from app.db.session import get_session


app = FastAPI(
    title="SecondLife API",
    description="Backend API for SecondLife",
    version="1.0.0"
)

app.include_router(auth_router)
app.include_router(ai_router)
app.include_router(inspections_router)
app.include_router(devices_router)
app.include_router(activities_router)
app.include_router(files_router)
app.include_router(support_router)

@app.get("/")
def home():
    return {
        "message": "SecondLife API is running"
    }

@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }

@app.get("/health/db")
def health_db(session: Session = Depends(get_session)):
    session.exec(text("SELECT 1"))
    return {"database": "connected"}