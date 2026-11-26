"""Geradores de dados sinteticos usados nas mensagens de log."""

import random
import uuid

USERS = [
    {"id": 1001, "email": "ana.souza@example.com", "plan": "enterprise"},
    {"id": 1002, "email": "bruno.lima@example.com", "plan": "pro"},
    {"id": 1003, "email": "carla.mendes@example.com", "plan": "free"},
    {"id": 1004, "email": "diego.rocha@example.com", "plan": "pro"},
    {"id": 1005, "email": "elisa.martins@example.com", "plan": "enterprise"},
]

SERVICES = [
    "auth-service", "billing-service", "catalog-service", "checkout-service",
    "notification-service", "search-service", "inventory-service",
]

ENDPOINTS = [
    "GET /api/v1/orders", "POST /api/v1/orders", "GET /api/v1/products",
    "POST /api/v1/payments", "GET /api/v1/users/me", "PUT /api/v1/cart",
    "DELETE /api/v1/sessions", "GET /api/v1/search",
]

INFO_MESSAGES = [
    "Requisicao processada com sucesso",
    "Cache atualizado",
    "Usuario autenticado",
    "Pedido criado",
    "Pagamento confirmado",
    "Email enfileirado para envio",
    "Sincronizacao de estoque concluida",
    "Webhook entregue ao destino",
]

DEBUG_MESSAGES = [
    "Payload recebido e validado",
    "Query executada",
    "Cache hit",
    "Cache miss, buscando na origem",
    "Conexao obtida do pool",
    "Feature flag avaliada",
    "Serializando resposta",
]

WARNING_MESSAGES = [
    "Latencia acima do esperado",
    "Pool de conexoes proximo do limite",
    "Rate limit em 85% da cota",
    "Resposta do upstream degradada, usando fallback",
    "Token proximo da expiracao",
    "Retentativa agendada apos falha transitoria",
    "Payload maior que o recomendado",
]

ERROR_MESSAGES = [
    "Falha ao gravar no banco de dados",
    "Timeout ao chamar servico externo",
    "Resposta invalida do gateway de pagamento",
    "Falha na publicacao da mensagem na fila",
    "Erro ao renovar o token de acesso",
    "Conflito de versao ao atualizar o registro",
]

CRITICAL_MESSAGES = [
    "Banco de dados primario indisponivel",
    "Pool de conexoes exaurido",
    "Falha total no provedor de pagamento",
    "Disco com menos de 2% de espaco livre",
    "Circuit breaker aberto para todas as rotas",
]

REGIONS = ["us-east-1", "sa-east-1", "eu-west-1"]
HTTP_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]


def random_user() -> dict:
    return random.choice(USERS)


def random_ip() -> str:
    return f"{random.randint(10, 200)}.{random.randint(0, 255)}.{random.randint(0, 255)}.{random.randint(1, 254)}"


def order_id() -> str:
    return f"ORD-{random.randint(100000, 999999)}"


def payment_id() -> str:
    return f"PAY-{uuid.uuid4().hex[:12].upper()}"


def base_context() -> dict:
    """Campos de contexto comuns, para dar volume e variedade aos eventos."""
    user = random_user()
    return {
        "user_id": user["id"],
        "user_email": user["email"],
        "user_plan": user["plan"],
        "client_ip": random_ip(),
        "upstream_service": random.choice(SERVICES),
        "region": random.choice(REGIONS),
        "duration_ms": round(random.uniform(1.5, 1200.0), 2),
    }


def message_for(level: str) -> str:
    pool = {
        "DEBUG": DEBUG_MESSAGES,
        "INFO": INFO_MESSAGES,
        "WARNING": WARNING_MESSAGES,
        "ERROR": ERROR_MESSAGES,
        "CRITICAL": CRITICAL_MESSAGES,
    }.get(level.upper(), INFO_MESSAGES)
    return random.choice(pool)
