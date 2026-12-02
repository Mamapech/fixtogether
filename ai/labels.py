NORMAL = "normal"

DAMAGE_LABELS = {
    "normal": "ไม่พบความเสียหาย",
    "pothole": "หลุมบ่อ",
    "crack": "ผิวแตกร้าว",
    "depression": "ผิวทางทรุดตัว",
}

SEVERITY_LABELS = {
    "none": "ไม่มี",
    "low": "ต่ำ",
    "medium": "ปานกลาง",
    "high": "สูง",
    "critical": "วิกฤต",
}


def damage_label(name):
    return DAMAGE_LABELS.get(name, name)


def severity_label(name):
    return SEVERITY_LABELS.get(name, name)
