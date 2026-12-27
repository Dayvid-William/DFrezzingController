import logging
import multiprocessing
import os
import sys
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from typing import TypeVar

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from adapters import BaseAcAdapter, HisenseAdapter, MideaAdapter
from config import get_logger, settings, setup_logging
from config.timing import measure_step, reset_request_timer, start_request_timer
from enums import Brand
from schemas import AcCommand, AcStatus, BaseSession, LoginRequest
from session_store import KeyringSessionManager


class QuietStatusPollFilter(logging.Filter):
    """Oculta logs repetitivos de GET /ac/status bem-sucedidos, mantendo erros visíveis."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        if "GET /ac/status" not in msg:
            return True
        if record.levelno >= logging.WARNING:
            return True
        if any(code in msg for code in (" 400", " 401", " 403", " 404", " 500", " 502", " 503", " 504")):
            return True
        return False


setup_logging()
logger = get_logger("main")

_status_filter = QuietStatusPollFilter()
logger.addFilter(_status_filter)
logging.getLogger("uvicorn.access").addFilter(_status_filter)

T = TypeVar("T")

session_manager = KeyringSessionManager()

ADAPTER_FACTORIES: dict[Brand, Callable[[], BaseAcAdapter[BaseSession]]] = {
    Brand.HISENSE: HisenseAdapter,  # type: ignore[dict-item]
    Brand.MIDEA: lambda: MideaAdapter(session_manager),  # type: ignore[dict-item]
}


def _create_adapter(brand: Brand) -> BaseAcAdapter[BaseSession]:
    return ADAPTER_FACTORIES[brand]()


async def _bootstrap_adapter() -> tuple[BaseAcAdapter[BaseSession], Brand] | tuple[None, None]:
    saved = session_manager.load()
    if saved:
        logger.info("Restaurando sessão do cofre do Windows (brand=%s)", saved.brand.value)
        adapter = _create_adapter(saved.brand)
        await adapter.restore(saved)
        return adapter, saved.brand

    if settings.cl_user and settings.cl_pass:
        logger.info("Login automático via variáveis de ambiente (Hisense)")
        adapter = _create_adapter(Brand.HISENSE)
        session = await adapter.login(settings.cl_user, settings.cl_pass)
        session_manager.save(session)
        return adapter, Brand.HISENSE

    logger.info("Nenhuma sessão encontrada — aguardando login via POST /auth/login")
    return None, None


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.adapter = None
    app.state.brand = None
    try:
        adapter, brand = await _bootstrap_adapter()
        app.state.adapter = adapter
        app.state.brand = brand
    except HTTPException as exc:
        logger.warning("Bootstrap falhou (%s): %s — API iniciada sem sessão", exc.status_code, exc.detail)
    except Exception as exc:
        logger.error("Erro inesperado durante bootstrap (%s): %s", type(exc).__name__, exc)
    yield
    app.state.adapter = None
    app.state.brand = None


app = FastAPI(title=settings.app_title, lifespan=lifespan)


@app.middleware("http")
async def catch_unhandled_errors(request: Request, call_next):
    """Intercepta exceções não tratadas antes do ServerErrorMiddleware/uvicorn, classificando o status HTTP."""
    try:
        return await call_next(request)
    except Exception as exc:
        error_text = str(exc) or type(exc).__name__
        lower = error_text.lower()

        is_auth_error = any(
            token in lower
            for token in ("401", "3101", "3102", "unauthorized", "password", "credential", "login", "auth")
        )
        is_network_error = any(
            token in lower
            for token in ("packet", "discover", "socket", "6444", "timed out", "timeout", "unreachable")
        )

        if is_auth_error:
            logger.warning("%s %s — Falha de autenticação: %s", request.method, request.url.path, error_text)
            return JSONResponse(status_code=401, content={"detail": error_text})

        if is_network_error:
            logger.warning("%s %s — Aparelho inacessível na rede: %s", request.method, request.url.path, error_text)
            return JSONResponse(status_code=502, content={"detail": error_text})

        logger.error("%s %s — %s: %s", request.method, request.url.path, type(exc).__name__, error_text)
        return JSONResponse(status_code=500, content={"detail": "Erro interno do servidor."})


@app.middleware("http")
async def measure_endpoint_timing(request: Request, call_next):
    """Mede o tempo total e todas as sub-etapas de cada endpoint, expondo em Server-Timing."""
    timer, token = start_request_timer()
    try:
        response = await call_next(request)
    finally:
        total_ms = timer.total_ms()
        server_timing = timer.header_value()
        summary = timer.log_summary()
        reset_request_timer(token)

    response.headers["Server-Timing"] = server_timing
    response.headers["X-Process-Time-Ms"] = f"{total_ms:.1f}"
    logger.info("[TIMING] %s %s -> %s", request.method, request.url.path, summary)
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
    expose_headers=["Server-Timing", "X-Process-Time-Ms"],
    max_age=86400,
    allow_credentials=True,
)


def _require_adapter() -> BaseAcAdapter[BaseSession]:
    if app.state.adapter is None:
        raise HTTPException(
            status_code=401,
            detail="Nenhum aparelho pareado. Realize o login em POST /auth/login.",
        )
    return app.state.adapter


async def _run_with_reconnect(operation: Callable[[BaseAcAdapter[BaseSession]], Awaitable[T]]) -> T:
    """Executa operações no adapter em memória e renova a sessão via cofre do Windows se o token expirar."""
    adapter = _require_adapter()
    try:
        with measure_step("adapter_call"):
            return await operation(adapter)
    except Exception as exc:
        lower = str(exc).lower()
        is_expired = any(token in lower for token in ("401", "token", "expired", "unauthorized", "login"))
        if app.state.brand == Brand.HISENSE and is_expired:
            saved = session_manager.load()
            if saved:
                logger.info("Sessão Hisense expirada — renovando via cofre do Windows")
                with measure_step("session_restore"):
                    refreshed_adapter = _create_adapter(saved.brand)
                    await refreshed_adapter.restore(saved)
                    app.state.adapter = refreshed_adapter
                with measure_step("adapter_retry"):
                    return await operation(refreshed_adapter)
        raise


@app.get("/health")
async def health():
    has_session = app.state.adapter is not None
    brand_value = app.state.brand.value if app.state.brand else None
    return {
        "status": "ok",
        "mode": "local",
        "hasSession": has_session,
        "brand": brand_value,
    }


@app.post("/auth/login")
async def auth_login(payload: LoginRequest):
    logger.info("Login solicitado (brand=%s)", payload.brand.value)
    adapter = _create_adapter(payload.brand)
    with measure_step("adapter_login"):
        session = await adapter.login(payload.email, payload.password)
    with measure_step("keyring_save"):
        session_manager.save(session)
    app.state.adapter = adapter
    app.state.brand = payload.brand
    logger.info("Login realizado com sucesso (device=%s)", session.device_name)
    return {
        "ok": True,
        "brand": payload.brand,
        "deviceName": session.device_name,
        "online": True,
    }


@app.post("/auth/logout")
async def auth_logout():
    session_manager.clear()
    app.state.adapter = None
    app.state.brand = None
    logger.info("Logout realizado")
    return {"ok": True}


@app.get("/ac/status", response_model=AcStatus)
async def get_ac_status(force: bool = False):
    return await _run_with_reconnect(lambda adapter: adapter.get_status(force=force))


@app.post("/ac/command", response_model=AcStatus)
async def send_ac_command(payload: AcCommand):
    logger.info("Comando recebido: %s", payload.model_dump(exclude_none=True))
    return await _run_with_reconnect(lambda adapter: adapter.send_command(payload))


def _default_port() -> int:
    raw = os.getenv("DFREZZING_API_PORT", "8000")
    try:
        return int(raw)
    except ValueError:
        return 8000


if __name__ == "__main__":
    multiprocessing.freeze_support()
    host = os.getenv("DFREZZING_API_HOST", "127.0.0.1")
    port = _default_port()

    # Em binário congelado (PyInstaller), passar `app` diretamente evita falha de resolve de string
    target: object = app if getattr(sys, "frozen", False) else "main:app"

    uvicorn.run(
        target,  # type: ignore[arg-type]
        host=host,
        port=port,
        reload=False,
        log_level="info",
    )