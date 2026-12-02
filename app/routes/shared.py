from fastapi import APIRouter, Depends, Request

from app.security import Forbidden, any_user
from app.services import cases, stats
from app.web import render

router = APIRouter()


def can_see(user, case):
    if user["role"] == "citizen":
        return case["citizen_id"] == user["citizen_id"]
    if user["role"] == "admin":
        return case["org_id"] == user["admin_org_id"]
    wo = case["work_order"]
    return bool(wo) and wo["technician_id"] == user["technician_id"]


@router.get("/cases/{case_id}")
def case_detail(request: Request, case_id: str, user=Depends(any_user)):
    case = cases.get_case(case_id)
    if not case:
        return render(request, "error.html", title="ไม่พบเคส", message=f"ไม่มีเคส {case_id} ในระบบ")
    if not can_see(user, case):
        raise Forbidden()
    technicians = stats.technicians_of(user["admin_org_id"]) if user["role"] == "admin" else []
    return render(request, "case_detail.html", case=case, technicians=technicians)
