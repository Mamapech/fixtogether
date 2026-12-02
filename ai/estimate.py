PHOTO_AREA_SQM = 9.0
BASE_COST = 5000
MIN_REPAIR_SQM = 0.5

COST_PER_SQM = {
    "pothole": 1800,
    "crack": 450,
    "depression": 2400,
}
DEFAULT_COST_PER_SQM = 1500

SEVERITY_STEPS = {
    "pothole": (0.08, 0.20, 0.35),
    "crack": (0.10, 0.25, 0.45),
    "depression": (0.12, 0.30, 0.50),
}
DEFAULT_STEPS = (0.10, 0.25, 0.45)

SEVERITY_FACTOR = {"low": 1.0, "medium": 1.3, "high": 1.7, "critical": 2.2}
REPAIR_DAYS = {"low": 1, "medium": 2, "high": 3, "critical": 5}

RECOMMENDATIONS = {
    "pothole": {
        "low": "ปะซ่อมหลุมด้วยยางมะตอยผสมเย็น (Cold Mix) แล้วบดอัดให้เรียบ",
        "medium": "ตัดขอบหลุมให้เป็นสี่เหลี่ยม ทาแอสฟัลต์ยึดเกาะ แล้วปะด้วย Hot Mix และบดอัด",
        "high": "ขุดรื้อผิวทางรอบหลุม ตรวจชั้นพื้นทาง เสริมหินคลุก แล้วปูผิว Hot Mix ใหม่",
        "critical": "ปิดช่องจราจรชั่วคราว ติดป้ายเตือน แล้วซ่อมแบบรื้อพื้นทางและปูผิวใหม่ทั้งช่วง",
    },
    "crack": {
        "low": "อุดรอยแตกด้วยวัสดุยาง (Crack Sealing) กันน้ำซึมลงพื้นทาง",
        "medium": "ทำความสะอาดรอยแตก อุดด้วยแอสฟัลต์อีมัลชัน แล้วเคลือบผิว (Slurry Seal)",
        "high": "รอยแตกเป็นร่างแห ควรกัดผิวทางเดิมออกแล้วปูผิวทับใหม่ (Mill and Overlay)",
        "critical": "รอยแตกลึกถึงพื้นทาง ต้องรื้อและก่อสร้างชั้นทางใหม่ในช่วงที่เสียหาย",
    },
    "depression": {
        "low": "ปรับระดับผิวด้วยการปูทับบาง ๆ (Leveling Course)",
        "medium": "ตรวจการระบายน้ำใต้ผิวทาง แล้วปรับระดับและปูผิวทับใหม่",
        "high": "รื้อผิวทาง บดอัดชั้นดินและพื้นทางใหม่ แก้ปัญหาน้ำใต้ดินก่อนปูผิว",
        "critical": "ทรุดตัวมาก เสี่ยงอุบัติเหตุ ต้องปิดถนน ตรวจโครงสร้างใต้ดินและท่อระบายน้ำก่อนซ่อม",
    },
}
DEFAULT_RECOMMENDATION = "ส่งเจ้าหน้าที่ลงตรวจสภาพจริงก่อนกำหนดวิธีซ่อม"


def severity_from_area(damage_type, area_ratio):
    low, medium, high = SEVERITY_STEPS.get(damage_type, DEFAULT_STEPS)
    if area_ratio >= high:
        return "critical"
    if area_ratio >= medium:
        return "high"
    if area_ratio >= low:
        return "medium"
    return "low"


def estimate_repair(damage_type, severity, area_ratio):
    repair_sqm = max(area_ratio * PHOTO_AREA_SQM, MIN_REPAIR_SQM)
    cost = BASE_COST + repair_sqm * COST_PER_SQM.get(damage_type, DEFAULT_COST_PER_SQM) * SEVERITY_FACTOR[severity]
    budget = round(cost / 500) * 500
    return float(budget), REPAIR_DAYS[severity]


def recommendation_for(damage_type, severity):
    return RECOMMENDATIONS.get(damage_type, {}).get(severity, DEFAULT_RECOMMENDATION)
