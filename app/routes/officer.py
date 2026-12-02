import json
from datetime import date

from fastapi import APIRouter, Depends, Form, Request

from app.db import fetch_one
from app.services import cases, stats, work_orders
from app.security import admin_only
from app.status import CASE_STATUS, StatusError
from app.web import back, redirect, render

router = APIRouter(prefix="/officer")


@router.get("")
def dashboard(request: Request, status: str = "", user=Depends(admin_only)):
    org_id = user["admin_org_id"]
    all_cases = cases.list_cases(org_id=org_id)
    shown = [c for c in all_cases if c["case_status"] == status] if status in CASE_STATUS else all_cases
    pins = [
        {
            "id": c["case_id"],
            "lat": c["latitude"],
            "lng": c["longitude"],
            "status": c["case_status"],
            "label": CASE_STATUS[c["case_status"]],
            "place": c["location_text"] or "",
        }
        for c in all_cases
    ]
    return render(
        request,
        "officer/dashboard.html",
        stats=stats.dashboard(org_id),
        cases=shown,
        status=status,
        pins=json.dumps(pins, ensure_ascii=False),
        technicians=stats.technicians_of(org_id),
    )


@router.post("/cases/{case_id}/approve")
def approve(request: Request, case_id: str, user=Depends(admin_only)):
    cases.approve(case_id, user)
    return back(request, f"อนุมัติเคส {case_id} แล้ว สถานะเป็น 'เคสถูกสร้าง'", "ok")


@router.post("/cases/{case_id}/reject")
def reject(request: Request, case_id: str, reason: str = Form(...), user=Depends(admin_only)):
    if not reason.strip():
        raise StatusError("กรุณาระบุเหตุผล")
    cases.reject(case_id, user, reason.strip())
    return back(request, f"ปฏิเสธเคส {case_id} แล้ว", "ok")


@router.post("/cases/{case_id}/cancel")
def cancel(request: Request, case_id: str, reason: str = Form(""), user=Depends(admin_only)):
    cases.authority_cancel(case_id, user, reason.strip())
    return back(request, f"ยกเลิกเคส {case_id} แล้ว", "ok")


@router.post("/cases/{case_id}/reanalyze")
def reanalyze(request: Request, case_id: str, user=Depends(admin_only)):
    result = cases.reanalyze(case_id, user)
    return back(request, f"AI ประเมินใหม่แล้ว: {result.damage_label} ({result.confidence:.0%})", "ok")


@router.post("/cases/{case_id}/assign")
def assign(
    case_id: str,
    technician_id: str = Form(...),
    budget: float = Form(...),
    instructions: str = Form(""),
    target_date: date | None = Form(None),
    user=Depends(admin_only),
):
    wo_id = cases.assign(case_id, user, technician_id, budget, instructions.strip() or None, target_date)
    return redirect(f"/cases/{case_id}", f"ออกใบงาน {wo_id} เรียบร้อย")


@router.post("/work-orders/{wo_id}/inspect")
def inspect(wo_id: str, decision: str = Form(...), note: str = Form(""), user=Depends(admin_only)):
    passed = decision == "pass"
    work_orders.inspect(wo_id, user, passed, note.strip())
    message = "ตรวจรับผ่าน ปิดงานเรียบร้อย" if passed else "ส่งกลับให้ทีมช่างแก้ไขแล้ว"
    order = fetch_one("SELECT case_id FROM work_orders WHERE work_order_id = %s", (wo_id,))
    return redirect(f"/cases/{order['case_id']}", message)
