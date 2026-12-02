from fastapi import APIRouter, Depends, File, Form, Request, UploadFile

from app.config import ROOT
from app.services import cases
from app.services.storage import UploadError, open_image, save_audio, save_image, save_upload_image
from app.security import citizen_only
from app.web import redirect, render

router = APIRouter(prefix="/citizen")

SAMPLES = {
    "pothole": "หลุมบ่อ (Pothole)",
    "crack": "ผิวแตกร้าว (Crack)",
    "depression": "ถนนทรุดตัว (Depression)",
}


@router.get("/report")
def report_page(request: Request, user=Depends(citizen_only)):
    return render(request, "citizen/report.html", samples=SAMPLES)


@router.post("/report")
def submit_report(
    request: Request,
    user=Depends(citizen_only),
    image: UploadFile | None = File(None),
    sample: str = Form(""),
    detail: str = Form(...),
    location_text: str = Form(""),
    latitude: float = Form(...),
    longitude: float = Form(...),
    voice: UploadFile | None = File(None),
):
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise UploadError("พิกัดไม่ถูกต้อง")
    _, image_url = save_upload_image(image, "case")
    if not image_url and sample in SAMPLES:
        sample_path = ROOT / "app" / "static" / "samples" / f"{sample}.jpg"
        image_url = save_image(open_image(sample_path.read_bytes()), "case")
    if not image_url:
        raise UploadError("กรุณาแนบภาพถ่ายความเสียหาย")
    voice_url = save_audio(voice)

    case_id, result = cases.create_report(user, image_url, detail.strip(), location_text.strip(), latitude, longitude, voice_url)
    message = f"ส่งเรื่องแล้ว รหัสเคส {case_id}"
    if result:
        message += f" | AI: {result.damage_label}" + (f" ความรุนแรง{result.severity_label}" if result.is_damaged else "")
    return redirect(f"/cases/{case_id}", message)


@router.get("/cases")
def my_cases(request: Request, user=Depends(citizen_only)):
    return render(request, "citizen/cases.html", cases=cases.list_cases(citizen_id=user["citizen_id"]))


@router.post("/cases/{case_id}/cancel")
def cancel(case_id: str, user=Depends(citizen_only)):
    cases.citizen_cancel(case_id, user)
    return redirect("/citizen/cases", f"ยกเลิกเคส {case_id} แล้ว")


@router.post("/cases/{case_id}/feedback")
def feedback(case_id: str, user=Depends(citizen_only), rating: int = Form(...), comment: str = Form("")):
    cases.give_feedback(case_id, user, rating, comment.strip())
    return redirect(f"/cases/{case_id}", "ขอบคุณสำหรับการประเมินครับ")
