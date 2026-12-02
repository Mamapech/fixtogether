import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.config import ROOT, UPLOAD_DIR
from app.db import close_pool, open_pool
from app.routes import api, auth, citizen, officer, shared, technician
from app.security import Forbidden, LoginRequired
from app.services.storage import UploadError
from app.status import StatusError
from app.web import back, redirect, render

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")



@asynccontextmanager
async def lifespan(app):
    open_pool()
    yield
    close_pool()


app = FastAPI(title="FixTogether", docs_url="/api/docs", redoc_url=None, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "app" / "static"), name="static")
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

for module in (auth, citizen, officer, technician, shared, api):
    app.include_router(module.router)


@app.exception_handler(LoginRequired)
def need_login(request: Request, exc):
    if request.url.path.startswith("/api/"):
        return HTMLResponse("login required", status_code=401)
    return redirect("/login", "กรุณาเข้าสู่ระบบก่อน", "error")


@app.exception_handler(Forbidden)
def forbidden(request: Request, exc):
    response = render(request, "error.html", title="ไม่มีสิทธิ์เข้าถึง", message="หน้านี้ใช้ได้เฉพาะผู้ใช้บางบทบาท")
    response.status_code = 403
    return response


@app.exception_handler(StatusError)
@app.exception_handler(UploadError)
def business_error(request: Request, exc):
    return back(request, str(exc))
