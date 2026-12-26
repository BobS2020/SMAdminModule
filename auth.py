import os
import msal

from dotenv import load_dotenv
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, HTMLResponse

load_dotenv()

TENANT_ID = os.getenv("TENANT_ID")
CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
BASE_URL = os.getenv("BASE_URL", "http://localhost:8001")

AUTHORITY = f"https://login.microsoftonline.com/{TENANT_ID}"
SCOPES = ["User.Read"]

router = APIRouter(prefix="/auth", tags=["auth"])


def _build_confidential_app():
    return msal.ConfidentialClientApplication(
        CLIENT_ID,
        authority=AUTHORITY,
        client_credential=CLIENT_SECRET,
    )


# --------------------------------------------------
# Start Microsoft authentication
# --------------------------------------------------

@router.get("/start")
async def auth_start(request: Request):

    msal_app = _build_confidential_app()

    flow = msal_app.initiate_auth_code_flow(
        scopes=SCOPES,
        redirect_uri=f"{BASE_URL}/auth/callback",
    )

    request.session["auth_flow"] = flow

    return RedirectResponse(flow["auth_uri"])


# --------------------------------------------------
# Microsoft authentication callback
# --------------------------------------------------

@router.get("/callback")
async def auth_callback(request: Request):

    flow = request.session.pop("auth_flow", None)

    if not flow:
        return HTMLResponse(
            "Authentication session missing. Please sign in again.",
            status_code=400,
        )

    msal_app = _build_confidential_app()

    try:
        result = msal_app.acquire_token_by_auth_code_flow(
            flow,
            dict(request.query_params),
        )
    except ValueError:
        return HTMLResponse(
            "Authentication validation failed.",
            status_code=400,
        )

    if "access_token" not in result:
        return HTMLResponse(
            "Microsoft authentication was unsuccessful.",
            status_code=401,
        )

    claims = result.get("id_token_claims", {})

    # Require an identity from the configured OBA tenant.
    if (
        claims.get("tid") != TENANT_ID
        or claims.get("aud") != CLIENT_ID
        or not claims.get("oid")
    ):
        return HTMLResponse(
            "Authentication identity could not be verified.",
            status_code=403,
        )

    user_email = claims.get("preferred_username", "")
    user_name = claims.get("name", user_email)

    # Preserve the requested destination before clearing
    # the temporary authentication session.
    redirect_target = request.session.pop(
        "post_auth_redirect",
        "/admin/screen1"
    )

    # Only allow a local Screen3 destination.
    if not redirect_target.startswith("/admin/screen3?logid="):
        redirect_target = "/admin/screen1"

    request.session.clear()

    request.session["authenticated"] = True
    request.session["user_id"] = user_email
    request.session["user_name"] = user_name
    request.session["user_oid"] = claims["oid"]

    response = RedirectResponse(
        url=redirect_target,
        status_code=303,
    )

    # Remove cookies used by the old authentication mechanism.
    response.delete_cookie("access_token")
    response.delete_cookie("user_id")
    response.delete_cookie("user_name")
    response.delete_cookie("post_auth_redirect")

    return response


# --------------------------------------------------
# Verify application session
# --------------------------------------------------

async def ensure_token(request: Request):

    if (
        request.session.get("authenticated") is True
        and request.session.get("user_oid")
    ):
        return None

    return RedirectResponse(
        url="/auth/start",
        status_code=303,
    )


# --------------------------------------------------
# Sign Out
# --------------------------------------------------

@router.get("/logout")
async def logout(request: Request):

    request.session.clear()

    response = RedirectResponse(
        url="/auth/signed-out",
        status_code=303,
    )

    response.delete_cookie("access_token")
    response.delete_cookie("user_id")
    response.delete_cookie("user_name")
    response.delete_cookie("post_auth_redirect")

    return response


@router.get("/signed-out")
async def signed_out():

    return HTMLResponse("""
        <html>
        <head>
            <title>SMAM - Signed Out</title>
        </head>

        <body style="
            font-family: Segoe UI, Arial;
            text-align: center;
            padding-top: 100px;
        ">

            <h2>You have signed out of SM Admin Module.</h2>

            <p>You may safely close this browser tab.</p>

            <p>
                <a href="/auth/start">Sign In Again</a>
            </p>

        </body>
        </html>
    """)