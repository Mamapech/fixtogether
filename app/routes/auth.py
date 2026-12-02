import re

from fastapi import APIRouter, Depends, Form, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from psycopg.errors import UniqueViolation

from app.config import SECRET_KEY, SMS_MODE
from app.db import fetch_all, fetch_one, transaction
from app.security import COOKIE_NAME, any_user, check_password, current_user, hash_password, set_login_cookie
from app.services.otp import check_otp, issue_otp
from app.web import home_for, redirect, render

router = APIRouter()
pending = URLSafeTimedSerializer(SECRET_KEY, salt="fixtogether-register")
PENDING_COOKIE = "ft_pending"


@router.get("/")
def index(request: Request):
    return redirect(home_for(current_user(request)))


@router.get("/login")
def login_page(request: Request, tab: str = "citizen"):
    user = current_user(request)
    if user:
        return redirect(home_for(user))
    return render(request, "auth/login.html", tab=tab)


@router.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    tab: str = Form("citizen"),
    remember: bool = Form(False),
):
    username = username.strip()
    user = fetch_one(
        """
        SELECT u.* FROM users u LEFT JOIN citizens c ON c.user_id = u.user_id
        WHERE lower(u.username) = lower(%s) OR c.citizen_id = %s
        """,
        (username, username),
    )
    if not user or not check_password(password, user["password"]):
        return redirect(f"/login?tab={tab}", "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง", "error")
    if tab == "citizen" and user["role"] != "citizen":
        return redirect("/login?tab=staff", "บัญชีนี้เป็นของเจ้าหน้าที่ ให้เข้าทางแท็บเจ้าหน้าที่", "error")
    if tab == "staff" and user["role"] == "citizen":
        return redirect("/login", "บัญชีประชาชนให้เข้าทางแท็บประชาชนทั่วไป", "error")
    if not user["is_active"]:
        response = redirect("/register/verify", "บัญชียังไม่ได้ยืนยัน OTP", "error")
        response.set_cookie(PENDING_COOKIE, pending.dumps(user["user_id"]), max_age=1800, httponly=True, samesite="lax")
        return response

    response = redirect(home_for({"role": user["role"]}))
    set_login_cookie(response, user["user_id"], remember)
    return response


@router.post("/logout")
def logout():
    response = redirect("/login", "ออกจากระบบแล้ว")
    response.delete_cookie(COOKIE_NAME)
    return response


@router.get("/register")
def register_page(request: Request):
    return render(request, "auth/register.html", form={})


@router.post("/register")
def register(
    request: Request,
    citizen_id: str = Form(...),
    full_name: str = Form(...),
    username: str = Form(...),
    phone: str = Form(...),
    password: str = Form(...),
    address: str = Form(""),
):
    form = {"citizen_id": citizen_id, "full_name": full_name, "username": username, "phone": phone, "address": address}
    citizen_id = re.sub(r"\D", "", citizen_id)
    phone = re.sub(r"\D", "", phone)
    problems = []
    if not valid_thai_id(citizen_id):
        problems.append("เลขบัตรประชาชนไม่ถูกต้อง (ต้องมี 13 หลักและเลขตรวจสอบถูกต้อง)")
    if not re.fullmatch(r"0\d{8,9}", phone):
        problems.append("เบอร์โทรศัพท์ไม่ถูกต้อง")
    if not re.fullmatch(r"[A-Za-z0-9_.]{4,30}", username):
        problems.append("ชื่อผู้ใช้ต้องเป็นภาษาอังกฤษหรือตัวเลข 4-30 ตัว")
    if len(password) < 8:
        problems.append("รหัสผ่านต้องยาวอย่างน้อย 8 ตัวอักษร")
    if not full_name.strip():
        problems.append("กรุณากรอกชื่อ-นามสกุล")
    if problems:
        return render(request, "auth/register.html", form=form, errors=problems)

    try:
        with transaction() as conn:
            user = conn.execute(
                "INSERT INTO users (username, password, phone_number, role, is_active) VALUES (%s, %s, %s, 'citizen', FALSE) RETURNING user_id",
                (username, hash_password(password), phone),
            ).fetchone()
            conn.execute(
                "INSERT INTO citizens (citizen_id, user_id, full_name, address) VALUES (%s, %s, %s, %s)",
                (citizen_id, user["user_id"], full_name.strip(), address.strip() or None),
            )
            ref, code = issue_otp(conn, user["user_id"], phone)
    except UniqueViolation:
        return render(request, "auth/register.html", form=form, errors=["เลขบัตรประชาชนหรือชื่อผู้ใช้นี้ถูกใช้ไปแล้ว"])

    response = redirect("/register/verify", otp_message(phone, ref, code))
    response.set_cookie(PENDING_COOKIE, pending.dumps(user["user_id"]), max_age=1800, httponly=True, samesite="lax")
    return response


