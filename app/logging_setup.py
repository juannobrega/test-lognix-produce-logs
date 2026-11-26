"""Configuracao de logging estruturado.

Emite em stdout e, opcionalmente, em arquivo rotativo. Dois formatos:
- json: uma linha JSON por evento (ideal para ingestao por ferramentas)
- text: linha legivel por humanos
"""

import json
import logging
import logging.handlers
import os
import socket
import sys
import time
import uuid
from contextvars import ContextVar

from app.config import settings

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
trace_id_var: ContextVar[str] = ContextVar("trace_id", default="-")

HOSTNAME = socket.gethostname()

# Atributos padrao de LogRecord: tudo que nao estiver aqui veio de `extra=`
# e e promovido para o corpo do evento.
_RESERVED = {
    "args", "asctime", "created", "exc_info", "exc_text", "filename", "funcName",
    "levelname", "levelno", "lineno", "module", "msecs", "message", "msg", "name",
    "pathname", "process", "processName", "relativeCreated", "stack_info",
    "taskName", "thread", "threadName",
}


class JsonFormatter(logging.Formatter):
    """Serializa cada LogRecord como uma unica linha JSON."""

    def format(self, record: logging.LogRecord) -> str:
        event = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created))
            + f".{int(record.msecs):03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "service": settings.service_name,
            "environment": settings.environment,
            "host": HOSTNAME,
            "pid": record.process,
            "thread": record.threadName,
            "file": f"{record.filename}:{record.lineno}",
            "function": record.funcName,
            "request_id": request_id_var.get(),
            "trace_id": trace_id_var.get(),
        }

        for key, value in record.__dict__.items():
            if key not in _RESERVED and not key.startswith("_"):
                event[key] = value

        if record.exc_info:
            exc_type, exc_value, _ = record.exc_info
            event["error"] = {
                "type": exc_type.__name__ if exc_type else None,
                "message": str(exc_value) if exc_value else None,
                "stacktrace": self.formatException(record.exc_info),
            }
        if record.stack_info:
            event["stack_info"] = self.formatStack(record.stack_info)

        return json.dumps(event, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    """Formato legivel, com request_id e campos extras no final da linha."""

    default_time_format = "%Y-%m-%d %H:%M:%S"

    def format(self, record: logging.LogRecord) -> str:
        base = (
            f"{self.formatTime(record, self.default_time_format)}.{int(record.msecs):03d} "
            f"{record.levelname:<8} [{settings.service_name}] "
            f"[req={request_id_var.get()}] "
            f"{record.name}:{record.funcName}:{record.lineno} - {record.getMessage()}"
        )
        extras = {
            k: v
            for k, v in record.__dict__.items()
            if k not in _RESERVED and not k.startswith("_")
        }
        if extras:
            base += " | " + " ".join(f"{k}={v}" for k, v in extras.items())
        if record.exc_info:
            base += "\n" + self.formatException(record.exc_info)
        if record.stack_info:
            base += "\n" + self.formatStack(record.stack_info)
        return base


def _build_formatter() -> logging.Formatter:
    return JsonFormatter() if settings.log_format == "json" else TextFormatter()


def setup_logging() -> None:
    """Instala handlers no root logger e alinha os loggers do uvicorn."""
    formatter = _build_formatter()
    level = getattr(logging, settings.log_level, logging.INFO)

    handlers: list[logging.Handler] = []

    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setFormatter(formatter)
    handlers.append(stdout_handler)

    if settings.log_file:
        directory = os.path.dirname(settings.log_file)
        if directory:
            os.makedirs(directory, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            settings.log_file,
            maxBytes=settings.log_file_max_bytes,
            backupCount=settings.log_file_backup_count,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        handlers.append(file_handler)

    root = logging.getLogger()
    for existing in list(root.handlers):
        root.removeHandler(existing)
    for handler in handlers:
        root.addHandler(handler)
    root.setLevel(level)

    # Uvicorn traz handlers proprios; removemos para nao duplicar a saida.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uv_logger = logging.getLogger(name)
        uv_logger.handlers = []
        uv_logger.propagate = True


def new_request_id() -> str:
    return uuid.uuid4().hex[:16]


def new_trace_id() -> str:
    return uuid.uuid4().hex


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
