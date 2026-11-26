"""Configuracao da aplicacao, lida de variaveis de ambiente."""

import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    value = os.getenv(name)
    return default if value is None or value == "" else value


@dataclass(frozen=True)
class Settings:
    service_name: str = field(default_factory=lambda: _env("SERVICE_NAME", "lognix-log-producer"))
    environment: str = field(default_factory=lambda: _env("ENVIRONMENT", "development"))
    log_level: str = field(default_factory=lambda: _env("LOG_LEVEL", "DEBUG").upper())
    log_format: str = field(default_factory=lambda: _env("LOG_FORMAT", "json").lower())
    log_file: str = field(default_factory=lambda: os.getenv("LOG_FILE", "logs/app.log"))
    log_file_max_bytes: int = field(default_factory=lambda: int(_env("LOG_FILE_MAX_BYTES", "10485760")))
    log_file_backup_count: int = field(default_factory=lambda: int(_env("LOG_FILE_BACKUP_COUNT", "5")))


settings = Settings()
