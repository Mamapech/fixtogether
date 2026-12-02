CASE_STATUS = {
    "pending_review": "รอตรวจสอบ",
    "case_created": "เคสถูกสร้าง",
    "assigned": "มอบหมายงานแล้ว",
    "in_progress": "กำลังดำเนินการซ่อม",
    "under_inspection": "รอตรวจรับงาน",
    "revision": "สั่งแก้ไขงาน",
    "closed": "ปิดงานซ่อมบำรุงแล้ว",
    "rejected": "ปฏิเสธเคส",
    "cancelled": "ยกเลิกเคส",
}

CASE_FLOW = {
    "pending_review": {"case_created", "rejected", "cancelled"},
    "case_created": {"assigned", "cancelled"},
    "assigned": {"in_progress"},
    "in_progress": {"under_inspection"},
    "under_inspection": {"closed", "revision"},
    "revision": {"in_progress", "under_inspection"},
    "closed": set(),
    "rejected": set(),
    "cancelled": set(),
}

WORK_ORDER_STATUS = {
    "assigned": "มอบหมายแล้ว",
    "in_progress": "กำลังซ่อม",
    "submitted": "ส่งตรวจรับ",
    "revision": "สั่งแก้ไขงาน",
    "closed": "ปิดงานแล้ว",
}

WORK_ORDER_FLOW = {
    "assigned": {"in_progress"},
    "in_progress": {"submitted"},
    "submitted": {"closed", "revision"},
    "revision": {"in_progress", "submitted"},
    "closed": set(),
}

ACTIVE_REPAIR = ("assigned", "in_progress", "under_inspection", "revision")


class StatusError(Exception):
    pass


def check_case_move(current, target):
    if target not in CASE_FLOW.get(current, set()):
        raise StatusError(f"เปลี่ยนสถานะเคสจาก '{CASE_STATUS.get(current, current)}' เป็น '{CASE_STATUS.get(target, target)}' ไม่ได้")


def check_work_order_move(current, target):
    if target not in WORK_ORDER_FLOW.get(current, set()):
        raise StatusError(f"เปลี่ยนสถานะใบงานจาก '{WORK_ORDER_STATUS.get(current, current)}' เป็น '{WORK_ORDER_STATUS.get(target, target)}' ไม่ได้")
