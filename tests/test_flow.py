import re

import pytest
from fastapi.testclient import TestClient

from app.config import ROOT
from app.main import app

SAMPLE = ROOT / "app" / "static" / "samples" / "pothole.jpg"
AFTER = ROOT / "app" / "static" / "samples" / "repaired.jpg"


def login(client, username, tab="citizen", password="demo1234"):
    r = client.post("/login", data={"username": username, "password": password, "tab": tab})
    assert r.status_code == 200
    assert "เข้าสู่ระบบ" not in r.url.path


@pytest.fixture
def clients(seeded_db):
    with TestClient(app) as citizen, TestClient(app) as officer, TestClient(app) as tech:
        login(citizen, "somchai")
        login(officer, "officer01", "staff")
        login(tech, "tech01", "staff")
        yield citizen, officer, tech


def test_wrong_password_is_rejected(seeded_db):
    with TestClient(app) as c:
        r = c.post("/login", data={"username": "somchai", "password": "nope", "tab": "citizen"})
        assert r.url.path == "/login"


def test_register_needs_otp(seeded_db, monkeypatch):
    sent = {}
    monkeypatch.setattr("app.services.otp.send_sms", lambda phone, text: sent.update(text=text))
    with TestClient(app) as c:
        r = c.post("/register", data={
            "citizen_id": "1234",
            "full_name": "x", "username": "bad", "phone": "1", "password": "short",
        })
        assert "เลขบัตรประชาชนไม่ถูกต้อง" in r.text

        r = c.post("/register", data={
            "citizen_id": "3100600123450", "full_name": "นางสาวทดสอบ ระบบ", "username": "tester01",
            "phone": "0899999999", "password": "password123",
        })
        assert r.url.path == "/register/verify"
        code = re.search(r"OTP ของคุณคือ (\d{6})", sent["text"]).group(1)

        r = c.post("/login", data={"username": "tester01", "password": "password123", "tab": "citizen"})
        assert r.url.path == "/register/verify"

        r = c.post("/register/verify", data={"code": "000000" if code != "000000" else "111111"})
        assert "ไม่ถูกต้อง" in r.text
        r = c.post("/register/verify", data={"code": code})
        assert r.url.path == "/citizen/report"


def test_full_case_lifecycle(clients):
    citizen, officer, tech = clients

    with SAMPLE.open("rb") as f:
        r = citizen.post(
            "/citizen/report",
            data={"detail": "หลุมใหญ่", "location_text": "หน้าตลาด", "latitude": "13.17", "longitude": "100.93"},
            files={"image": ("p.jpg", f, "image/jpeg")},
        )
    case_id = r.url.path.rsplit("/", 1)[-1]
    assert case_id.startswith("CASE-")
    assert "รอตรวจสอบ" in r.text

    r = tech.post(f"/officer/cases/{case_id}/approve")
    assert r.status_code == 403

    officer.post(f"/officer/cases/{case_id}/approve")
    page = officer.get(f"/cases/{case_id}").text
    assert "เคสถูกสร้าง" in page
    tech_id = re.search(r'option value="(TECH-\d+)"', page).group(1)

    r = officer.post(f"/officer/cases/{case_id}/assign", data={"technician_id": tech_id, "budget": "12000", "instructions": "ซ่อมกลางคืน"})
    assert "ออกใบงาน" in r.text
    wo_id = re.search(r"(WO-\d+)", r.text).group(1)

    tech.post(f"/tech/orders/{wo_id}/start")
    with AFTER.open("rb") as f:
        tech.post(f"/tech/orders/{wo_id}/submit", data={"remarks": "เสร็จแล้ว"}, files={"image": ("a.jpg", f, "image/jpeg")})

    r = officer.post(f"/officer/work-orders/{wo_id}/inspect", data={"decision": "revise", "note": "บดอัดไม่เรียบ"})
    assert "สั่งแก้ไขงาน" in r.text

    with AFTER.open("rb") as f:
        tech.post(f"/tech/orders/{wo_id}/submit", data={"remarks": "แก้แล้ว"}, files={"image": ("a.jpg", f, "image/jpeg")})
    r = officer.post(f"/officer/work-orders/{wo_id}/inspect", data={"decision": "pass", "note": "ผ่าน"})
    assert "ปิดงานซ่อมบำรุงแล้ว" in r.text

    r = citizen.post(f"/citizen/cases/{case_id}/feedback", data={"rating": "4", "comment": "ดีครับ"})
    assert "ขอบคุณ" in r.text
    r = citizen.post(f"/citizen/cases/{case_id}/feedback", data={"rating": "5"})
    assert "ประเมินไปแล้ว" in r.text


def test_cannot_jump_status(clients):
    citizen, officer, tech = clients
    with SAMPLE.open("rb") as f:
        r = citizen.post(
            "/citizen/report",
            data={"detail": "ทดสอบ", "latitude": "13.12", "longitude": "100.92"},
            files={"image": ("p.jpg", f, "image/jpeg")},
        )
    case_id = r.url.path.rsplit("/", 1)[-1]
    officer.post(f"/officer/cases/{case_id}/reject", data={"reason": "รูปไม่ชัด"})
    r = officer.post(f"/officer/cases/{case_id}/approve")
    assert "ไม่ได้" in r.text


def test_upload_must_be_an_image(clients):
    citizen, _, _ = clients
    r = citizen.post(
        "/citizen/report",
        data={"detail": "x", "latitude": "13.12", "longitude": "100.92"},
        files={"image": ("evil.jpg", b"not an image", "image/jpeg")},
    )
    assert "ไม่ใช่รูปภาพ" in r.text
