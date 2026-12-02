import bcrypt
from fastapi import Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.config import SECRET_KEY
from app.db import fetch_one

COOKIE_NAME = "ft_session"
REMEMBER_SECONDS = 60 * 60 * 24 * 30

signer = URLSafeTimedSerializer(SECRET_KEY, salt="fixtogether-login")


class LoginRequired(Exception):
    pass


class Forbidden(Exception):
    pass


def hash_password(raw):
    return bcrypt.hashpw(raw.encode(), bcrypt.gensalt()).decode()


def check_password(raw, hashed):
    try:
        return bcrypt.checkpw(raw.encode(), hashed.encode())
    except ValueError:
        return False


def make_session(user_id, remember):
    token = signer.dumps({"uid": user_id})
    return token, (REMEMBER_SECONDS if remember else None)


def set_login_cookie(response, user_id, remember=False):
    token, max_age = make_session(user_id, remember)
    response.set_cookie(COOKIE_NAME, token, max_age=max_age, httponly=True, samesite="lax")


def load_user(user_id):
    return fetch_one(
        """
        SELECT u.user_id, u.username, u.role, u.phone_number, u.is_active,
               c.citizen_id, t.technician_id, t.org_id AS tech_org_id, o.org_id AS admin_org_id,
               COALESCE(c.full_name, t.full_name, o.org_name, u.username) AS display_name
        FROM users u
        LEFT JOIN citizens c ON c.user_id = u.user_id
        LEFT JOIN technicians t ON t.user_id = u.user_id
        LEFT JOIN organizations o ON o.user_id = u.user_id
        WHERE u.user_id = %s
        """,
        (user_id,),
    )


def current_user(request: Request):
    if hasattr(request.state, "user"):
        return request.state.user
    user = None
    token = request.cookies.get(COOKIE_NAME)
    if token:
        try:
            data = signer.loads(token, max_age=REMEMBER_SECONDS)
            found = load_user(data["uid"])
            if found and found["is_active"]:
                user = found
        except (BadSignature, SignatureExpired, KeyError):
            user = None
    request.state.user = user
    return user


def require_role(*roles):
    def dependency(request: Request):
        user = current_user(request)
        if not user:
            raise LoginRequired()
        if roles and user["role"] not in roles:
            raise Forbidden()
        return user

    return dependency


citizen_only = require_role("citizen")
admin_only = require_role("admin")
technician_only = require_role("technician")
any_user = require_role()
