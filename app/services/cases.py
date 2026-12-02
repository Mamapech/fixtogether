from app.db import fetch_all, fetch_one, transaction
from app.services import ai_service
from app.services.activity import citizen_user_of, log_case, notify, org_user_of
from app.services.zones import match_org
from app.status import CASE_STATUS, StatusError, check_case_move

CASE_LIST_SQL = """
SELECT d.case_id, d.citizen_id, d.org_id, d.damage_image, d.issue_detail, d.location_text, d.latitude, d.longitude,
       d.report_date, d.case_status, d.status_note,
       a.is_damaged, a.damage_type, a.severity_level, a.estimated_budget, a.confidence_score, a.needs_review,
       w.work_order_id, w.approved_budget, w.repair_status, t.full_name AS technician_name, t.team_name,
       f.rating_score
FROM damage_reports d
LEFT JOIN LATERAL (
    SELECT * FROM ai_reports x WHERE x.case_id = d.case_id ORDER BY x.evaluated_date DESC LIMIT 1
) a ON TRUE
LEFT JOIN LATERAL (
    SELECT * FROM work_orders y WHERE y.case_id = d.case_id ORDER BY y.issued_date DESC LIMIT 1
) w ON TRUE
LEFT JOIN technicians t ON t.technician_id = w.technician_id
LEFT JOIN feedbacks f ON f.case_id = d.case_id
"""


def list_cases(citizen_id=None, org_id=None, status=None):
    where, params = [], []
    if citizen_id:
        where.append("d.citizen_id = %s")
        params.append(citizen_id)
    if org_id:
        where.append("d.org_id = %s")
        params.append(org_id)
    if status:
        where.append("d.case_status = %s")
        params.append(status)
    sql = CASE_LIST_SQL + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY d.report_date DESC"
    return fetch_all(sql, params)


def get_case(case_id):
    case = fetch_one(
        """
        SELECT d.*, c.full_name AS citizen_name, u.phone_number AS citizen_phone, o.org_name
        FROM damage_reports d
        JOIN citizens c ON c.citizen_id = d.citizen_id
        JOIN users u ON u.user_id = c.user_id
        LEFT JOIN organizations o ON o.org_id = d.org_id
        WHERE d.case_id = %s
        """,
        (case_id,),
    )
    if not case:
        return None
    case["ai_reports"] = fetch_all("SELECT * FROM ai_reports WHERE case_id = %s ORDER BY evaluated_date DESC", (case_id,))
    case["ai"] = case["ai_reports"][0] if case["ai_reports"] else None
    case["work_order"] = fetch_one(
        """
        SELECT w.*, t.full_name AS technician_name, t.team_name
        FROM work_orders w JOIN technicians t ON t.technician_id = w.technician_id
        WHERE w.case_id = %s ORDER BY w.issued_date DESC LIMIT 1
        """,
        (case_id,),
    )
    case["results"] = []
    if case["work_order"]:
        case["results"] = fetch_all(
            "SELECT * FROM repair_results WHERE work_order_id = %s ORDER BY completed_date DESC",
            (case["work_order"]["work_order_id"],),
        )
    case["feedback"] = fetch_one("SELECT * FROM feedbacks WHERE case_id = %s", (case_id,))
    case["logs"] = fetch_all(
        """
        SELECT l.*, u.username FROM case_logs l LEFT JOIN users u ON u.user_id = l.actor_id
        WHERE l.case_id = %s ORDER BY l.created_at, l.log_id
        """,
        (case_id,),
    )
    return case


def create_report(citizen, image_url, detail, location_text, lat, lng, voice_url=None):
    with transaction() as conn:
        org_id = match_org(conn, lat, lng)
        row = conn.execute(
            """
            INSERT INTO damage_reports (citizen_id, org_id, damage_image, issue_detail, voice_url, location_text, latitude, longitude)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING case_id
            """,
            (citizen["citizen_id"], org_id, image_url, detail, voice_url, location_text, lat, lng),
        ).fetchone()
        case_id = row["case_id"]
        log_case(conn, case_id, "pending_review", "ประชาชนแจ้งเหตุเข้าระบบ", citizen["user_id"])

        result = ai_service.analyze_case(conn, case_id, image_url)
        if result:
            note = f"AI: {result.damage_label} / {result.severity_label} ({result.confidence:.0%})"
            log_case(conn, case_id, "pending_review", note)
        notify(conn, org_user_of(conn, org_id), f"มีเคสใหม่ {case_id} รอตรวจสอบ", case_id)
    return case_id, result


def _lock_case(conn, case_id):
    case = conn.execute("SELECT * FROM damage_reports WHERE case_id = %s FOR UPDATE", (case_id,)).fetchone()
    if not case:
        raise StatusError("ไม่พบเคสนี้")
    return case


def _ensure_owner(case, admin):
    if case["org_id"] != admin["admin_org_id"]:
        raise StatusError("เคสนี้ไม่ได้อยู่ในพื้นที่รับผิดชอบของหน่วยงานคุณ")


