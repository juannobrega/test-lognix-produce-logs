# Log Producer API

FastAPI feita para **produzir logs** — normais e de erro — para testar ferramenta de monitoracao de logs.
Cada endpoint provoca um tipo especifico de evento; `/generator/start` deixa a app produzindo logs continuamente em background.

## Rodar

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 2222
```

Docker:

```bash
docker compose up --build        # logs em ./logs/app.log e no stdout do container
```

Swagger em http://localhost:2222/docs · lista de endpoints em http://localhost:2222/

## Saida dos logs

Vai para **stdout** e, se `LOG_FILE` estiver definido, tambem para um **arquivo rotativo**.

Formato `json` (padrao) — uma linha por evento:

```json
{"timestamp":"2026-11-26T19:42:00.326Z","level":"CRITICAL","logger":"app.errors",
 "message":"Banco de dados primario indisponivel","service":"lognix-log-producer",
 "environment":"development","host":"srv-01","pid":22561,"thread":"MainThread",
 "file":"errors.py:62","function":"database","request_id":"fa4bebe0af5e","trace_id":"7ec56aa7f395",
 "event":"db.unavailable","db_host":"db-primary.internal","severity":"P1",
 "error":{"type":"ConnectionError","message":"could not connect to server...","stacktrace":"Traceback..."}}
```

Formato `text` (`LOG_FORMAT=text`):

```
2026-11-26 16:42:25.869 WARNING  [lognix-log-producer] [req=req-demo] app.errors:timeout:95 - Timeout ao chamar servico externo | attempt=1 timeout_ms=5000
```

Todo log carrega `request_id` e `trace_id` (respeita os headers `x-request-id` / `x-trace-id`, se enviados), entao da para correlacionar a requisicao inteira na ferramenta de monitoracao.

## Endpoints

### Logs por nivel

| Endpoint | Produz |
|---|---|
| `GET /logs/debug` | 1 log DEBUG |
| `GET /logs/info` | 1 log INFO |
| `GET /logs/warning` | 1 log WARNING |
| `GET /logs/error` | 1 log ERROR |
| `GET /logs/critical` | 1 log CRITICAL |
| `GET /logs/all` | 1 log de cada nivel |
| `GET /logs/custom?level=error&message=texto&repeat=10` | logs com nivel e mensagem que voce escolher |
| `GET /logs/burst?count=1000&error_rate=0.2&delay_ms=0` | rajada de volume, com a fracao de erro que quiser |
| `GET /logs/access-pattern?count=200` | logs de acesso HTTP simulados (metodo, rota, status, bytes) |

### Erros (com stacktrace)

| Endpoint | Produz | HTTP |
|---|---|---|
| `GET /errors/unhandled` | `KeyError` nao tratada, pega pelo middleware | 500 |
| `GET /errors/zero-division` | `ZeroDivisionError` | 500 |
| `GET /errors/type-error` | `TypeError` | 500 |
| `GET /errors/chain` | excecao encadeada (`raise ... from ...`) | 500 |
| `GET /errors/validation` | `ValidationError` do pydantic, logada como ERROR | 422 |
| `GET /errors/database` | falha de conexao com o banco, log CRITICAL | 503 |
| `GET /errors/timeout?attempts=3` | timeout de upstream com retentativas em WARNING | 504 |
| `GET /errors/flaky?failure_rate=0.5` | falha intermitente | 502 ou 200 |
| `GET /errors/auth?attempts=5` | falhas de login + bloqueio de conta (CRITICAL) | 401 |
| `GET /errors/slow?seconds=3` | requisicao lenta + log de latencia acima do SLO | 200 |
| `GET /errors/http/{status_code}` | qualquer status entre 100 e 599, logado no nivel adequado | o pedido |

### Producao continua

| Endpoint | O que faz |
|---|---|
| `POST /generator/start?rate_per_second=10&error_rate=0.2` | comeca a produzir logs em background, sem parar |
| `POST /generator/stop` | para |
| `GET /generator/status` | taxa atual e quantos eventos ja sairam |

```bash
curl -X POST "http://localhost:2222/generator/start?rate_per_second=20&error_rate=0.3"
curl -X POST "http://localhost:2222/generator/stop"
```

### Meta

| Endpoint | O que faz |
|---|---|
| `GET /` | lista todos os endpoints e o que cada um produz |
| `GET /health` | healthcheck (log DEBUG) |
| `GET /stats` | quantos logs a app ja emitiu, por nivel |
| `POST /stats/reset` | zera os contadores |

## Gerar carga variada

```bash
./load.sh http://localhost:2222 100 0.3    # base_url, iteracoes, pausa
```

Sorteia endpoints de sucesso e de erro, imprimindo o status de cada chamada.

## Configuracao

Variaveis de ambiente (veja `.env.example`):

| Variavel | Padrao | Descricao |
|---|---|---|
| `LOG_LEVEL` | `DEBUG` | nivel minimo emitido |
| `LOG_FORMAT` | `json` | `json` ou `text` |
| `LOG_FILE` | `logs/app.log` | arquivo de log; vazio = so stdout |
| `LOG_FILE_MAX_BYTES` | `10485760` | tamanho antes de rotacionar |
| `LOG_FILE_BACKUP_COUNT` | `5` | arquivos rotacionados mantidos |
| `SERVICE_NAME` | `lognix-log-producer` | campo `service` dos eventos |
| `ENVIRONMENT` | `development` | campo `environment` dos eventos |

## Estrutura

```
app/
  main.py            # app, middleware de request/latencia, handlers de excecao, /stats
  config.py          # configuracao via env
  logging_setup.py   # formatters json/text, request_id, arquivo rotativo
  fake_data.py       # usuarios, servicos e mensagens sinteticas
  stats.py           # contadores por nivel
  routers/
    basic.py         # logs por nivel, rajada, acesso HTTP
    errors.py        # erros variados com stacktrace
    generator.py     # producao continua em background
load.sh              # gerador de carga variada
```