def pending_user(request):
    token = request.cookies.get(PENDING_COOKIE)
    if not token:
        return None
    try:
        user_id = pending.loads(token, max_age=1800)
    except BadSignature:
        return None
    return fetch_one(
        "SELECT u.user_id, u.phone_number, o.ref_code FROM users u LEFT JOIN otp_codes o ON o.user_id = u.user_id WHERE u.user_id = %s AND NOT u.is_active",
        (user_id,),
    )


@router.get("/register/verify")
def verify_page(request: Request):
    user = pending_user(request)
    if not user:
        return redirect("/register", "ไม่พบการสมัครที่รอยืนยัน", "error")
    return render(request, "auth/verify.html", pending=user)


@router.post("/register/verify")
def verify(request: Request, code: str = Form(...)):
    user = pending_user(request)
    if not user:
        return redirect("/register", "ไม่พบการสมัครที่รอยืนยัน", "error")
    with transaction() as conn:
        ok, message = check_otp(conn, user["user_id"], code)
        if ok:
            conn.execute("UPDATE users SET is_active = TRUE, updated_at = now() WHERE user_id = %s", (user["user_id"],))
    if not ok:
        return redirect("/register/verify", message, "error")
    response = redirect("/citizen/report", "ยืนยันตัวตนสำเร็จ ยินดีต้อนรับสู่ FixTogether")
    response.delete_cookie(PENDING_COOKIE)
    set_login_cookie(response, user["user_id"], remember=True)
    return response


@router.post("/register/resend")
def resend(request: Request):
    user = pending_user(request)
    if not user:
        return redirect("/register", "ไม่พบการสมัครที่รอยืนยัน", "error")
    with transaction() as conn:
        ref, code = issue_otp(conn, user["user_id"], user["phone_number"])
    return redirect("/register/verify", otp_message(user["phone_number"], ref, code))


@router.get("/notifications")
def notifications(request: Request, user=Depends(any_user)):
    rows = fetch_all("SELECT * FROM notifications WHERE user_id = %s ORDER BY created_at DESC LIMIT 50", (user["user_id"],))
    response = render(request, "notifications.html", items=rows)
    with transaction() as conn:
        conn.execute("UPDATE notifications SET is_read = TRUE WHERE user_id = %s AND NOT is_read", (user["user_id"],))
    return response


def valid_thai_id(number):
    if not re.fullmatch(r"\d{13}", number):
        return False
    total = sum(int(number[i]) * (13 - i) for i in range(12))
    return (11 - total % 11) % 10 == int(number[12])


def otp_message(phone, ref, code):
    text = f"ส่งรหัส OTP (Ref: {ref}) ไปที่ {phone[:3]}-xxx-{phone[-4:]} แล้ว"
    if SMS_MODE == "console":
        text += f" | โหมดทดสอบยังไม่ได้ต่อ SMS จริง รหัสคือ {code}"
    return text
