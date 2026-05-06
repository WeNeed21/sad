from fastapi import HTTPException, Request

from app.database import firebase_db


def get_bearer_token(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "").strip()
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing session token")
    token = auth_header[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Missing session token")
    return token


def require_session(request: Request, *roles: str) -> dict:
    token = get_bearer_token(request)
    session = firebase_db.get_session(token)
    if not session:
        raise HTTPException(status_code=401, detail="Session expired or invalid")
    if roles and session.get("role") not in roles:
        raise HTTPException(status_code=403, detail="Permission denied")
    return session
