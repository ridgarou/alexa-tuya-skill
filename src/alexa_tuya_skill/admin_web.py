"""Private, local administration prototype. Not an Alexa or public endpoint."""
import hashlib
import hmac
import os
import secrets
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Form, Header, HTTPException, Request
from fastapi.responses import RedirectResponse, HTMLResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .admin_catalog import (StaleCatalogError, admin_view, replace_selection,
                            filter_devices, revision as catalog_revision,
                            ensure_selections_preserved)
from .device_catalog import refresh_catalog
from .cloud_api import CloudApiProvider, CloudApiError, HOSTS
from .session import SessionStore


class Selection(BaseModel):
    revision: str = Field(min_length=64, max_length=64)
    capabilities: list[str] = Field(max_length=2)
    alexa_name: str | None = Field(default=None, max_length=128)


def create_app(catalog_path=None, password=None, *, provider_factory=CloudApiProvider):
    if password is None:
        password = os.environ.get("ALEXA_TUYA_ADMIN_PASSWORD", "")
    if len(password) < 24 or not password.isascii():
        raise RuntimeError("Set a strong ASCII administration password (24+ characters)")
    path = catalog_path or "/data/catalog.json"
    csrf = hmac.new(password.encode(), b"alexa-tuya-admin-csrf-v1",
                    hashlib.sha256).hexdigest()
    app = FastAPI(title="Alexa Tuya Skill Admin", docs_url=None,
                  redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
    basic = HTTPBasic()

    @app.exception_handler(RequestValidationError)
    async def sanitized_validation_error(request, exc):
        # Never echo form data (which can include Cloud credentials).
        return JSONResponse({"detail": "Invalid request"}, status_code=422)

    def authenticate(credentials: Annotated[HTTPBasicCredentials, Depends(basic)]):
        user_ok = secrets.compare_digest(credentials.username.encode(), b"admin")
        password_ok = secrets.compare_digest(credentials.password.encode(), password.encode())
        if not (user_ok and password_ok):
            raise HTTPException(401, "Authentication required",
                                headers={"WWW-Authenticate": "Basic"})

    def check_csrf(value):
        if not secrets.compare_digest(value.encode(), csrf.encode()):
            raise HTTPException(403, "Invalid CSRF token")

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'unsafe-inline'; "
            "form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
        return response

    def read_catalog():
        try:
            store = SessionStore(path)
            with store.locked():
                return admin_view(store.load())
        except FileNotFoundError:
            raise HTTPException(409, "Catalog missing; run catalog_cli sync first")
        except (OSError, ValueError, KeyError, TypeError):
            raise HTTPException(503, "Catalog unavailable")

    def update(device_ref, capabilities, expected_revision, alexa_name=None):
        try:
            store = SessionStore(path)
            with store.locked():
                catalog = store.load()
                view = replace_selection(catalog, device_ref, capabilities, expected_revision,
                                         alexa_name=alexa_name)
                store.save(catalog)
                return view
        except StaleCatalogError:
            raise HTTPException(409, "Catalog changed; reload before saving")
        except FileNotFoundError:
            raise HTTPException(409, "Catalog missing")
        except KeyError:
            raise HTTPException(404, "Device or catalog field not found")
        except ValueError:
            raise HTTPException(422, "Invalid capability selection")
        except (OSError, TypeError):
            raise HTTPException(503, "Catalog unavailable")

    @app.get("/", response_class=HTMLResponse, dependencies=[Depends(authenticate)])
    def home(request: Request, q: str = "", category: str = "",
             availability: str = "", selection: str = "", refreshed: str = ""):
        catalog = read_catalog()
        filters = {"q": q[:128], "category": category[:32],
                   "availability": availability, "selection": selection}
        devices = filter_devices(catalog["devices"], filters["q"], filters["category"],
                                 availability, selection)
        categories = sorted({d["category"] for d in catalog["devices"] if d["category"]})
        return templates.TemplateResponse(request, "admin.html",
                                          {"catalog": catalog, "csrf": csrf,
                                           "devices": devices, "categories": categories,
                                           "filters": filters, "refreshed": refreshed == "1"})

    @app.get("/api/admin/catalog", dependencies=[Depends(authenticate)])
    def get_catalog():
        return {**read_catalog(), "csrf_token": csrf}

    @app.put("/api/admin/devices/{device_ref}/selection", dependencies=[Depends(authenticate)])
    def put_selection(device_ref: str, selection: Selection,
                      x_csrf_token: Annotated[str, Header()] = ""):
        check_csrf(x_csrf_token)
        return update(device_ref, selection.capabilities, selection.revision, selection.alexa_name)

    @app.post("/devices/{device_ref}/selection", dependencies=[Depends(authenticate)])
    def form_selection(device_ref: str, revision: Annotated[str, Form()],
                       csrf_token: Annotated[str, Form()],
                       capabilities: Annotated[list[str], Form()] = [],
                       alexa_name: Annotated[str, Form()] = ""):
        check_csrf(csrf_token)
        if len(capabilities) > 2:
            raise HTTPException(422, "Invalid capability selection")
        update(device_ref, capabilities, revision, alexa_name)
        return RedirectResponse("/", status_code=303)

    @app.post("/catalog/sync", dependencies=[Depends(authenticate)])
    def sync_catalog(revision: Annotated[str, Form()], csrf_token: Annotated[str, Form()],
                     region: Annotated[str, Form()], client_id: Annotated[str, Form()],
                     client_secret: Annotated[str, Form()]):
        check_csrf(csrf_token)
        if (region not in HOSTS or not 1 <= len(client_id) <= 256
                or not 1 <= len(client_secret) <= 256):
            raise HTTPException(422, "Invalid Cloud configuration")
        project_key = hashlib.sha256((region + ":" + client_id).encode()).hexdigest()
        try:
            store = SessionStore(path)
            with store.locked():
                previous = store.load()
                if catalog_revision(previous) != revision:
                    raise StaleCatalogError()
                if previous["project_key"] != project_key:
                    raise HTTPException(409, "Cloud project does not match the existing catalog")
            # No lock held during remote requests; recheck revision before committing.
            provider = provider_factory(client_id, client_secret, region)
            refreshed = refresh_catalog(provider, project_key, previous)
            ensure_selections_preserved(previous, refreshed)
            with store.locked():
                if catalog_revision(store.load()) != revision:
                    raise StaleCatalogError()
                store.save(refreshed)
            return RedirectResponse("/?refreshed=1", status_code=303)
        except StaleCatalogError:
            raise HTTPException(409, "Catalog changed or a selection would be lost; reload and review")
        except CloudApiError as exc:
            raise HTTPException(502, str(exc)) from None
        except (OSError, RuntimeError, ValueError, KeyError, TypeError):
            raise HTTPException(503, "Catalog synchronization failed") from None

    return app
