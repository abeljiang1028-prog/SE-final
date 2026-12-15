import base64
import hashlib
import json
import os
import secrets
import time
from datetime import timedelta, timezone
from typing import Literal
from urllib.error import URLError
from urllib.parse import unquote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request as URLRequest, build_opener

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from psycopg.errors import UniqueViolation

from db import get_db
from routes.admin import pending_users, require_admin, review_pending_user
from routes.auth import authenticate, create_pending_account, password_hash, require_approved_user, start_session
from ui import templates

router = APIRouter(include_in_schema=False)
DEFAULT_NEXT = "/rooms-page"
TEACHER_NEXT = "/scheduling-page"
TEACHER_REVIEW = "/admin/teacher-accounts"
TAIPEI_TIME = timezone(timedelta(hours=8))


def return_path(value: str) -> str:
    path = unquote(value.partition("?")[0].partition("#")[0])
    if (
        not value.startswith("/")
        or path.startswith("//")
        or "\\" in path
        or any(ord(char) < 32 or ord(char) == 127 for char in path + value)
    ):
        return DEFAULT_NEXT
    return value


def login_url(destination: str) -> str:
    return "/login?" + urlencode({"next": return_path(destination)})


def google_config():
    return tuple(os.getenv(key, "") for key in (
        "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI"
    ))


def session_csrf(request):
    if "signin_csrf" not in request.session:
        request.session["signin_csrf"] = secrets.token_urlsafe(32)
    return request.session["signin_csrf"]


def render_login(request, destination, *, error=None, status_code=200, registering=False):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "destination": return_path(destination),
            "login_url": login_url(destination),
            "registering": registering,
            "csrf": session_csrf(request),
            "user": request.session.get("user"),
            "google_enabled": all(google_config()),
            "google_signed_in": request.session.get("google_signed_in", False),
            "error": error,
            "notice": request.session.pop("signin_notice", None),
        },
        status_code=status_code,
        headers={"Cache-Control": "no-store"},
    )


def check_csrf(request, csrf):
    expected = request.session.get("signin_csrf")
    if not expected or not secrets.compare_digest(csrf.encode(), expected.encode()):
        raise HTTPException(status_code=403, detail="請重新開啟登入頁")


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, next: str = DEFAULT_NEXT):
    return render_login(request, next)


@router.post("/login", response_class=HTMLResponse)
def password_login(
    request: Request, username: str = Form(...), password: str = Form(...),
    csrf: str = Form(...), next: str = Form(DEFAULT_NEXT),
):
    check_csrf(request, csrf)
    try:
        user = authenticate(username, password)
    except HTTPException as exc:
        return render_login(request, next, error=exc.detail, status_code=exc.status_code)
    start_session(request, user)
    return RedirectResponse(return_path(next), status_code=303)


@router.get("/register/teacher", response_class=HTMLResponse)
def teacher_registration_page(request: Request, next: str = TEACHER_NEXT):
    if request.session.get("user"):
        return RedirectResponse(login_url(next), status_code=303)
    return render_login(request, next, registering=True)


@router.post("/register/teacher", response_class=HTMLResponse)
def teacher_registration(
    request: Request, username: str = Form(...), password: str = Form(...),
    name: str = Form(...), csrf: str = Form(...), next: str = Form(TEACHER_NEXT),
):
    if request.session.get("user"):
        return RedirectResponse(login_url(next), status_code=303)
    check_csrf(request, csrf)
    try:
        create_pending_account(username, password, name, role="teacher")
    except HTTPException as exc:
        return render_login(request, next, error=exc.detail, status_code=exc.status_code, registering=True)
    request.session["signin_notice"] = "教師帳號已送出，請等待管理員審核。"
    return RedirectResponse(login_url(next), status_code=303)


@router.post("/logout")
def logout_page(request: Request, csrf: str = Form(...), next: str = Form(DEFAULT_NEXT)):
    check_csrf(request, csrf)
    request.session.clear()
    return RedirectResponse(return_path(next), status_code=303)


@router.get(TEACHER_REVIEW, response_class=HTMLResponse)
def teacher_review_page(request: Request, admin=Depends(require_admin)):
    teachers = pending_users(teachers_only=True)
    for teacher in teachers:
        submitted_at = teacher["created_at"]
        teacher["submitted_at"] = submitted_at.replace(tzinfo=timezone.utc).astimezone(TAIPEI_TIME) if submitted_at else None
    return templates.TemplateResponse(
        request=request,
        name="admin_teacher_accounts.html",
        context={
            "teachers": teachers,
            "csrf": session_csrf(request),
            "feedback": request.session.pop("teacher_review_feedback", None),
        },
        headers={"Cache-Control": "no-store"},
    )


@router.post(TEACHER_REVIEW + "/{user_id}")
def submit_teacher_review(
    request: Request, user_id: int, action: Literal["approve", "reject"] = Form(...),
    csrf: str = Form(...), admin=Depends(require_admin),
):
    check_csrf(request, csrf)
    status, message = (
        ("approved", "教師帳號已核准。") if action == "approve" else ("rejected", "教師帳號已拒絕。")
    )
    try:
        review_pending_user(user_id, admin["id"], status, teachers_only=True)
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
        request.session["teacher_review_feedback"] = {"error": True, "message": "找不到待審核的教師申請。"}
    else:
        request.session["teacher_review_feedback"] = {"error": False, "message": message}
    return RedirectResponse(TEACHER_REVIEW, status_code=303)


