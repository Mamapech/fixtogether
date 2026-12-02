import hashlib
import hmac
import logging
import secrets
import string
from datetime import datetime, timedelta

from app.config import SECRET_KEY, SMS_MODE

log = logging.getLogger("fixtogether.otp")

OTP_MINUTES = 5
MAX_ATTEMPTS = 5


def _digest(code):
    return hmac.new(SECRET_KEY.encode(), code.encode(), hashlib.sha256).hexdigest()


def send_sms(phone, text):
    if SMS_MODE == "console":
        log.warning("SMS to %s: %s", phone, text)
        print(f"[SMS -> {phone}] {text}", flush=True)


def issue_otp(conn, user_id, phone):
    code = f"{secrets.randbelow(10**6):06d}"
    ref = "".join(secrets.choice(string.ascii_uppercase) for _ in range(4))
    conn.execute(
        """
        INSERT INTO otp_codes (user_id, ref_code, code_hash, attempts, expires_at)
        VALUES (%s, %s, %s, 0, %s)
        ON CONFLICT (user_id) DO UPDATE
        SET ref_code = EXCLUDED.ref_code, code_hash = EXCLUDED.code_hash, attempts = 0, expires_at = EXCLUDED.expires_at
        """,
        (user_id, ref, _digest(code), datetime.now() + timedelta(minutes=OTP_MINUTES)),
    )
    send_sms(phone, f"FixTogether รหัส OTP ของคุณคือ {code} (Ref: {ref}) ใช้ได้ {OTP_MINUTES} นาที")
    return ref, code


def check_otp(conn, user_id, code):
    row = conn.execute("SELECT * FROM otp_codes WHERE user_id = %s FOR UPDATE", (user_id,)).fetchone()
    if not row:
        return False, "ไม่พบคำขอ OTP กรุณาขอรหัสใหม่"
    if row["expires_at"] < datetime.now():
        return False, "รหัส OTP หมดอายุแล้ว กรุณาขอรหัสใหม่"
    if row["attempts"] >= MAX_ATTEMPTS:
        return False, "กรอกผิดเกินจำนวนครั้งที่กำหนด กรุณาขอรหัสใหม่"
    if not hmac.compare_digest(row["code_hash"], _digest(code.strip())):
        conn.execute("UPDATE otp_codes SET attempts = attempts + 1 WHERE user_id = %s", (user_id,))
        return False, "รหัส OTP ไม่ถูกต้อง"
    conn.execute("DELETE FROM otp_codes WHERE user_id = %s", (user_id,))
    return True, None
