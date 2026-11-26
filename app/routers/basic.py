"""Endpoints que disparam logs simples, por nivel."""

import asyncio
import logging
import random
import time

from fastapi import APIRouter, Query

from app import fake_data
from app.logging_setup import get_logger

router = APIRouter(prefix="/logs", tags=["logs basicos"])
log = get_logger("app.logs")


@router.get("/debug", summary="Emite 1 log DEBUG")
async def emit_debug():
    ctx = fake_data.base_context()
    log.debug(fake_data.message_for("DEBUG"), extra={**ctx, "event": "manual.debug"})
    return {"emitted": "DEBUG", "context": ctx}


@router.get("/info", summary="Emite 1 log INFO")
async def emit_info():
    ctx = fake_data.base_context()
    log.info(fake_data.message_for("INFO"), extra={**ctx, "event": "manual.info"})
    return {"emitted": "INFO", "context": ctx}


@router.get("/warning", summary="Emite 1 log WARNING")
async def emit_warning():
    ctx = fake_data.base_context()
    log.warning(fake_data.message_for("WARNING"), extra={**ctx, "event": "manual.warning"})
    return {"emitted": "WARNING", "context": ctx}


@router.get("/error", summary="Emite 1 log ERROR (sem stacktrace)")
async def emit_error():
    ctx = fake_data.base_context()
    log.error(
        fake_data.message_for("ERROR"),
        extra={**ctx, "event": "manual.error", "error_code": f"E{random.randint(1000, 9999)}"},
    )
    return {"emitted": "ERROR", "context": ctx}


@router.get("/critical", summary="Emite 1 log CRITICAL")
async def emit_critical():
    ctx = fake_data.base_context()
    log.critical(
        fake_data.message_for("CRITICAL"),
        extra={**ctx, "event": "manual.critical", "alert": True, "severity": "P1"},
    )
    return {"emitted": "CRITICAL", "context": ctx}


@router.get("/all", summary="Emite 1 log de cada nivel")
async def emit_all():
    for level in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
        log.log(
            getattr(logging, level),
            fake_data.message_for(level),
            extra={**fake_data.base_context(), "event": "manual.all"},
        )
    return {"emitted": ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]}


@router.get("/custom", summary="Emite um log com nivel e mensagem customizados")
async def emit_custom(
    level: str = Query("INFO", pattern="^(?i)(debug|info|warning|error|critical)$"),
    message: str = Query("Log customizado para teste de monitoracao"),
    repeat: int = Query(1, ge=1, le=1000),
):
    level_no = getattr(logging, level.upper())
    for index in range(repeat):
        log.log(
            level_no,
            message,
            extra={**fake_data.base_context(), "event": "manual.custom", "sequence": index + 1},
        )
    return {"emitted": level.upper(), "count": repeat, "message": message}


@router.get("/burst", summary="Rajada de logs (volume) com distribuicao de niveis")
async def emit_burst(
    count: int = Query(100, ge=1, le=20000, description="Quantidade de eventos"),
    error_rate: float = Query(0.15, ge=0.0, le=1.0, description="Fracao de ERROR/CRITICAL"),
    delay_ms: int = Query(0, ge=0, le=1000, description="Pausa entre eventos"),
):
    started = time.perf_counter()
    produced = {"DEBUG": 0, "INFO": 0, "WARNING": 0, "ERROR": 0, "CRITICAL": 0}

    for index in range(count):
        roll = random.random()
        if roll < error_rate * 0.8:
            level = "ERROR"
        elif roll < error_rate:
            level = "CRITICAL"
        elif roll < error_rate + 0.15:
            level = "WARNING"
        elif roll < error_rate + 0.55:
            level = "INFO"
        else:
            level = "DEBUG"

        log.log(
            getattr(logging, level),
            fake_data.message_for(level),
            extra={
                **fake_data.base_context(),
                "event": "burst",
                "sequence": index + 1,
                "burst_size": count,
            },
        )
        produced[level] += 1
        if delay_ms:
            await asyncio.sleep(delay_ms / 1000)

    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    log.info(
        "Rajada de logs concluida",
        extra={"event": "burst.finished", "count": count, "duration_ms": elapsed_ms, **produced},
    )
    return {"count": count, "by_level": produced, "duration_ms": elapsed_ms}


@router.get("/access-pattern", summary="Simula trafego HTTP de varios servicos (log de acesso)")
async def access_pattern(count: int = Query(50, ge=1, le=5000)):
    for _ in range(count):
        endpoint = random.choice(fake_data.ENDPOINTS)
        status = random.choices(
            [200, 201, 204, 301, 400, 401, 403, 404, 429, 500, 502, 503],
            weights=[55, 8, 4, 2, 6, 4, 2, 5, 3, 5, 3, 3],
        )[0]
        level = logging.INFO if status < 400 else (logging.WARNING if status < 500 else logging.ERROR)
        method, path = endpoint.split(" ", 1)
        log.log(
            level,
            f'{method} {path} -> {status}',
            extra={
                **fake_data.base_context(),
                "event": "http.access",
                "http_method": method,
                "http_path": path,
                "http_status": status,
                "bytes_sent": random.randint(120, 85000),
                "user_agent": random.choice(
                    ["curl/8.4.0", "Mozilla/5.0", "PostmanRuntime/7.39.0", "python-requests/2.32.3"]
                ),
            },
        )
    return {"count": count}
