"""RCCC draw timer web app. Run with Uvicorn (one worker)."""

import hmac
import os
import secrets
from io import BytesIO
from ipaddress import ip_address, ip_interface
from pathlib import Path
from typing import Literal

import qrcode
from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from timer.engine import Config
from timer.presets import load_presets
from timer.state import Conflict, State

ROOT = Path(__file__).resolve().parent


class StartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=0)
    preset: str | None = None
    overrides: dict = Field(default_factory=dict)


class ActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=0)
    action: Literal["pause", "resume", "stop", "adjust"]
    seconds: int | None = Field(default=None, ge=-3600, le=3600)


def create_app(data_dir: Path | None = None, secret: str | None = None, clock=None):
    data = Path(
        data_dir or os.environ.get("RCCC_TIMER_DATA_DIR", ROOT / "data")
    ).resolve()
    data.mkdir(parents=True, exist_ok=True)
    state = State(data / "timer.sqlite3", **({"clock": clock} if clock else {}))

    require_passcode = (
        os.environ.get(
            "RCCC_TIMER_REQUIRE_PASSCODE",
            "true",
        )
        .strip()
        .lower()
    )

    if require_passcode not in ("true", "false"):
        raise ValueError("RCCC_TIMER_REQUIRE_PASSCODE must be true or false.")

    require_passcode = require_passcode == "true"

    control_interface = (
        ip_interface(os.environ["RCCC_TIMER_CONTROL_CIDR"])
        if not require_passcode
        else None
    )

    local_only = not require_passcode and control_interface.network.is_loopback

    key = None

    if require_passcode:
        key = secret or os.environ.get("RCCC_TIMER_CONTROL_PASSCODE")

        if not key:
            key_file = data / "control-key.txt"

            try:
                fd = os.open(
                    key_file,
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                    0o600,
                )

                with os.fdopen(fd, "w") as file:
                    file.write(secrets.token_urlsafe(18) + "\n")

            except FileExistsError:
                pass

            key = key_file.read_text().strip()

        if len(key) < 12:
            raise ValueError(
                "RCCC_TIMER_CONTROL_PASSCODE must be at least 12 characters."
            )

    app = FastAPI(
        title="RCCC Draw Timer",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.timer = state
    app.mount("/static", StaticFiles(directory=ROOT / "frontend"), name="static")
    app.mount("/assets", StaticFiles(directory=ROOT / "assets"), name="assets")

    @app.middleware("http")
    async def no_cache(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/") or request.url.path in (
            "/",
            "/control",
            "/display",
            "/overlay",
        ):
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    def authenticate(request: Request, authorization):
        if require_passcode:
            supplied = (authorization or "").removeprefix("Bearer ")

            if not hmac.compare_digest(
                supplied.encode(),
                key.encode(),
            ):
                raise HTTPException(
                    401,
                    "Invalid volunteer access code.",
                )

        else:
            try:
                client_ip = ip_address(request.client.host)
                server_ip = ip_address(request.scope["server"][0])

                allowed = (
                    client_ip in control_interface.network
                    and server_ip == control_interface.ip
                )

            except (ValueError, AttributeError, TypeError):
                allowed = False

            if not allowed:
                raise HTTPException(
                    403,
                    "Connect to RCCC Timer Wi-Fi to use controls.",
                )

    @app.exception_handler(Conflict)
    async def conflict_handler(request: Request, exc: Conflict):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.get("/")
    @app.get("/control")
    def control():
        return FileResponse(ROOT / "frontend/control.html")

    @app.get("/display")
    @app.get("/panel")
    def display():
        return FileResponse(ROOT / "frontend/display.html")

    @app.get("/overlay")
    def overlay():
        return FileResponse(ROOT / "frontend/overlay.html")

    @app.get("/api/state")
    def get_state():
        return {
            **state.snapshot(),
            "local_only": local_only,
        }

    @app.get("/api/health")
    def health():
        return {"ok": True}

    @app.get("/api/presets")
    def presets():
        return [
            {
                "id": id,
                "name": title,
                "config": conf.model_dump(),
            }
            for id, (title, conf) in load_presets(ROOT / "configs").items()
        ]

    @app.post("/api/auth")
    def auth(
        request: Request,
        authorization: str | None = Header(default=None),
    ):
        authenticate(request, authorization)
        return {"ok": True}

    @app.post("/api/start")
    def start(
        request: Request,
        payload: StartRequest,
        authorization: str | None = Header(default=None),
    ):
        authenticate(request, authorization)

        if payload.preset is None:
            config, name = Config(), "Custom"
        else:
            available = load_presets(ROOT / "configs")
            if payload.preset not in available:
                raise HTTPException(404, "Unknown preset.")
            name, config = available[payload.preset]
        try:
            config = Config.model_validate({**config.model_dump(), **payload.overrides})
        except ValidationError as exc:
            raise HTTPException(
                422, "; ".join(error["msg"] for error in exc.errors())
            ) from exc
        if config.max_min is not None and config.elapsed_min >= config.max_min:
            raise HTTPException(
                422, "Elapsed time must be less than the maximum draw time."
            )
        return state.mutate("start", payload.revision, config=config, preset=name)

    @app.post("/api/action")
    def action(
        request: Request,
        payload: ActionRequest,
        authorization: str | None = Header(default=None),
    ):
        authenticate(request, authorization)
        if payload.action == "adjust" and not payload.seconds:
            raise HTTPException(422, "Provide a nonzero adjustment in seconds.")
        return state.mutate(payload.action, payload.revision, seconds=payload.seconds)

    @app.get("/control-qr.png")
    def control_qr():
        url = os.environ.get(
            "RCCC_TIMER_CONTROL_URL",
            "http://10.42.0.1:5006/control",
        )

        qr = qrcode.QRCode(
            box_size=10,
            border=4,
        )

        qr.add_data(url)
        qr.make(fit=True)

        image = qr.make_image(
            fill_color="black",
            back_color="white",
        )

        buffer = BytesIO()
        image.save(buffer, format="PNG")

        return Response(
            content=buffer.getvalue(),
            media_type="image/png",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/control-mode")
    def control_mode(request: Request):
        if not require_passcode:
            authenticate(request, None)

        return {
            "require_passcode": require_passcode,
        }

    return app