@router.post("/auth/google")
def google_start(
    request: Request, csrf: str = Form(...), next: str = Form(DEFAULT_NEXT),
    password: str = Form(""),
):
    check_csrf(request, csrf)
    client_id, secret, redirect_uri = google_config()
    if not all((client_id, secret, redirect_uri)):
        return render_login(request, next, error="Google 登入尚未啟用", status_code=503)

    user_id = None
    if request.session.get("user"):
        if request.session.get("google_signed_in"):
            return RedirectResponse(login_url(next), status_code=303)
        try:
            current = require_approved_user(request)
            verified = authenticate(current["username"], password)
            if verified["id"] != current["id"]:
                raise HTTPException(status_code=403, detail="帳號已變更，請重新登入")
        except HTTPException as exc:
            return render_login(request, next, error=exc.detail, status_code=exc.status_code)
        user_id = current["id"]

    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(32)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).decode().rstrip("=")
    request.session["google_flow"] = {
        "state": state, "verifier": verifier, "user_id": user_id,
        "next": return_path(next), "expires": time.time() + 600,
    }
    query = urlencode({
        "client_id": client_id, "redirect_uri": redirect_uri,
        "response_type": "code", "scope": "openid profile",
        "state": state, "prompt": "select_account",
        "code_challenge": challenge, "code_challenge_method": "S256",
    })
    return RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?" + query, status_code=303)


class NoGoogleRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def google_profile(code, verifier):
    client_id, secret, redirect_uri = google_config()
    # urllib uses the platform's trusted certificate store for TLS verification.
    opener = build_opener(NoGoogleRedirects())
    token_request = URLRequest(
        "https://oauth2.googleapis.com/token",
        data=urlencode({
            "code": code, "client_id": client_id, "client_secret": secret,
            "redirect_uri": redirect_uri, "grant_type": "authorization_code",
            "code_verifier": verifier,
        }).encode(),
    )
    with opener.open(token_request, timeout=10) as response:
        token = json.load(response)["access_token"]
    profile_request = URLRequest(
        "https://openidconnect.googleapis.com/v1/userinfo",
        headers={"Authorization": f"Bearer {token}"},
    )
    with opener.open(profile_request, timeout=10) as response:
        profile = json.load(response)
    subject = profile["sub"]
    if not isinstance(subject, str) or not subject or len(subject) > 255:
        raise ValueError("Invalid Google subject")
    return profile


def google_avatar(picture):
    if isinstance(picture, str) and len(picture) <= 512:
        try:
            url = urlsplit(picture)
        except ValueError:
            return None
        if url.scheme == "https" and url.netloc.endswith(".googleusercontent.com") and "@" not in url.netloc:
            return picture
    return None


def google_account(subject, user_id, *, name="Google 使用者"):
    with get_db() as conn:
        with conn.cursor() as cur:
            if user_id is not None:
                cur.execute(
                    """UPDATE users SET google_sub = %s
                       WHERE id = %s AND status = 'approved'
                         AND (google_sub IS NULL OR google_sub = %s)
                       RETURNING id, username, name, role""",
                    (subject, user_id, subject),
                )
                return cur.fetchone()

            select_account = """SELECT id, username, name, role, status FROM users
                                WHERE google_sub = %s"""
            cur.execute(select_account, (subject,))
            user = cur.fetchone()
            if user is None:
                cur.execute(
                    """INSERT INTO users (username, password_hash, name, google_sub, role, status)
                       VALUES (%s, %s, %s, %s, 'user', 'approved')
                       ON CONFLICT (google_sub) DO NOTHING
                       RETURNING id, username, name, role, status""",
                    ("google_" + secrets.token_hex(16), password_hash.hash(secrets.token_urlsafe(32)),
                     name, subject),
                )
                user = cur.fetchone()
                if user is None:
                    cur.execute(select_account, (subject,))
                    user = cur.fetchone()
            return user if user and user["status"] == "approved" else None


@router.get("/auth/google/callback")
def google_callback(request: Request, state: str = "", code: str = ""):
    flow = request.session.get("google_flow")
    if not flow and request.session.get("google_signed_in") and request.session.get("user"):
        return RedirectResponse("/login", status_code=303)
    if (
        not flow
        or flow["expires"] < time.time()
        or not secrets.compare_digest(state.encode(), flow["state"].encode())
    ):
        return render_login(request, DEFAULT_NEXT, error="Google 驗證已失效，請重試", status_code=400)
    request.session.pop("google_flow")
    destination = flow["next"]
    session_id = (request.session.get("user") or {}).get("id")
    if not code or session_id != flow["user_id"] or not all(google_config()):
        return render_login(request, destination, error="Google 驗證未完成，請重試", status_code=400)
    try:
        profile = google_profile(code, flow["verifier"])
    except (URLError, TimeoutError, KeyError, TypeError, ValueError):
        return render_login(request, destination, error="無法完成 Google 驗證，請重試", status_code=502)
    try:
        if session_id is None:
            name = profile.get("name")
            name = name.replace("\x00", "").strip()[:100] if isinstance(name, str) else ""
            user = google_account(profile["sub"], None, name=name or "Google 使用者")
        else:
            user = google_account(profile["sub"], session_id)
    except UniqueViolation:
        return render_login(request, destination, error="此 Google 帳號已綁定其他帳號", status_code=409)

    if not user:
        error = (
            "此帳號尚未核准或已被拒絕"
            if session_id is None else "無法綁定，請確認帳號已核准且尚未綁定其他 Google 帳號"
        )
        return render_login(request, destination, error=error, status_code=403)
    start_session(request, user)
    request.session["google_signed_in"] = True
    avatar = google_avatar(profile.get("picture"))
    if avatar:
        request.session["google_avatar"] = avatar
    if session_id is not None:
        request.session["signin_notice"] = "已綁定 Google 帳號，下次可使用 Google 登入"
        return RedirectResponse(login_url(destination), status_code=303)
    return RedirectResponse(destination, status_code=303)
