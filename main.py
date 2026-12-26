import os
from dotenv import load_dotenv

load_dotenv()

# Load Azure Key Vault secrets BEFORE importing
# modules that depend on environment variables.
from utils.keyvault import load_all_secrets

count = load_all_secrets()
print(f"Loaded {count} secrets from Azure Key Vault")

from starlette.middleware.sessions import SessionMiddleware
from fastapi import FastAPI, Request


from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates




# MSAL auth router
from auth import router as auth_router
from auth import ensure_token

# Admin module routes
from admin_routes import router as admin_router

BASE_URL = os.getenv("BASE_URL", "http://localhost:8001")

app = FastAPI(title="SM Admin Module")

session_secret = os.getenv("SMAM_SECRET_SESSION")

if not session_secret:
    raise RuntimeError("SMAM_SECRET_SESSION is not configured")

app.add_middleware(
    SessionMiddleware,
    secret_key=session_secret,
    session_cookie="smam_session",
    max_age=28800,
    same_site="lax",
    https_only=BASE_URL.startswith("https://"),
)


from utils.code_table_loader import load_code_table

app.state.code_table = load_code_table()

# Static + templates
app.mount("/static", StaticFiles(directory="static"), name="static")
#templates = Jinja2Templates(directory="templates")

# Routers
app.include_router(auth_router)
app.include_router(admin_router)

@app.get("/")
async def root(request: Request):

    if request.session.get("authenticated") is True:
        return RedirectResponse("/admin/screen1")

    return RedirectResponse("/auth/start")