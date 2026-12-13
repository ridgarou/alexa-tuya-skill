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
                            ensure_selections_preserved, replace_policy)
from .device_catalog import refresh_catalog
from .cloud_api import CloudApiProvider, CloudApiError, HOSTS
from .session import SessionStore
from .alexa_discovery import preview_discovery
from .alexa_state import preview_state, resolve_endpoint, EndpointUnavailable
from .alexa_control import control_endpoint, prepare_temperature_command, OPERATIONS
from .command_execution import execute_temperature, RequestConflict
from .cloud_api import decimal_temperature
from .cloud_runtime import CloudRuntime
from .cloud_credentials import CloudCredentials, CredentialVault
from cryptography.exceptions import InvalidTag


class Selection(BaseModel):
    revision: str = Field(min_length=64, max_length=64)
    capabilities: list[str] = Field(max_length=2)
    alexa_name: str | None = Field(default=None, max_length=128)


class DevicePolicy(BaseModel):
    revision: str = Field(min_length=64, max_length=64)
    blocked: bool
    allow_write: bool
    min_c: int = 10
    max_c: int = 28


def create_app(catalog_path=None, password=None, *, provider_factory=CloudApiProvider, credential_key=None):
    if password is None:
        password = os.environ.get("ALEXA_TUYA_ADMIN_PASSWORD", "")
    if len(password) < 24 or not password.isascii():
        raise RuntimeError("Set a strong ASCII administration password (24+ characters)")
    path = catalog_path or "/data/catalog.json"
    if credential_key is None:
        credential_key = os.environ.get("ALEXA_TUYA_CREDENTIAL_KEY", "")
    vault = CredentialVault(Path(path).with_name("cloud-credentials.json"), credential_key) if credential_key else None
    csrf = hmac.new(password.encode(), b"alexa-tuya-admin-csrf-v1",
                    hashlib.sha256).hexdigest()
    runtime = CloudRuntime()

    def make_provider(credentials, *, allowed_write_devices=(), fresh=False, cache_specifications=False):
        if provider_factory is CloudApiProvider:
            return CloudApiProvider(credentials.client_id, credentials.client_secret, credentials.region,
                                    allowed_write_devices=allowed_write_devices, runtime=runtime,
                                    share_token=not fresh, cache_specifications=cache_specifications)
        if allowed_write_devices:
            return provider_factory(credentials.client_id, credentials.client_secret, credentials.region,
                                    allowed_write_devices=allowed_write_devices)
        return provider_factory(credentials.client_id, credentials.client_secret, credentials.region)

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

    def credential_status():
        if vault is None:
            return {"enabled": False, "configured": False, "usable": False}
        try:
            store = SessionStore(path)
            with store.locked():
                catalog = store.load()
                record = vault.load_record()
                if record is None:
                    return {"enabled": True, "configured": False, "usable": False}
                try:
                    credentials = vault.decrypt(record, catalog["project_key"])
                    return {"enabled": True, "configured": True, "usable": True,
                            "region": credentials.region}
                except (InvalidTag, ValueError, TypeError, KeyError, AttributeError):
                    return {"enabled": True, "configured": True, "usable": False}
        except (OSError, ValueError, TypeError, KeyError):
            return {"enabled": True, "configured": False, "usable": False}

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

    def update_policy(device_ref, expected_revision, blocked, allow_write, min_c, max_c):
        try:
            store = SessionStore(path)
            with store.locked():
                catalog = store.load()
                view = replace_policy(catalog, device_ref, expected_revision, blocked=blocked,
                                      allow_write=allow_write, min_c=min_c, max_c=max_c)
                store.save(catalog)
                return view
        except StaleCatalogError:
            raise HTTPException(409, "Catalog changed; reload before saving") from None
        except KeyError:
            raise HTTPException(404, "Device or catalog field not found") from None
        except ValueError:
            raise HTTPException(422, "Invalid device policy") from None
        except (OSError, TypeError):
            raise HTTPException(503, "Catalog unavailable") from None

    @app.put("/api/admin/devices/{device_ref}/policy", dependencies=[Depends(authenticate)])
    def put_policy(device_ref: str, policy: DevicePolicy,
                   x_csrf_token: Annotated[str, Header()] = ""):
        check_csrf(x_csrf_token)
        return update_policy(device_ref, policy.revision, policy.blocked,
                             policy.allow_write, policy.min_c, policy.max_c)

    @app.post("/devices/{device_ref}/policy", dependencies=[Depends(authenticate)])
    def form_policy(device_ref: str, revision: Annotated[str, Form()],
                    csrf_token: Annotated[str, Form()],
                    blocked: Annotated[bool, Form()] = False,
                    allow_write: Annotated[bool, Form()] = False,
                    min_c: Annotated[int, Form()] = 10,
                    max_c: Annotated[int, Form()] = 28):
        check_csrf(csrf_token)
        update_policy(device_ref, revision, blocked, allow_write, min_c, max_c)
        return RedirectResponse("/", status_code=303)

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
                                           "filters": filters, "refreshed": refreshed == "1",
                                           "cloud_credentials": credential_status(),
                                           "discovery_endpoints": discovery_preview()["response"]["event"]["payload"]["endpoints"],
                                           "new_request_id": lambda: secrets.token_hex(16)})

    @app.get("/api/admin/alexa/discovery-preview", dependencies=[Depends(authenticate)])
    def discovery_preview():
        try:
            store = SessionStore(path)
            with store.locked():
                return preview_discovery(store.load())
        except FileNotFoundError:
            raise HTTPException(409, "Catalog missing") from None
        except (OSError, ValueError, KeyError, TypeError):
            raise HTTPException(503, "Catalog unavailable") from None

    @app.post("/api/admin/alexa/state-preview", dependencies=[Depends(authenticate)])
    def state_preview(endpoint: Annotated[str, Form()], csrf_token: Annotated[str, Form()],
                      revision: Annotated[str, Form()]):
        check_csrf(csrf_token)
        if vault is None:
            raise HTTPException(503, "Credential storage not enabled")
        try:
            store = SessionStore(path)
            with store.locked():
                catalog = store.load()
                if catalog_revision(catalog) != revision:
                    raise StaleCatalogError()
                # Reject unselected or blocked endpoints before contacting Tuya.
                try:
                    resolve_endpoint(catalog, endpoint)
                except KeyError:
                    raise HTTPException(404, "Endpoint not selected") from None
                record = vault.load_record()
                if record is None:
                    raise HTTPException(409, "No saved Cloud credentials")
                credentials = vault.decrypt(record, catalog["project_key"])
            provider = make_provider(credentials, cache_specifications=True)
            result = preview_state(catalog, endpoint, provider)
            with store.locked():
                if catalog_revision(store.load()) != revision or vault.load_record() != record:
                    raise StaleCatalogError()
            return result
        except StaleCatalogError:
            raise HTTPException(409, "Catalog or credentials changed; reload") from None
        except EndpointUnavailable:
            raise HTTPException(409, "Endpoint unavailable; no state reported") from None
        except CloudApiError as exc:
            raise HTTPException(502, str(exc)) from None
        except (InvalidTag, OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(503, "State unavailable or invalid; no state reported") from None

    @app.post("/api/admin/alexa/control-preview", dependencies=[Depends(authenticate)])
    def control_preview(endpoint: Annotated[str, Form()], csrf_token: Annotated[str, Form()],
                        revision: Annotated[str, Form()], operation: Annotated[str, Form()],
                        temperature: Annotated[str, Form()]):
        check_csrf(csrf_token)
        if operation not in OPERATIONS or len(temperature) > 32:
            raise HTTPException(422, "Unsupported thermostat request")
        try:
            requested = decimal_temperature(temperature)
            payload = {OPERATIONS[operation]: {"value": requested, "scale": "CELSIUS"}}
        except ValueError:
            raise HTTPException(422, "Invalid temperature") from None
        if vault is None:
            raise HTTPException(503, "Credential storage not enabled")
        try:
            store = SessionStore(path)
            with store.locked():
                catalog = store.load()
                if catalog_revision(catalog) != revision:
                    raise StaleCatalogError()
                control_endpoint(catalog, endpoint)
                record = vault.load_record()
                if record is None:
                    raise HTTPException(409, "No saved Cloud credentials")
                credentials = vault.decrypt(record, catalog["project_key"])
            provider = make_provider(credentials)
            result = prepare_temperature_command(catalog, endpoint, operation, payload, provider)
            with store.locked():
                if catalog_revision(store.load()) != revision or vault.load_record() != record:
                    raise StaleCatalogError()
            return result
        except StaleCatalogError:
            raise HTTPException(409, "Catalog or credentials changed; reload") from None
        except EndpointUnavailable:
            raise HTTPException(409, "Endpoint unavailable; no command sent") from None
        except PermissionError:
            raise HTTPException(403, "Control not authorized") from None
        except KeyError:
            raise HTTPException(404, "Endpoint or required metadata missing") from None
        except ValueError:
            raise HTTPException(422, "Temperature or metadata incompatible with policy or device") from None
        except CloudApiError as exc:
            raise HTTPException(502, str(exc)) from None
        except (InvalidTag, OSError, RuntimeError, TypeError, AttributeError):
            raise HTTPException(503, "Control preview unavailable; no command sent") from None

    @app.post("/api/admin/alexa/control-execute", dependencies=[Depends(authenticate)])
    def control_execute(endpoint: Annotated[str, Form()], csrf_token: Annotated[str, Form()],
                        revision: Annotated[str, Form()], operation: Annotated[str, Form()],
                        temperature: Annotated[str, Form()], request_id: Annotated[str, Form()],
                        confirmation: Annotated[str, Form()]):
        check_csrf(csrf_token)
        if confirmation != "CONFIRM":
            raise HTTPException(403, "Explicit confirmation required")
        if operation not in OPERATIONS or len(temperature) > 32:
            raise HTTPException(422, "Unsupported thermostat request")
        if vault is None:
            raise HTTPException(503, "Credential storage not enabled")
        try:
            requested = decimal_temperature(temperature)
            payload = {OPERATIONS[operation]: {"value": requested, "scale": "CELSIUS"}}
            store = SessionStore(path)
            # Serialize local executions and policy/credential edits using the same lock.
            # No nested lock is taken by the execution service or credential vault.
            with store.locked():
                catalog = store.load()
                if catalog_revision(catalog) != revision:
                    raise StaleCatalogError()
                device = control_endpoint(catalog, endpoint)
                record = vault.load_record()
                if record is None:
                    raise HTTPException(409, "No saved Cloud credentials")
                credentials = vault.decrypt(record, catalog["project_key"])
                provider = make_provider(credentials, allowed_write_devices={device["id"]})
                journal = SessionStore(Path(path).with_name("command-journal.json"))
                return execute_temperature(catalog, endpoint, operation, payload, request_id,
                                           provider, journal, confirmed=True)
        except (StaleCatalogError, RequestConflict, EndpointUnavailable):
            raise HTTPException(409, "Conflict or unavailable endpoint; review before submitting a new order") from None
        except PermissionError:
            raise HTTPException(403, "Control not authorized") from None
        except KeyError:
            raise HTTPException(404, "Endpoint or required metadata missing") from None
        except ValueError:
            raise HTTPException(422, "Temperature or metadata incompatible with policy or device") from None
        except CloudApiError as exc:
            raise HTTPException(502, str(exc)) from None
        except (InvalidTag, OSError, RuntimeError, TypeError, AttributeError):
            raise HTTPException(503, "Execution unavailable or result unknown; inspect device before any new request") from None

    @app.get("/api/admin/cloud/metrics", dependencies=[Depends(authenticate)])
    def cloud_metrics():
        return runtime.snapshot()

    @app.get("/api/admin/catalog", dependencies=[Depends(authenticate)])
    def get_catalog():
        return {**read_catalog(), "csrf_token": csrf,
                "cloud_credentials": credential_status()}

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

    def synchronize(expected_revision, credentials=None, *, use_saved=False, remember=False):
        if (use_saved or remember) and vault is None:
            raise HTTPException(503, "Credential storage is not enabled")
        try:
            store = SessionStore(path)
            with store.locked():
                previous = store.load()
                if catalog_revision(previous) != expected_revision:
                    raise StaleCatalogError()
                record = vault.load_record() if (use_saved or remember) else None
                if use_saved:
                    if record is None:
                        raise HTTPException(409, "No saved Cloud credentials")
                    try:
                        credentials = vault.decrypt(record, previous["project_key"])
                    except (InvalidTag, ValueError, TypeError, KeyError, AttributeError):
                        raise HTTPException(409, "Saved credentials cannot be decrypted; configure again") from None
                if previous["project_key"] != credentials.project_key:
                    raise HTTPException(409, "Cloud project does not match the existing catalog")
            provider = make_provider(credentials, fresh=not use_saved)
            refreshed = refresh_catalog(provider, credentials.project_key, previous)
            ensure_selections_preserved(previous, refreshed)
            with store.locked():
                if catalog_revision(store.load()) != expected_revision:
                    raise StaleCatalogError()
                if (use_saved or remember) and vault.load_record() != record:
                    raise StaleCatalogError()
                # Independently atomic files, under the same lock. No write to Tuya.
                store.save(refreshed)
                if remember:
                    vault.save(credentials, previous["project_key"])
                runtime.clear(tokens=not use_saved)
            return RedirectResponse("/?refreshed=1", status_code=303)
        except StaleCatalogError:
            raise HTTPException(409, "Catalog or credentials changed, or a selection would be lost; reload and review")
        except CloudApiError as exc:
            raise HTTPException(502, str(exc)) from None
        except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(503, "Catalog synchronization failed") from None

    @app.post("/catalog/sync", dependencies=[Depends(authenticate)])
    def sync_catalog(revision: Annotated[str, Form()], csrf_token: Annotated[str, Form()],
                     region: Annotated[str, Form()], client_id: Annotated[str, Form()],
                     client_secret: Annotated[str, Form()],
                     remember: Annotated[bool, Form()] = False):
        check_csrf(csrf_token)
        try:
            credentials = CloudCredentials(region, client_id, client_secret)
        except ValueError:
            raise HTTPException(422, "Invalid Cloud configuration") from None
        return synchronize(revision, credentials, remember=remember)

    @app.post("/catalog/sync-saved", dependencies=[Depends(authenticate)])
    def sync_saved(revision: Annotated[str, Form()], csrf_token: Annotated[str, Form()]):
        check_csrf(csrf_token)
        return synchronize(revision, use_saved=True)

    @app.post("/cloud/forget", dependencies=[Depends(authenticate)])
    def forget_credentials(revision: Annotated[str, Form()], csrf_token: Annotated[str, Form()]):
        check_csrf(csrf_token)
        if vault is None:
            raise HTTPException(503, "Credential storage is not enabled")
        try:
            store = SessionStore(path)
            with store.locked():
                if catalog_revision(store.load()) != revision:
                    raise StaleCatalogError()
                vault.delete()
                runtime.clear()
            return RedirectResponse("/", status_code=303)
        except StaleCatalogError:
            raise HTTPException(409, "Catalog changed; reload before deleting credentials") from None
        except (OSError, ValueError, KeyError, TypeError):
            raise HTTPException(503, "Credential deletion failed") from None

    return app
