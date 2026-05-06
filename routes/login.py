from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.database import firebase_db, hash_password, now_ms, verify_password
from routes.common import get_bearer_token


router = APIRouter(prefix="/api", tags=["auth"])


class LoginRequest(BaseModel):
    role: str
    idCode: str
    password: str


class RegisterRequest(BaseModel):
    firstName: str
    lastName: str
    studentId: str
    weight: float | None = None
    height: float | None = None
    password: str


@router.post("/login")
def login(request: LoginRequest):
    firebase_db.ensure_seed_data()

    role = request.role.strip().upper()
    user_id = request.idCode.strip()
    password = request.password

    if role == "STUDENT":
        student = firebase_db.get_student(user_id)
        if not student or not verify_password(password, student.get("auth")):
            raise HTTPException(status_code=401, detail="Invalid student credentials")
        display_name = student.get("profile", {}).get("name") or user_id
    elif role == "NURSE":
        nurse = firebase_db.get_nurse(user_id)
        if not nurse or not verify_password(password, nurse.get("auth")):
            raise HTTPException(status_code=401, detail="Invalid nurse credentials")
        display_name = nurse.get("name") or user_id
    else:
        raise HTTPException(status_code=400, detail="Unsupported role")

    session = firebase_db.create_session(user_id=user_id, role=role, display_name=display_name)
    return {
        "token": session["token"],
        "role": role,
        "userId": user_id,
        "displayName": display_name,
    }


@router.post("/register")
def register(request: RegisterRequest):
    firebase_db.ensure_seed_data()

    student_id = request.studentId.strip()
    if not student_id:
        raise HTTPException(status_code=400, detail="Missing studentId")

    existing = firebase_db.get_student(student_id)
    if existing:
        raise HTTPException(status_code=409, detail="Student already exists")

    full_name = f"{request.firstName.strip()} {request.lastName.strip()}".strip()
    created_at = now_ms()
    student_record = {
        "studentId": student_id,
        "role": "STUDENT",
        "auth": hash_password(request.password),
        "profile": {
            "studentId": student_id,
            "firstName": request.firstName.strip(),
            "lastName": request.lastName.strip(),
            "name": full_name or student_id,
            "weight": request.weight,
            "height": request.height,
        },
        "createdAt": created_at,
        "updatedAt": created_at,
    }
    firebase_db.save_student(student_id, student_record)
    return {"ok": True, "studentId": student_id}


@router.post("/logout")
def logout(request: Request):
    token = get_bearer_token(request)
    firebase_db.delete_session(token)
    return {"ok": True}
