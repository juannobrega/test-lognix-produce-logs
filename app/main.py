"""API feita para produzir logs sob demanda (teste de ferramenta de monitoracao)."""

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import stats
from app.config import settings
from app.logging_setup import (
    get_logger,
    new_request_id,
    new_trace_id,
    request_id_var,
    setup_logging,
    trace_id_var,
)
from app.routers import basic, errors, generator

setup_logging()
stats.install()
log = get_logger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info(
        "Aplicacao iniciada",
        extra={
            "event": "app.startup",
            "log_level": settings.log_level,
            "log_format": settings.log_format,
            "log_file": settings.log_file or None,
        },
    )
    yield
    await generator.shutdown()
    log.info("Aplicacao encerrada", extra={"event": "app.shutdown", **stats.snapshot()})


app = FastAPI(
    title="Log Producer API",
    description=(
        "Cada endpoint provoca um tipo especifico de log. Use /generator/start "
        "para producao continua em background."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(basic.router)
app.include_router(errors.router)
app.include_router(generator.router)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Correlaciona a requisicao e registra inicio/fim com latencia."""
    incoming = request.headers.get("x-request-id")
    request_id_var.set(incoming or new_request_id())
    trace_id_var.set(request.headers.get("x-trace-id") or new_trace_id())

    started = time.perf_counter()
    log.info(
        f"--> {request.method} {request.url.path}",
        extra={
            "event": "request.started",
            "http_method": request.method,
            "http_path": request.url.path,
            "http_query": str(request.url.query),
            "client_ip": request.client.host if request.client else None,
            "user_agent": request.headers.get("user-agent"),
        },
    )

    try:
        response = await call_next(request)
    except Exception:
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        log.exception(
            f"<-- {request.method} {request.url.path} 500",
            extra={
                "event": "request.failed",
                "http_method": request.method,
                "http_path": request.url.path,
                "http_status": 500,
                "duration_ms": duration_ms,
            },
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Erro interno", "request_id": request_id_var.get()},
        )

    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    extra = {
        "event": "request.finished",
        "http_method": request.method,
        "http_path": request.url.path,
        "http_status": response.status_code,
        "duration_ms": duration_ms,
    }
    message = f"<-- {request.method} {request.url.path} {response.status_code} ({duration_ms}ms)"

    if response.status_code >= 500:
        log.error(message, extra=extra)
    elif response.status_code >= 400 or duration_ms > 1000:
        log.warning(message, extra=extra)
    else:
        log.info(message, extra=extra)

    response.headers["x-request-id"] = request_id_var.get()
    return response


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    log.warning(
        f"HTTPException {exc.status_code} em {request.url.path}",
        extra={
            "event": "http.exception",
            "http_status": exc.status_code,
            "http_path": request.url.path,
            "detail": str(exc.detail),
        },
    )
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "request_id": request_id_var.get()},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    log.error(
        f"Parametros invalidos em {request.url.path}",
        extra={"event": "request.validation_error", "http_path": request.url.path, "errors": exc.errors()},
    )
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors(), "request_id": request_id_var.get()},
    )


@app.get("/", tags=["meta"], summary="Lista o que cada endpoint produz")
async def index():
    return {
        "service": settings.service_name,
        "docs": "/docs",
        "endpoints": {
            "GET /logs/debug": "1 log DEBUG",
            "GET /logs/info": "1 log INFO",
            "GET /logs/warning": "1 log WARNING",
            "GET /logs/error": "1 log ERROR",
            "GET /logs/critical": "1 log CRITICAL",
            "GET /logs/all": "1 log de cada nivel",
            "GET /logs/custom?level=&message=&repeat=": "log customizado",
            "GET /logs/burst?count=&error_rate=&delay_ms=": "rajada de logs",
            "GET /logs/access-pattern?count=": "logs de acesso HTTP simulados",
            "GET /errors/unhandled": "excecao nao tratada (500 + stacktrace)",
            "GET /errors/zero-division": "ZeroDivisionError (500 + stacktrace)",
            "GET /errors/type-error": "TypeError (500 + stacktrace)",
            "GET /errors/validation": "ValidationError logada (422)",
            "GET /errors/database": "falha de banco, CRITICAL (503)",
            "GET /errors/timeout?attempts=": "timeout com retentativas (504)",
            "GET /errors/chain": "excecao encadeada (500)",
            "GET /errors/http/{status_code}": "qualquer status HTTP",
            "GET /errors/slow?seconds=": "requisicao lenta + log de latencia",
            "GET /errors/flaky?failure_rate=": "falha intermitente (502)",
            "GET /errors/auth?attempts=": "falhas de login + bloqueio (401)",
            "POST /generator/start?rate_per_second=&error_rate=": "producao continua em background",
            "POST /generator/stop": "para a producao continua",
            "GET /generator/status": "estado do gerador",
            "GET /stats": "contagem de logs emitidos por nivel",
            "POST /stats/reset": "zera a contagem",
            "GET /health": "healthcheck",
        },
    }


@app.get("/health", tags=["meta"], summary="Healthcheck")
async def health():
    log.debug("Healthcheck respondido", extra={"event": "health.check"})
    return {"status": "healthy", "service": settings.service_name}


@app.get("/stats", tags=["meta"], summary="Quantos logs a app ja emitiu, por nivel")
async def get_stats():
    return {"counts": stats.snapshot(), "generator_running": generator.state.running}


@app.post("/stats/reset", tags=["meta"], summary="Zera os contadores")
async def reset_stats():
    stats.reset()
    log.info("Contadores de log zerados", extra={"event": "stats.reset"})
    return {"status": "reset"}
