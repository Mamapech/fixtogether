import json
from urllib.parse import quote, unquote

from fastapi import Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from ai.labels import damage_label, severity_label
from app.config import ROOT
from app.db import fetch_one
from app.security import current_user
from app.status import CASE_STATUS, WORK_ORDER_STATUS

FLASH_COOKIE = "ft_flash"

templates = Jinja2Templates(directory=str(ROOT / "app" / "templates"))
templates.env.globals.update(
    CASE_STATUS=CASE_STATUS,
    WORK_ORDER_STATUS=WORK_ORDER_STATUS,
    damage_label=damage_label,
    severity_label=severity_label,
)
templates.env.filters["baht"] = lambda v: f"฿{v:,.0f}" if v is not None else "-"
templates.env.filters["pct"] = lambda v: f"{v * 100:.1f}%" if v is not None else "-"
templates.env.filters["dt"] = lambda v: v.strftime("%d/%m/%Y %H:%M") if v else "-"
templates.env.filters["d"] = lambda v: v.strftime("%d/%m/%Y") if v else "-"


def redirect(url, message=None, kind="ok"):
    response = RedirectResponse(url, status_code=303)
    if message:
        response.set_cookie(FLASH_COOKIE, quote(json.dumps({"text": message, "kind": kind})), max_age=30)
    return response


def back(request, message=None, kind="error", fallback="/"):
    return redirect(request.headers.get("referer") or fallback, message, kind)


def render(request: Request, name, **context):
    user = current_user(request)
    flash = None
    raw = request.cookies.get(FLASH_COOKIE)
    if raw:
        try:
            flash = json.loads(unquote(raw))
        except ValueError:
            flash = None
    unread = 0
    if user:
        unread = fetch_one("SELECT count(*) AS n FROM notifications WHERE user_id = %s AND NOT is_read", (user["user_id"],))["n"]
    response = templates.TemplateResponse(request, name, {"user": user, "flash": flash, "unread": unread, **context})
    if raw:
        response.delete_cookie(FLASH_COOKIE)
    return response


def home_for(user):
    if not user:
        return "/login"
    return {"citizen": "/citizen/report", "admin": "/officer", "technician": "/tech"}[user["role"]]
