import secrets
import time

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..services.state import expire, report_ttl, sessions

router = APIRouter()
bearer = HTTPBearer(auto_error=False)


@router.post("/api/v1/demo-session", status_code=201)
async def create_session():
    expire()
    if len(sessions) >= 1000:
        raise HTTPException(503, "Local session capacity reached.")
    token = secrets.token_urlsafe(32)
    sessions[token] = {"expires": time.monotonic() + report_ttl, "uploads": []}
    return {"access_token": token, "token_type": "bearer"}


async def owner(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    expire()
    if credentials is None or credentials.credentials not in sessions:
        raise HTTPException(401, "A valid demo session bearer token is required.")
    return credentials.credentials
