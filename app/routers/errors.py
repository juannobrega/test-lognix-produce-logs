"""Endpoints que provocam erros reais, com stacktrace no log."""

import asyncio
import random

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app import fake_data
from app.logging_setup import get_logger

router = APIRouter(prefix="/errors", tags=["erros"])
log = get_logger("app.errors")


class _Payload(BaseModel):
    quantity: int
    price: float


@router.get("/unhandled", summary="Excecao nao tratada -> 500 + stacktrace")
async def unhandled():
    ctx = fake_data.base_context()
    log.info("Iniciando operacao que vai falhar", extra={**ctx, "event": "unhandled.start"})
    data = {"order": fake_data.order_id()}
    return data["payment"]  # KeyError proposital


@router.get("/zero-division", summary="ZeroDivisionError -> 500 + stacktrace")
async def zero_division():
    total, items = 1540.0, 0
    log.debug("Calculando ticket medio", extra={"event": "metrics.avg", "total": total, "items": items})
    return {"average": total / items}


@router.get("/type-error", summary="TypeError -> 500 + stacktrace")
async def type_error():
    quantity = "3"
    log.warning("Campo quantity recebido como string", extra={"event": "payload.suspect", "quantity": quantity})
    return {"total": quantity * None}


@router.get("/validation", summary="ValidationError do pydantic (capturada e logada)")
async def validation():
    raw = {"quantity": "muitos", "price": "de graca"}
    try:
        _Payload(**raw)
    except Exception:
        log.error(
            "Payload invalido recebido do cliente",
            exc_info=True,
            extra={**fake_data.base_context(), "event": "validation.failed", "payload": raw},
        )
        raise HTTPException(status_code=422, detail="Payload invalido")


@router.get("/database", summary="Falha de banco de dados (capturada e logada)")
async def database():
    ctx = fake_data.base_context()
    log.debug("Obtendo conexao do pool", extra={**ctx, "event": "db.acquire", "pool_size": 20})
    try:
        raise ConnectionError(
            "could not connect to server: Connection refused "
            "(host=db-primary.internal port=5432)"
        )
    except ConnectionError:
        log.critical(
            "Banco de dados primario indisponivel",
            exc_info=True,
            extra={
                **ctx,
                "event": "db.unavailable",
                "db_host": "db-primary.internal",
                "db_name": "orders",
                "severity": "P1",
            },
        )
        raise HTTPException(status_code=503, detail="Banco de dados indisponivel")


@router.get("/timeout", summary="Timeout em chamada externa (com retentativas logadas)")
async def timeout(attempts: int = Query(3, ge=1, le=10)):
    ctx = fake_data.base_context()
    for attempt in range(1, attempts + 1):
        log.warning(
            "Timeout ao chamar servico externo, agendando retentativa",
            extra={
                **ctx,
                "event": "upstream.timeout",
                "attempt": attempt,
                "max_attempts": attempts,
                "timeout_ms": 5000,
            },
        )
        await asyncio.sleep(0.05)
    try:
        raise TimeoutError("read timeout after 5000ms calling https://api.gateway.internal/v1/charge")
    except TimeoutError:
        log.error(
            "Chamada externa falhou depois de todas as retentativas",
            exc_info=True,
            extra={**ctx, "event": "upstream.exhausted", "attempts": attempts},
        )
        raise HTTPException(status_code=504, detail="Upstream timeout")


@router.get("/chain", summary="Excecao encadeada (raise ... from ...)")
async def chain():
    ctx = fake_data.base_context()
    try:
        try:
            int("not-a-number")
        except ValueError as original:
            raise RuntimeError("falha ao processar o lote de pagamentos") from original
    except RuntimeError:
        log.error(
            "Erro encadeado durante o processamento",
            exc_info=True,
            extra={**ctx, "event": "batch.failed", "batch_id": fake_data.payment_id()},
        )
        raise HTTPException(status_code=500, detail="Erro no processamento do lote")


@router.get("/http/{status_code}", summary="Retorna o status HTTP pedido, com log no nivel adequado")
async def http_status(status_code: int):
    if not 100 <= status_code <= 599:
        raise HTTPException(status_code=400, detail="status_code deve estar entre 100 e 599")

    ctx = fake_data.base_context()
    message = f"Resposta HTTP {status_code} devolvida ao cliente"
    extra = {**ctx, "event": "http.response", "http_status": status_code}

    if status_code >= 500:
        log.error(message, extra=extra)
    elif status_code >= 400:
        log.warning(message, extra=extra)
    else:
        log.info(message, extra=extra)

    raise HTTPException(status_code=status_code, detail=message)


@router.get("/slow", summary="Requisicao lenta -> log de latencia alta")
async def slow(seconds: float = Query(3.0, ge=0.1, le=60.0)):
    ctx = fake_data.base_context()
    log.info("Requisicao lenta iniciada", extra={**ctx, "event": "slow.start", "expected_s": seconds})
    await asyncio.sleep(seconds)
    log.warning(
        "Requisicao concluida acima do SLO",
        extra={**ctx, "event": "slow.finished", "duration_ms": round(seconds * 1000, 2), "slo_ms": 500},
    )
    return {"slept_seconds": seconds}


@router.get("/flaky", summary="Falha de forma intermitente conforme a taxa informada")
async def flaky(failure_rate: float = Query(0.5, ge=0.0, le=1.0)):
    ctx = fake_data.base_context()
    if random.random() < failure_rate:
        try:
            raise IOError("broken pipe while streaming response")
        except IOError:
            log.error(
                "Requisicao instavel falhou",
                exc_info=True,
                extra={**ctx, "event": "flaky.failed", "failure_rate": failure_rate},
            )
            raise HTTPException(status_code=502, detail="Falha intermitente")
    log.info("Requisicao instavel teve sucesso", extra={**ctx, "event": "flaky.ok"})
    return {"status": "ok"}


@router.get("/auth", summary="Falhas de autenticacao em sequencia (401 e bloqueio)")
async def auth(attempts: int = Query(5, ge=1, le=50)):
    user = fake_data.random_user()
    ip = fake_data.random_ip()
    for attempt in range(1, attempts + 1):
        log.warning(
            "Tentativa de login invalida",
            extra={
                "event": "auth.failed",
                "user_email": user["email"],
                "client_ip": ip,
                "attempt": attempt,
                "reason": "invalid_credentials",
            },
        )
    log.critical(
        "Conta bloqueada por excesso de tentativas",
        extra={
            "event": "auth.locked",
            "user_email": user["email"],
            "client_ip": ip,
            "attempts": attempts,
            "severity": "P2",
        },
    )
    raise HTTPException(status_code=401, detail="Credenciais invalidas")