def _move(conn, case, target, note, actor_id, tell_citizen=True):
    check_case_move(case["case_status"], target)
    conn.execute(
        "UPDATE damage_reports SET case_status = %s, status_note = %s WHERE case_id = %s",
        (target, note, case["case_id"]),
    )
    log_case(conn, case["case_id"], target, note, actor_id)
    if tell_citizen:
        text = f"เคส {case['case_id']} เปลี่ยนสถานะเป็น '{CASE_STATUS[target]}'"
        if note:
            text += f" : {note}"
        notify(conn, citizen_user_of(conn, case["case_id"]), text, case["case_id"])


def citizen_cancel(case_id, citizen):
    with transaction() as conn:
        case = _lock_case(conn, case_id)
        if case["citizen_id"] != citizen["citizen_id"]:
            raise StatusError("ยกเลิกได้เฉพาะเคสของตัวเอง")
        if case["case_status"] != "pending_review":
            raise StatusError("ยกเลิกได้เฉพาะเคสที่ยังรอตรวจสอบ")
        _move(conn, case, "cancelled", "ผู้แจ้งยกเลิกเคสเอง", citizen["user_id"], tell_citizen=False)


def approve(case_id, admin):
    with transaction() as conn:
        case = _lock_case(conn, case_id)
        _ensure_owner(case, admin)
        _move(conn, case, "case_created", "หน่วยงานอนุมัติเคสแล้ว รอออกใบงาน", admin["user_id"])


def reject(case_id, admin, reason):
    with transaction() as conn:
        case = _lock_case(conn, case_id)
        _ensure_owner(case, admin)
        _move(conn, case, "rejected", reason, admin["user_id"])


def authority_cancel(case_id, admin, reason):
    with transaction() as conn:
        case = _lock_case(conn, case_id)
        _ensure_owner(case, admin)
        _move(conn, case, "cancelled", reason or "หน่วยงานยกเลิกเคส", admin["user_id"])


def reanalyze(case_id, admin):
    with transaction() as conn:
        case = _lock_case(conn, case_id)
        _ensure_owner(case, admin)
        if case["case_status"] != "pending_review":
            raise StatusError("สั่งให้ AI ประเมินใหม่ได้เฉพาะเคสที่รอตรวจสอบ")
        result = ai_service.analyze_case(conn, case_id, case["damage_image"])
        if result is None:
            raise StatusError("ยังไม่มีโมเดล AI ให้ใช้งาน")
        log_case(conn, case_id, "pending_review", f"สั่งให้ AI ประเมินใหม่: {result.damage_label} / {result.severity_label}", admin["user_id"])
        return result


def assign(case_id, admin, technician_id, budget, instructions, target_date):
    with transaction() as conn:
        case = _lock_case(conn, case_id)
        _ensure_owner(case, admin)
        if case["case_status"] == "pending_review":
            _move(conn, case, "case_created", "หน่วยงานอนุมัติเคสแล้ว", admin["user_id"], tell_citizen=False)
            case["case_status"] = "case_created"
        tech = conn.execute(
            "SELECT * FROM technicians WHERE technician_id = %s AND org_id = %s",
            (technician_id, admin["admin_org_id"]),
        ).fetchone()
        if not tech:
            raise StatusError("ไม่พบทีมช่างนี้ในหน่วยงานของคุณ")
        if budget < 0:
            raise StatusError("งบประมาณต้องไม่ติดลบ")

        wo = conn.execute(
            """
            INSERT INTO work_orders (case_id, technician_id, org_id, approved_budget, instructions, target_date)
            VALUES (%s, %s, %s, %s, %s, %s) RETURNING work_order_id
            """,
            (case_id, technician_id, admin["admin_org_id"], budget, instructions, target_date),
        ).fetchone()
        conn.execute("UPDATE technicians SET work_status = 'busy' WHERE technician_id = %s", (technician_id,))
        _move(conn, case, "assigned", f"ออกใบงาน {wo['work_order_id']} ให้ {tech['team_name']}", admin["user_id"])
        notify(conn, tech["user_id"], f"ได้รับใบงานใหม่ {wo['work_order_id']} (เคส {case_id})", case_id)
        return wo["work_order_id"]


def give_feedback(case_id, citizen, rating, comment):
    if not 1 <= rating <= 5:
        raise StatusError("คะแนนต้องอยู่ระหว่าง 1 ถึง 5")
    with transaction() as conn:
        case = _lock_case(conn, case_id)
        if case["citizen_id"] != citizen["citizen_id"]:
            raise StatusError("ประเมินได้เฉพาะเคสของตัวเอง")
        if case["case_status"] != "closed":
            raise StatusError("ประเมินได้หลังปิดงานแล้วเท่านั้น")
        done = conn.execute("SELECT 1 FROM feedbacks WHERE case_id = %s", (case_id,)).fetchone()
        if done:
            raise StatusError("เคสนี้ประเมินไปแล้ว")
        conn.execute(
            "INSERT INTO feedbacks (case_id, citizen_id, rating_score, feedback_comment) VALUES (%s, %s, %s, %s)",
            (case_id, citizen["citizen_id"], rating, comment or None),
        )
        log_case(conn, case_id, "closed", f"ประชาชนให้คะแนน {rating}/5", citizen["user_id"])
        notify(conn, org_user_of(conn, case["org_id"]), f"เคส {case_id} ได้รับคะแนน {rating}/5", case_id)
