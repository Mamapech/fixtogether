from app.db import fetch_all, transaction
from app.services.activity import citizen_user_of, log_case, notify, org_user_of
from app.status import CASE_STATUS, StatusError, check_case_move, check_work_order_move

ORDER_SQL = """
SELECT w.*, d.damage_image, d.issue_detail, d.location_text, d.latitude, d.longitude, d.case_status,
       a.damage_type, a.severity_level, a.recommendation,
       (SELECT r.inspection_note FROM repair_results r WHERE r.work_order_id = w.work_order_id
        AND r.is_approved = FALSE ORDER BY r.inspected_date DESC LIMIT 1) AS last_rejection
FROM work_orders w
JOIN damage_reports d ON d.case_id = w.case_id
LEFT JOIN LATERAL (
    SELECT * FROM ai_reports x WHERE x.case_id = d.case_id ORDER BY x.evaluated_date DESC LIMIT 1
) a ON TRUE
"""


def orders_for_technician(technician_id):
    return fetch_all(ORDER_SQL + " WHERE w.technician_id = %s ORDER BY w.issued_date DESC", (technician_id,))


def _lock_order(conn, work_order_id):
    order = conn.execute("SELECT * FROM work_orders WHERE work_order_id = %s FOR UPDATE", (work_order_id,)).fetchone()
    if not order:
        raise StatusError("ไม่พบใบงานนี้")
    case = conn.execute("SELECT * FROM damage_reports WHERE case_id = %s FOR UPDATE", (order["case_id"],)).fetchone()
    return order, case


def _move_both(conn, order, case, wo_target, case_target, note, actor_id):
    check_work_order_move(order["repair_status"], wo_target)
    check_case_move(case["case_status"], case_target)
    conn.execute("UPDATE work_orders SET repair_status = %s WHERE work_order_id = %s", (wo_target, order["work_order_id"]))
    conn.execute("UPDATE damage_reports SET case_status = %s, status_note = %s WHERE case_id = %s", (case_target, note, case["case_id"]))
    log_case(conn, case["case_id"], case_target, note, actor_id)
    notify(conn, citizen_user_of(conn, case["case_id"]), f"เคส {case['case_id']} เปลี่ยนสถานะเป็น '{CASE_STATUS[case_target]}'", case["case_id"])


def _own(order, tech):
    if order["technician_id"] != tech["technician_id"]:
        raise StatusError("ใบงานนี้ไม่ได้มอบหมายให้คุณ")


def start(work_order_id, tech):
    with transaction() as conn:
        order, case = _lock_order(conn, work_order_id)
        _own(order, tech)
        _move_both(conn, order, case, "in_progress", "in_progress", "ทีมช่างเริ่มลงพื้นที่ซ่อม", tech["user_id"])
        conn.execute("UPDATE work_orders SET started_date = COALESCE(started_date, now()) WHERE work_order_id = %s", (work_order_id,))


def submit(work_order_id, tech, image_url, remarks):
    with transaction() as conn:
        order, case = _lock_order(conn, work_order_id)
        _own(order, tech)
        conn.execute(
            "INSERT INTO repair_results (work_order_id, repaired_image, remarks) VALUES (%s, %s, %s)",
            (work_order_id, image_url, remarks or None),
        )
        _move_both(conn, order, case, "submitted", "under_inspection", "ทีมช่างส่งผลงานซ่อมเสร็จ รอตรวจรับ", tech["user_id"])
        notify(conn, org_user_of(conn, order["org_id"]), f"ใบงาน {work_order_id} ส่งผลงานแล้ว รอตรวจรับ", case["case_id"])


def inspect(work_order_id, admin, passed, note):
    with transaction() as conn:
        order, case = _lock_order(conn, work_order_id)
        if order["org_id"] != admin["admin_org_id"]:
            raise StatusError("ใบงานนี้ไม่ได้อยู่ในหน่วยงานของคุณ")
        result = conn.execute(
            "SELECT result_id FROM repair_results WHERE work_order_id = %s AND is_approved IS NULL ORDER BY completed_date DESC LIMIT 1",
            (work_order_id,),
        ).fetchone()
        if not result:
            raise StatusError("ยังไม่มีผลงานที่รอตรวจรับ")
        conn.execute(
            "UPDATE repair_results SET is_approved = %s, inspection_note = %s, inspected_date = now() WHERE result_id = %s",
            (passed, note or None, result["result_id"]),
        )
        tech = conn.execute("SELECT * FROM technicians WHERE technician_id = %s", (order["technician_id"],)).fetchone()
        if passed:
            _move_both(conn, order, case, "closed", "closed", note or "ตรวจรับผ่าน ปิดงานซ่อมบำรุงแล้ว", admin["user_id"])
            still_busy = conn.execute(
                "SELECT 1 FROM work_orders WHERE technician_id = %s AND repair_status <> 'closed' LIMIT 1",
                (order["technician_id"],),
            ).fetchone()
            if not still_busy:
                conn.execute("UPDATE technicians SET work_status = 'available' WHERE technician_id = %s", (order["technician_id"],))
            notify(conn, tech["user_id"], f"ใบงาน {work_order_id} ตรวจรับผ่านแล้ว", case["case_id"])
        else:
            if not note:
                raise StatusError("กรุณาระบุสิ่งที่ต้องแก้ไข")
            _move_both(conn, order, case, "revision", "revision", note, admin["user_id"])
            conn.execute("UPDATE work_orders SET revision_note = %s WHERE work_order_id = %s", (note, work_order_id))
            notify(conn, tech["user_id"], f"ใบงาน {work_order_id} ถูกสั่งแก้ไข: {note}", case["case_id"])
