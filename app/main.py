from fastapi import FastAPI

app = FastAPI(
    title="SecondLife ID API",
    description="Backend API for SecondLife ID",
    version="1.0.0"
)

@app.get("/")
def home():
    return {
        "message": "SecondLife ID API is running"
    }

@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }