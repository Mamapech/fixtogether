import argparse
import os
from datetime import date, timedelta

from app.config import ROOT
from app.db import close_pool, transaction
from app.security import hash_password, load_user
from app.services import cases, work_orders
from app.services.storage import open_image, save_image

DEMO_PASSWORD = "demo1234"

ORGS = [
    ("officer01", "0381234567", "เทศบาลนครศรีราชา", "ต.ศรีราชา อ.ศรีราชา จ.ชลบุรี", 13.1219, 100.9187, 8),
    ("officer02", "0382345678", "อบต.บางพระ", "ต.บางพระ อ.ศรีราชา จ.ชลบุรี", 13.2186, 100.9667, 6),
]

TECHS = [
    ("tech01", "0812345601", "นายสมพงษ์ ใจดี", "ทีมช่างซ่อมบำรุง 01 (ศรีราชา-สุขุมวิท)", 0),
    ("tech02", "0812345602", "นายประเสริฐ มั่นคง", "ทีมช่างซ่อมบำรุง 02 (เจ้าพระยา-ทุ่งสุขลา)", 0),
    ("tech03", "0812345603", "นายวิชัย ขยันงาน", "ทีมช่างบางพระ", 1),
]

CITIZENS = [
    ("somchai", "0891112222", "1103700012346", "นายสมชาย รักถนน", "ต.ศรีราชา"),
    ("paada", "0893334444", "3200100456785", "นางดารา ขายข้าว", "ต.บางพระ"),
]

REPORTS = [
    (0, "pothole", "หลุมใหญ่หน้าตลาดเช้า รถมอเตอร์ไซค์ตกบ่อย", "หน้าตลาดศรีราชา", 13.1702, 100.9301, "closed"),
    (0, "crack", "ถนนแตกยาวเป็นทาง น้ำซึมเวลาฝนตก", "ซอยสุขุมวิท 12", 13.1665, 100.9284, "under_inspection"),
    (0, "depression", "ผิวถนนยุบเป็นแอ่ง น้ำขังทุกครั้งที่ฝนตก", "ถนนเจิมจอมพล", 13.1745, 100.9315, "in_progress"),
    (1, "pothole", "หลุมหน้าร้านข้าวแกง รถบรรทุกวิ่งทั้งวัน ฝุ่นเยอะมาก", "ถนนบางพระ-หนองค้อ", 13.2203, 100.9701, "assigned"),
    (1, "crack", "รอยแตกตรงทางโค้ง", "ซอยบางพระ 3", 13.2150, 100.9620, "case_created"),
    (0, "pothole", "หลุมหน้าโรงเรียน เด็กเดินผ่านทุกวัน", "หน้าโรงเรียนอัสสัมชัญศรีราชา", 13.1640, 100.9260, "pending_review"),
]


def apply_schema():
    sql = (ROOT / "db" / "schema.sql").read_text(encoding="utf-8")
    with transaction() as conn:
        conn.execute(sql)


def create_accounts():
    admin_password = hash_password(os.getenv("ADMIN_PASSWORD", DEMO_PASSWORD))
    demo_password = hash_password(DEMO_PASSWORD)
    org_ids = []
    with transaction() as conn:
        for username, phone, name, area, lat, lng, radius in ORGS:
            user = conn.execute(
                "INSERT INTO users (username, password, phone_number, role) VALUES (%s, %s, %s, 'admin') RETURNING user_id",
                (username, admin_password, phone),
            ).fetchone()
            org = conn.execute(
                """
                INSERT INTO organizations (user_id, org_name, responsible_area, contact_phone, center_lat, center_lng, radius_km)
                VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING org_id
                """,
                (user["user_id"], name, area, phone, lat, lng, radius),
            ).fetchone()
            org_ids.append(org["org_id"])

        for username, phone, name, team, org_index in TECHS:
            user = conn.execute(
                "INSERT INTO users (username, password, phone_number, role) VALUES (%s, %s, %s, 'technician') RETURNING user_id",
                (username, demo_password, phone),
            ).fetchone()
            conn.execute(
                "INSERT INTO technicians (user_id, full_name, team_name, org_id) VALUES (%s, %s, %s, %s)",
                (user["user_id"], name, team, org_ids[org_index]),
            )

        for username, phone, citizen_id, name, address in CITIZENS:
            user = conn.execute(
                "INSERT INTO users (username, password, phone_number, role) VALUES (%s, %s, %s, 'citizen') RETURNING user_id",
                (username, demo_password, phone),
            ).fetchone()
            conn.execute(
                "INSERT INTO citizens (citizen_id, user_id, full_name, address) VALUES (%s, %s, %s, %s)",
                (citizen_id, user["user_id"], name, address),
            )


def user_by_name(username):
    with transaction() as conn:
        row = conn.execute("SELECT user_id FROM users WHERE username = %s", (username,)).fetchone()
    return load_user(row["user_id"])


def sample_copy(name, prefix):
    data = (ROOT / "app" / "static" / "samples" / f"{name}.jpg").read_bytes()
    return save_image(open_image(data), prefix)


def walk_case(case_id, citizen, target):
    if target == "pending_review":
        return
    case = cases.get_case(case_id)
    admin = user_by_name(next(o[0] for o in ORGS if o[2] == case["org_name"]))
    cases.approve(case_id, admin)
    if target == "case_created":
        return
    tech_name = next(t[0] for t in TECHS if ORGS[t[4]][0] == admin["username"])
    tech = user_by_name(tech_name)
    budget = case["ai"]["estimated_budget"] if case["ai"] else 15000
    wo_id = cases.assign(case_id, admin, tech["technician_id"], budget, "ปิดกรวยกั้นช่องจราจรระหว่างซ่อม", date.today() + timedelta(days=7))
    if target == "assigned":
        return
    work_orders.start(wo_id, tech)
    if target == "in_progress":
        return
    work_orders.submit(wo_id, tech, sample_copy("repaired", "after"), "ตัดขอบหลุม ลงยาง Hot Mix บดอัดเรียบ เปิดการจราจรแล้ว")
    if target == "under_inspection":
        return
    work_orders.inspect(wo_id, admin, True, "งานเรียบร้อย ผิวทางราบเรียบ ผ่านเกณฑ์")
    cases.give_feedback(case_id, citizen, 5, "ซ่อมเร็วมาก ขอบคุณครับ")


def seed_cases():
    citizens = [user_by_name(c[0]) for c in CITIZENS]
    for who, sample, detail, place, lat, lng, target in REPORTS:
        citizen = citizens[who]
        case_id, result = cases.create_report(citizen, sample_copy(sample, "case"), detail, place, lat, lng)
        walk_case(case_id, citizen, target)
        print(f"  {case_id} -> {target}" + ("" if result else " (ยังไม่มีโมเดล AI จึงไม่มีผลประเมิน)"))


def main():
    parser = argparse.ArgumentParser(description="สร้างตารางใหม่และใส่ข้อมูลตัวอย่าง")
    parser.add_argument("--empty", action="store_true", help="สร้างแค่ตารางกับบัญชี ไม่ใส่เคสตัวอย่าง")
    args = parser.parse_args()

    apply_schema()
    print("สร้างตารางแล้ว")
    create_accounts()
    print("สร้างบัญชีตัวอย่างแล้ว")
    if not args.empty:
        seed_cases()

    print("\nบัญชีสำหรับทดลอง (รหัสผ่าน demo1234, ของเจ้าหน้าที่ใช้ ADMIN_PASSWORD ใน .env ถ้าตั้งไว้)")
    print("  ประชาชน    somchai, paada")
    print("  เจ้าหน้าที่  officer01 (เทศบาลนครศรีราชา), officer02 (อบต.บางพระ)")
    print("  ทีมช่าง     tech01, tech02, tech03")
    close_pool()


if __name__ == "__main__":
    main()
