from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.database import firebase_db, now_ms
from routes.common import require_session


router = APIRouter(prefix="/api", tags=["student"])


class MedicineRequest(BaseModel):
    medicineName: str
    reason: str
    quantity: int = 1
    timestamp: int | None = None


def _student_or_404(student_id: str) -> dict:
    student = firebase_db.get_student(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return student


def _build_summary(student: dict, logs: list[dict]) -> dict[str, str]:
    profile = student.get("profile", {})
    weight = profile.get("weight")
    height = profile.get("height")
    bmi = None
    if weight and height:
        height_m = float(height) / 100
        if height_m > 0:
            bmi = round(float(weight) / (height_m * height_m), 1)

    summary_parts = []
    if bmi is not None:
        summary_parts.append(f"ค่า BMI โดยประมาณอยู่ที่ {bmi}")
    if logs:
        summary_parts.append(f"มีประวัติการเบิกยาล่าสุด {logs[0].get('medicineName', 'ไม่ระบุ')}")
    else:
        summary_parts.append("ยังไม่มีประวัติการเบิกยาในระบบ")

    if bmi is not None and bmi < 18.5:
        tips = "ควรดูแลมื้ออาหารให้เพียงพอและพักผ่อนให้เหมาะสม หากมีอาการอ่อนเพลียให้ติดต่อห้องพยาบาล"
    elif bmi is not None and bmi >= 25:
        tips = "ควรติดตามน้ำหนักและเลือกอาหารหวานมันให้น้อยลง พร้อมเพิ่มกิจกรรมทางกายสม่ำเสมอ"
    elif logs:
        tips = "หากอาการยังไม่ดีขึ้นหลังรับยา ควรแจ้งครูพยาบาลหรือผู้ดูแลทันที"
    else:
        tips = "หากมีอาการผิดปกติหรือไม่สบาย สามารถติดต่อห้องพยาบาลของโรงเรียนได้ทันที"

    return {
        "summary": " | ".join(summary_parts) if summary_parts else "ยังไม่มีข้อมูลสุขภาพเพียงพอสำหรับการสรุป",
        "tips": tips,
    }


@router.get("/student/profile")
def student_profile(request: Request):
    session = require_session(request, "STUDENT")
    student = _student_or_404(session["userId"])
    return {"name": student.get("profile", {}).get("name") or session.get("displayName") or "นักเรียน"}


@router.get("/student/last-medicine")
def last_medicine(request: Request):
    session = require_session(request, "STUDENT")
    logs = firebase_db.list_logs(student_id=session["userId"])
    if not logs:
        return {"medicineName": None, "timestamp": None}
    latest = logs[0]
    return {
        "medicineName": latest.get("medicineName"),
        "timestamp": latest.get("timestamp"),
    }


@router.get("/student/ai-summary")
def ai_summary(request: Request):
    session = require_session(request, "STUDENT")
    student = _student_or_404(session["userId"])
    logs = firebase_db.list_logs(student_id=session["userId"])
    return _build_summary(student, logs)


@router.post("/student/medicine")
def log_student_medicine(request: Request, payload: MedicineRequest):
    session = require_session(request, "STUDENT")
    student_id = session["userId"]
    student = _student_or_404(student_id)

    if not payload.medicineName.strip():
        raise HTTPException(status_code=400, detail="Missing medicineName")

    entry = {
        "studentId": student_id,
        "studentName": student.get("profile", {}).get("name") or session.get("displayName") or student_id,
        "medicineName": payload.medicineName.strip(),
        "reason": payload.reason.strip(),
        "quantity": max(1, int(payload.quantity or 1)),
        "timestamp": int(payload.timestamp or now_ms()),
    }
    log_id = firebase_db.create_medicine_log(entry)
    firebase_db.update(
        f"students/{student_id}",
        {
            "updatedAt": now_ms(),
            "lastMedicine": {
                "medicineName": entry["medicineName"],
                "timestamp": entry["timestamp"],
            },
        },
    )
    return {"ok": True, "logId": log_id, "entry": entry}


@router.get("/medicines")
def medicines(request: Request):
    require_session(request, "STUDENT", "NURSE")
    firebase_db.ensure_seed_data()
    return firebase_db.list_medicines()


@router.get("/school/contact")
def school_contact(request: Request):
    require_session(request, "STUDENT", "NURSE")
    firebase_db.ensure_seed_data()
    return firebase_db.get_school_contact()


@router.get("/medicine-history")
def medicine_history(request: Request):
    session = require_session(request, "STUDENT", "NURSE")
    if session["role"] == "NURSE":
        return firebase_db.list_logs()
    return firebase_db.list_logs(student_id=session["userId"])
