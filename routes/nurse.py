from collections import Counter, defaultdict
from datetime import datetime

from fastapi import APIRouter, Request

from app.database import firebase_db, now_ms
from routes.common import require_session


router = APIRouter(prefix="/api/nurse", tags=["nurse"])


def _recent_logs() -> list[dict]:
    return firebase_db.list_logs()


def _format_timestamp(timestamp: int | str | None) -> str:
    try:
        value = int(timestamp or 0)
    except (TypeError, ValueError):
        return "-"
    if value <= 0:
        return "-"
    return datetime.fromtimestamp(value / 1000).strftime("%d/%m/%Y %H:%M")


@router.get("/logs")
def nurse_logs(request: Request):
    require_session(request, "NURSE")
    return _recent_logs()


@router.get("/analysis")
def nurse_analysis(request: Request):
    require_session(request, "NURSE")
    logs = _recent_logs()
    if not logs:
        return {"analysis": "ยังไม่มีข้อมูลการเบิกยาในระบบ จึงยังไม่สามารถสรุปแนวโน้มได้"}

    total_logs = len(logs)
    medicine_counter = Counter(log.get("medicineName", "ไม่ระบุ") for log in logs)
    student_counter = Counter(log.get("studentId", "ไม่ระบุ") for log in logs)
    top_medicine, top_medicine_count = medicine_counter.most_common(1)[0]
    top_student, top_student_count = student_counter.most_common(1)[0]

    analysis = (
        f"พบประวัติการเบิกยาทั้งหมด {total_logs} รายการ "
        f"โดยยาที่ถูกใช้มากที่สุดคือ {top_medicine} จำนวน {top_medicine_count} ครั้ง "
        f"และนักเรียนที่มีการเบิกยาบ่อยที่สุดคือ {top_student} จำนวน {top_student_count} ครั้ง"
    )
    return {"analysis": analysis}


@router.get("/alerts")
def nurse_alerts(request: Request):
    require_session(request, "NURSE")
    logs = _recent_logs()
    alerts: list[dict] = []

    if not logs:
        return {
            "alerts": [
                {
                    "title": "ยังไม่มีข้อมูล",
                    "message": "เมื่อมีการเบิกยา ข้อมูลและการแจ้งเตือนจะปรากฏในหน้านี้",
                    "type": "info",
                }
            ]
        }

    one_day_ago = now_ms() - (24 * 60 * 60 * 1000)
    recent_logs = [log for log in logs if int(log.get("timestamp", 0)) >= one_day_ago]
    recent_by_student: dict[str, list[dict]] = defaultdict(list)
    for log in recent_logs:
        recent_by_student[log.get("studentId", "ไม่ระบุ")].append(log)

    for student_id, entries in recent_by_student.items():
        if len(entries) >= 3:
            alerts.append(
                {
                    "title": "พบการเบิกยาถี่ใน 24 ชั่วโมง",
                    "message": f"นักเรียนรหัส {student_id} มีการเบิกยา {len(entries)} ครั้งในช่วง 24 ชั่วโมงล่าสุด",
                    "type": "error",
                }
            )

    medicine_counter = Counter(log.get("medicineName", "ไม่ระบุ") for log in recent_logs)
    if medicine_counter:
        medicine_name, count = medicine_counter.most_common(1)[0]
        alerts.append(
            {
                "title": "ยาที่ถูกใช้บ่อยที่สุดวันนี้",
                "message": f"{medicine_name} ถูกเบิกทั้งหมด {count} ครั้งในช่วง 24 ชั่วโมงล่าสุด",
                "type": "info",
            }
        )

    latest = logs[0]
    alerts.append(
        {
            "title": "รายการล่าสุด",
            "message": (
                f"{latest.get('studentId', 'ไม่ระบุ')} เบิก {latest.get('medicineName', 'ไม่ระบุ')} "
                f"เวลา {_format_timestamp(latest.get('timestamp'))}"
            ),
            "type": "info",
        }
    )
    return {"alerts": alerts[:3]}
