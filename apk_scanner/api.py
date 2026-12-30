"""Local MVP composition root."""

from fastapi import FastAPI

from .limits import RequestLimit
from .routes import scans, sessions

app = FastAPI(title="PhishermanAI APK Scanner", version="0.1.0")
app.add_middleware(RequestLimit)
app.include_router(sessions.router)
app.include_router(scans.router)


@app.get("/api/v1/health/live")
async def health():
    return {"status": "ok", "profile": "local"}
