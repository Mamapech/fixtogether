from fastapi import APIRouter, Depends, File, Form, Request, UploadFile

from app.config import ROOT
from app.services import work_orders
from app.services.storage import UploadError, open_image, save_image, save_upload_image
from app.security import technician_only
from app.status import WORK_ORDER_STATUS
from app.web import redirect, render

router = APIRouter(prefix="/tech")


@router.get("")
def my_orders(request: Request, status: str = "", user=Depends(technician_only)):
    orders = work_orders.orders_for_technician(user["technician_id"])
    counts = {key: sum(1 for o in orders if o["repair_status"] == key) for key in WORK_ORDER_STATUS}
    shown = [o for o in orders if o["repair_status"] == status] if status in WORK_ORDER_STATUS else orders
    return render(request, "technician/orders.html", orders=shown, all_count=len(orders), counts=counts, status=status)


@router.post("/orders/{wo_id}/start")
def start(wo_id: str, user=Depends(technician_only)):
    work_orders.start(wo_id, user)
    return redirect("/tech", f"เริ่มงาน {wo_id} แล้ว")


@router.post("/orders/{wo_id}/submit")
def submit(
    wo_id: str,
    user=Depends(technician_only),
    image: UploadFile | None = File(None),
    use_sample: bool = Form(False),
    remarks: str = Form(""),
):
    _, image_url = save_upload_image(image, "after")
    if not image_url and use_sample:
        image_url = save_image(open_image((ROOT / "app" / "static" / "samples" / "repaired.jpg").read_bytes()), "after")
    if not image_url:
        raise UploadError("กรุณาแนบภาพหลังซ่อม")
    work_orders.submit(wo_id, user, image_url, remarks.strip())
    return redirect("/tech", f"ส่งผลงาน {wo_id} ให้หน่วยงานตรวจรับแล้ว")
