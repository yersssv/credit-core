from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from secrets import compare_digest

from scp.config import settings
from fastapi.templating import Jinja2Templates

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))

HOME = {"client": "/client", "analyst": "/analyst"}
DEFAULT_USER = {"client": "client@demo.kz", "analyst": "analyst@demo.kz"}


def render(request, template, role, **context):
    if request.session.get("role") != role:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, template, {"user": request.session.get("user"), "role": role, **context})


@router.get("/")
def index(request: Request):
    role = request.session.get("role")
    if role in HOME:
        return RedirectResponse(HOME[role], status_code=303)
    return templates.TemplateResponse(request, "login.html", {"user": None, "role": None, "demo_mode": settings.demo_mode})


@router.post("/login")
def login(request: Request, role: str = Form(...), name: str = Form(""), password: str = Form("")):
    if role not in HOME:
        return RedirectResponse("/", status_code=303)
    if role == "analyst" and not settings.demo_mode:
        if not settings.analyst_password or not compare_digest(password, settings.analyst_password):
            return templates.TemplateResponse(request, "login.html", {
                "user": None, "role": None, "demo_mode": False,
                "login_error": "Неверный пароль аналитика или не задан SCP_ANALYST_PASSWORD."
            }, status_code=401)
    request.session["user"] = name.strip()[:60] or DEFAULT_USER[role]
    request.session["role"] = role
    return RedirectResponse(HOME[role], status_code=303)


@router.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)


@router.get("/client")
def client_home(request: Request):
    return render(request, "client_home.html", "client")


@router.get("/client/advisor")
def client_advisor(request: Request):
    return render(request, "advisor.html", "client")


@router.get("/client/assistant")
def client_assistant(request: Request):
    return render(request, "assistant.html", "client")


@router.get("/client/applications/{app_id}")
def client_application(request: Request, app_id: str):
    return render(request, "application.html", "client", app_id=app_id)


@router.get("/analyst")
def analyst_home(request: Request):
    return render(request, "analyst_queue.html", "analyst")


@router.get("/analyst/applications/{app_id}")
def analyst_application(request: Request, app_id: str):
    return render(request, "analyst_detail.html", "analyst", app_id=app_id)
