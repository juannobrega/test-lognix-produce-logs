"""Gerador continuo: fica produzindo logs em background ate ser parado."""

import asyncio
import logging
import random
from dataclasses import dataclass, field

from fastapi import APIRouter, Query

from app import fake_data
from app.logging_setup import get_logger, new_request_id, new_trace_id, request_id_var, trace_id_var

router = APIRouter(prefix="/generator", tags=["gerador continuo"])
log = get_logger("app.generator")


@dataclass
class GeneratorState:
    task: asyncio.Task | None = None
    rate_per_second: float = 5.0
    error_rate: float = 0.2
    emitted: int = 0
    by_level: dict = field(default_factory=dict)

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()


state = GeneratorState()

_WEIGHTS_BASE = {"DEBUG": 0.30, "INFO": 0.40, "WARNING": 0.10}


def _pick_level(error_rate: float) -> str:
    """Divide error_rate entre ERROR e CRITICAL e o resto entre os demais niveis."""
    normal_share = max(0.0, 1.0 - error_rate)
    levels = {k: v * normal_share / sum(_WEIGHTS_BASE.values()) for k, v in _WEIGHTS_BASE.items()}
    levels["ERROR"] = error_rate * 0.85
    levels["CRITICAL"] = error_rate * 0.15
    return random.choices(list(levels), weights=list(levels.values()))[0]


async def _run(rate_per_second: float, error_rate: float) -> None:
    interval = 1.0 / rate_per_second
    log.info(
        "Gerador continuo iniciado",
        extra={"event": "generator.started", "rate_per_second": rate_per_second, "error_rate": error_rate},
    )
    try:
        while True:
            request_id_var.set(new_request_id())
            trace_id_var.set(new_trace_id())
            level = _pick_level(error_rate)

            if level in ("ERROR", "CRITICAL"):
                try:
                    raise random.choice(
                        [
                            ConnectionError("connection reset by peer"),
                            TimeoutError("upstream timeout after 5000ms"),
                            ValueError("unexpected payload shape"),
                            KeyError("payment_intent"),
                        ]
                    )
                except Exception:
                    log.log(
                        getattr(logging, level),
                        fake_data.message_for(level),
                        exc_info=True,
                        extra={**fake_data.base_context(), "event": "generator.tick"},
                    )
            else:
                log.log(
                    getattr(logging, level),
                    fake_data.message_for(level),
                    extra={**fake_data.base_context(), "event": "generator.tick"},
                )

            state.emitted += 1
            state.by_level[level] = state.by_level.get(level, 0) + 1
            await asyncio.sleep(interval)
    except asyncio.CancelledError:
        log.info(
            "Gerador continuo encerrado",
            extra={"event": "generator.stopped", "emitted": state.emitted, **state.by_level},
        )
        raise


@router.post("/start", summary="Comeca a produzir logs continuamente")
async def start(
    rate_per_second: float = Query(5.0, gt=0, le=500, description="Eventos por segundo"),
    error_rate: float = Query(0.2, ge=0.0, le=1.0, description="Fracao de ERROR/CRITICAL"),
):
    if state.running:
        return {
            "status": "already_running",
            "rate_per_second": state.rate_per_second,
            "error_rate": state.error_rate,
            "emitted": state.emitted,
        }

    state.rate_per_second = rate_per_second
    state.error_rate = error_rate
    state.emitted = 0
    state.by_level = {}
    state.task = asyncio.create_task(_run(rate_per_second, error_rate))
    return {"status": "started", "rate_per_second": rate_per_second, "error_rate": error_rate}


@router.post("/stop", summary="Para a producao continua de logs")
async def stop():
    if not state.running:
        return {"status": "not_running"}
    state.task.cancel()
    try:
        await state.task
    except asyncio.CancelledError:
        pass
    state.task = None
    return {"status": "stopped", "emitted": state.emitted, "by_level": state.by_level}


@router.get("/status", summary="Estado atual do gerador continuo")
async def status():
    return {
        "running": state.running,
        "rate_per_second": state.rate_per_second,
        "error_rate": state.error_rate,
        "emitted": state.emitted,
        "by_level": state.by_level,
    }


async def shutdown() -> None:
    """Cancela a task de geracao no encerramento da aplicacao."""
    if state.running:
        state.task.cancel()
        try:
            await state.task
        except asyncio.CancelledError:
            pass
        state.task = None
