# hermes-figmagen — Complete Documentation

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Repository Structure](#2-repository-structure)
3. [Prerequisites](#3-prerequisites)
4. [First-Time Setup](#4-first-time-setup)
5. [Ollama — Configuration & Model Management](#5-ollama--configuration--model-management)
6. [Context Length — Where and How to Change It](#6-context-length--where-and-how-to-change-it)
7. [Hermes Agent — Configuration Reference](#7-hermes-agent--configuration-reference)
8. [Docker Compose — Up, Down, and Lifecycle](#8-docker-compose--up-down-and-lifecycle)
9. [Python Application — app.py Reference](#9-python-application--apppy-reference)
10. [API Reference — Python App (port 8000)](#10-api-reference--python-app-port-8000)
11. [API Reference — Hermes Gateway (port 8642)](#11-api-reference--hermes-gateway-port-8642)
12. [Postman Collection](#12-postman-collection)
13. [Troubleshooting](#13-troubleshooting)

---

## 1. Project Overview

This project runs a **Python application** alongside the **Hermes Agent** as a Docker Compose sidecar. The Python app exposes a simple REST API; internally it delegates generation to Hermes, which in turn calls a **local Ollama** model (`gemma4:e2b`) running on the host machine.

```
HTTP client
    │
    ▼  :8000
┌──────────────────────┐
│  figmagen-app        │   (Python · Docker)
│  container           │
└────────┬─────────────┘
         │ http://hermes:8642  (Docker bridge network)
         ▼
┌──────────────────────┐
│  hermes              │   (nousresearch/hermes-agent · Docker)
│  container           │   Gateway + OpenAI-compatible API
└────────┬─────────────┘
         │ http://host.docker.internal:11434  (macOS bridge to host)
         ▼
  Ollama (host process)
  model: gemma4:e2b-hermes  (65 536-token context window)
```

---

## 2. Repository Structure

```
hermes-figmagen/
├── app.py                  # Python HTTP server — main application
├── Dockerfile              # Builds the figmagen-app image
├── requirements.txt        # Python dependencies
├── docker-compose.yml      # Defines app + hermes sidecar
├── .env.example            # Template — copy to .env and fill in
├── .env                    # Actual secrets (git-ignored)
├── .gitignore
├── Modelfile.gemma4        # Custom Ollama model: gemma4:e2b-hermes (65 K ctx)
├── Modelfile.qwen3         # Custom Ollama model: qwen3:8b-hermes  (8 K ctx)
└── hermes-data/            # Bind-mounted into the Hermes container at /opt/data
    ├── config.yaml         # Hermes configuration (model, agent, tools, …)
    └── .gitignore          # Prevents committing .env / session files
```

---

## 3. Prerequisites

| Tool | Minimum Version | Notes |
|------|----------------|-------|
| Docker Desktop | 4.x | Enables `host.docker.internal` on macOS |
| Docker Compose | v2 (bundled) | `docker compose` (no hyphen) |
| Ollama | 0.4+ | Must be running on the host **before** starting containers |
| A pulled model | — | See §5 |

Check versions:
```bash
docker --version
docker compose version
ollama --version
```

---

## 4. First-Time Setup

### 4.1 Clone and enter the project
```bash
git clone <repo-url> hermes-figmagen
cd hermes-figmagen
```

### 4.2 Create the `.env` file
```bash
cp .env.example .env
# Open .env in your editor and replace the placeholder value:
# HERMES_API_KEY=<paste output of: openssl rand -hex 32>
openssl rand -hex 32   # copy the output into .env
```

`.env` contents:
```dotenv
HERMES_API_KEY=your-64-char-hex-secret-here
```

### 4.3 Pull the Ollama model and create the Hermes variant
```bash
# Pull the base model (downloads ~7 GB — one-time)
ollama pull gemma4:e2b

# Create a custom variant with a 65 536-token context window
# (Hermes needs ≥ 64 K tokens to fit its 24 tool-call definitions)
ollama create gemma4:e2b-hermes -f Modelfile.gemma4

# Verify
ollama list
```

### 4.4 Run the Hermes setup wizard (one-time)
```bash
# Writes hermes-data/.env with any external API keys you want to configure
# (skip or press Enter through steps you don't need — Ollama requires no key)
docker compose run --rm hermes setup
```

### 4.5 Start the stack
```bash
docker compose up -d --build
```

---

## 5. Ollama — Configuration & Model Management

### 5.1 Starting and stopping Ollama

Ollama runs as a **macOS background service** managed by launchd:

```bash
# Start (usually starts automatically on login)
ollama serve          # foreground — useful for watching logs
# or
open -a Ollama        # starts the tray app

# Stop
pkill ollama

# Check if running
ollama ps             # shows loaded models + context sizes
curl -s http://localhost:11434/api/tags | python3 -m json.tool
```

### 5.2 Model management

```bash
# List downloaded models
ollama list

# Pull a model
ollama pull gemma4:e2b
ollama pull qwen3:8b

# Remove a model
ollama rm gemma4:e2b-hermes

# Show a model's Modelfile / architecture
ollama show --modelfile gemma4:e2b
ollama show gemma4:e2b          # full info: context window, parameters, etc.

# Run an interactive chat session
ollama run gemma4:e2b
```

### 5.3 Creating custom models via Modelfile

A **Modelfile** is a recipe that layers parameters on top of a base model. The project ships two:

**`Modelfile.gemma4`** — used in production:
```
FROM gemma4:e2b
PARAMETER num_ctx 65536
```

**`Modelfile.qwen3`** — alternative (requires more RAM):
```
FROM qwen3:8b
PARAMETER num_ctx 8192
```

Common Modelfile parameters:

| Parameter | Example | Effect |
|-----------|---------|--------|
| `num_ctx` | `65536` | KV-cache size / context window in tokens |
| `num_predict` | `2048` | Maximum tokens to generate per response |
| `temperature` | `0.7` | Randomness (0 = deterministic, 2 = chaotic) |
| `top_p` | `0.9` | Nucleus sampling threshold |
| `top_k` | `40` | Top-k sampling |
| `repeat_penalty` | `1.1` | Penalise repeated tokens |
| `stop` | `"<\|end\|>"` | Custom stop sequence |

Rebuild after changing a Modelfile:
```bash
ollama create gemma4:e2b-hermes -f Modelfile.gemma4
# Then restart hermes:
docker compose restart hermes
```

### 5.4 Ollama API (host — port 11434)

Ollama itself exposes both a native API and an OpenAI-compatible API on `localhost:11434`.

```bash
# List models
curl http://localhost:11434/api/tags

# Check what is currently loaded in VRAM
ollama ps

# Chat (native API)
curl http://localhost:11434/api/chat \
  -d '{"model":"gemma4:e2b","messages":[{"role":"user","content":"hello"}],"stream":false}'

# Chat (OpenAI-compatible)
curl http://localhost:11434/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"gemma4:e2b","messages":[{"role":"user","content":"hello"}],"stream":false}'
```

---

## 6. Context Length — Where and How to Change It

There are **three layers** that each control context length independently. You must align all three.

### Layer 1 — Ollama Modelfile (`Modelfile.gemma4`)

This is the **ground truth**. Sets how many tokens the KV cache is pre-allocated for.

```
FROM gemma4:e2b
PARAMETER num_ctx 65536   ← change this value
```

Supported values and their tradeoffs:

| `num_ctx` | KV cache (approx.) | Notes |
|-----------|--------------------|-------|
| `4096`    | ~50 MB             | Ollama default — too small for Hermes tools (~15 K tokens) |
| `16384`   | ~200 MB            | Fits Hermes tools but no room for long responses |
| `32768`   | ~400 MB            | Marginal — works but tight |
| **`65536`** | **~800 MB**      | **Recommended minimum for Hermes** |
| `131072`  | ~1.6 GB            | Full architecture limit — may be slow on low-RAM Macs |

After changing `Modelfile.gemma4`:
```bash
ollama create gemma4:e2b-hermes -f Modelfile.gemma4
docker compose restart hermes
```

### Layer 2 — Hermes config (`hermes-data/config.yaml`)

Tells Hermes what context budget to assume when managing conversation history:

```yaml
model:
  model: gemma4:e2b-hermes
  context_length: 65536      # ← must match (or be ≤) Layer 1
  ollama_num_ctx: 65536      # ← instructs Hermes to request this from Ollama
```

- `context_length` — overrides Hermes's architecture-lookup check; set equal to `num_ctx`.
- `ollama_num_ctx` — Hermes passes this as a hint in Ollama API requests.

After changing `hermes-data/config.yaml`:
```bash
docker compose restart hermes
```

### Layer 3 — Per-request `max_tokens` (optional)

You can cap the *output* length on individual API calls:

```bash
curl http://localhost:8642/v1/chat/completions \
  -H "Authorization: Bearer $HERMES_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"gemma4:e2b-hermes","messages":[...],"max_tokens":512}'
```

`max_tokens` controls **output tokens only**; it does not affect the input context window.

---

## 7. Hermes Agent — Configuration Reference

### 7.1 File location

`hermes-data/config.yaml` is bind-mounted to `/opt/data/config.yaml` inside the container.  
Edit it on the host; restart the container to apply changes.

### 7.2 Key configuration sections

```yaml
# ── Model ─────────────────────────────────────────────────────────
model:
  provider: custom              # Use "custom" for self-hosted / Ollama models
  model: gemma4:e2b-hermes      # Exact name as returned by `ollama list`
  base_url: http://host.docker.internal:11434/v1   # Ollama OpenAI-compat endpoint
  api_key: none                 # Ollama requires no key
  context_length: 65536         # Overrides the architecture-detection check
  ollama_num_ctx: 65536         # Passed to Ollama at request time

# ── Agent behaviour ───────────────────────────────────────────────
agent:
  max_turns: 90                 # Max tool-call iterations per conversation turn
  gateway_timeout: 1800         # Seconds before an idle gateway session expires
  tool_use_enforcement: auto    # "auto" | "required" | "none"
  task_completion_guidance: true
  parallel_tool_call_guidance: true
  environment_probe: true       # Auto-detects OS, shell, cwd on session start

# ── Tool loop circuit breaker ─────────────────────────────────────
tool_loop_guardrails:
  hard_stop_enabled: true       # Recommended for unattended/sidecar deployments
  hard_stop_after:
    exact_failure: 5            # Stop after 5 identical tool failures
    idempotent_no_progress: 5   # Stop after 5 no-progress tool calls

# ── Terminal backend ──────────────────────────────────────────────
terminal:
  backend: local                # "local" | "docker" | "ssh" | "modal"
  timeout: 180                  # Seconds before a terminal command times out
  persistent_shell: true

# ── Concurrent sessions ───────────────────────────────────────────
max_concurrent_sessions: null   # null = unlimited; set an integer to cap
```

### 7.3 Environment variables (override `hermes-data/.env`)

These can be set in `docker-compose.yml` under `hermes.environment`:

| Variable | Default | Description |
|----------|---------|-------------|
| `API_SERVER_ENABLED` | `false` | Must be `true` to expose the `/v1/…` API |
| `API_SERVER_HOST` | `127.0.0.1` | Set to `0.0.0.0` to expose outside the container |
| `API_SERVER_KEY` | — | Bearer token required on all `/v1/…` requests |
| `API_SERVER_CORS_ORIGINS` | — | Comma-separated allowed origins, or `*` |
| `HERMES_DASHBOARD` | — | Set `1` to enable the web dashboard on port 9119 |
| `HERMES_DASHBOARD_INSECURE` | — | Set `1` to skip OAuth gate (trusted LANs only) |
| `HERMES_UID` / `HERMES_GID` | `10000` | Override the runtime user UID/GID |
| `HERMES_MAX_ITERATIONS` | `90` | Max agent tool-call iterations |
| `HERMES_SKIP_CONFIG_MIGRATION` | — | Set `1` to skip config schema auto-migration |
| `GATEWAY_ALLOW_ALL_USERS` | — | Set `true` to allow unauthenticated gateway access |

### 7.4 Useful `docker exec` commands

```bash
# Check gateway status
docker exec hermes hermes gateway status

# View live logs
docker exec hermes hermes logs --follow

# List sessions
docker exec hermes hermes sessions list

# Run a one-shot prompt
docker exec -it hermes hermes chat -q "What tools do you have?"

# Create a new profile
docker exec hermes hermes profile create coder

# Start/stop a profile gateway
docker exec hermes hermes -p coder gateway start
docker exec hermes hermes -p coder gateway stop
```

---

## 8. Docker Compose — Up, Down, and Lifecycle

### 8.1 Starting the stack

```bash
# First time — build the app image AND start all services
docker compose up -d --build

# Subsequent starts — skip the build step
docker compose up -d

# Start a single service
docker compose up -d hermes
docker compose up -d app
```

### 8.2 Stopping the stack

```bash
# Stop containers (volumes preserved)
docker compose stop

# Stop AND remove containers + network (volumes preserved)
docker compose down

# Stop AND remove containers + network + volumes (DESTRUCTIVE — deletes hermes-data)
docker compose down -v
```

### 8.3 Restarting individual services

```bash
# Restart Hermes (e.g. after editing hermes-data/config.yaml)
docker compose restart hermes

# Restart the Python app (e.g. after editing app.py)
docker compose restart app

# Rebuild and restart the Python app after code changes
docker compose up -d --build app
```

### 8.4 Viewing logs

```bash
# All services
docker compose logs -f

# Single service
docker compose logs -f hermes
docker compose logs -f app

# Last N lines
docker compose logs --tail 50 hermes

# Hermes per-session log files (persisted on host)
tail -F hermes-data/logs/gateways/default/current
```

### 8.5 Checking status

```bash
# Container state + ports
docker compose ps

# Resource usage
docker stats figmagen-app hermes

# What model Ollama currently has in VRAM
ollama ps
```

### 8.6 Upgrading Hermes

```bash
docker compose pull hermes          # Pull the latest image
docker compose up -d hermes         # Recreate the container (config preserved)
```

---

## 9. Python Application — app.py Reference

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Liveness probe |
| `GET` | `/generate?prompt=<text>` | Generate text via Hermes |

### Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `HERMES_API_URL` | `http://localhost:8642` | Base URL of the Hermes API server |
| `HERMES_API_KEY` | `""` | Bearer token for the Hermes API |
| `PORT` | `8000` | Port the app listens on |

### Changing the default model in the app

`app.py` calls `call_hermes(prompt, model="gemma3")`. To change the model the app uses, edit line 23:

```python
# app.py  line 23
def call_hermes(prompt: str, model: str = "gemma4:e2b-hermes") -> str:
```

Or pass it per-call:
```python
reply = call_hermes(prompt, model="gemma4:e2b-hermes")
```

---

## 10. API Reference — Python App (port 8000)

Base URL: `http://localhost:8000`

---

### `GET /health`

Liveness probe. No authentication required.

**Response `200 OK`**
```json
{ "status": "ok" }
```

---

### `GET /generate`

Sends a prompt to Hermes and returns the generated text.

**Query parameters**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `prompt` | string | No | `"Describe a Figma component"` | The user prompt to send to the model |

**Example request**
```bash
curl "http://localhost:8000/generate?prompt=Design+a+Figma+button+with+hover+states"
```

**Response `200 OK`**
```json
{
  "response": "Here is a complete Figma button component specification..."
}
```

**Response `502 Bad Gateway`** — Hermes unreachable or returned an error
```json
{
  "error": "<urllib error message>"
}
```

**Response `404 Not Found`** — Unknown path
```json
{
  "error": "not found"
}
```

---

## 11. API Reference — Hermes Gateway (port 8642)

Base URL: `http://localhost:8642`  
Authentication: `Authorization: Bearer <HERMES_API_KEY>` (required on all `/v1/…` endpoints)

---

### `GET /health`

Returns the gateway health and version. No authentication required.

**Response `200 OK`**
```json
{
  "status": "ok",
  "platform": "hermes-agent",
  "version": "0.17.0"
}
```

---

### `GET /v1/models`

Lists all model identifiers accepted by the gateway.

**Response `200 OK`**
```json
{
  "object": "list",
  "data": [
    { "id": "hermes-agent", "object": "model", "owned_by": "hermes" }
  ]
}
```

> Hermes exposes a single logical model ID (`hermes-agent`) regardless of the underlying Ollama model. You may also pass the exact Ollama model name (e.g. `gemma4:e2b-hermes`) and Hermes will route to it.

---

### `POST /v1/chat/completions`

Runs an agentic conversation turn. Hermes may execute tool calls internally before producing the final response.

**Headers**

| Header | Value |
|--------|-------|
| `Content-Type` | `application/json` |
| `Authorization` | `Bearer <HERMES_API_KEY>` |

**Request body**

```json
{
  "model": "gemma4:e2b-hermes",
  "messages": [
    { "role": "system",    "content": "You are a Figma design assistant." },
    { "role": "user",      "content": "Design a reusable button component." }
  ],
  "stream": false,
  "max_tokens": 1024,
  "temperature": 0.7
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `model` | string | Yes | Ollama model name or `hermes-agent` |
| `messages` | array | Yes | Conversation history — `system`, `user`, `assistant` roles |
| `stream` | boolean | No (default `false`) | Stream tokens as SSE chunks |
| `max_tokens` | integer | No | Max output tokens (does not affect context window) |
| `temperature` | float | No | Sampling temperature (0–2) |
| `top_p` | float | No | Nucleus sampling (0–1) |

**Response `200 OK` (non-streaming)**

```json
{
  "id": "chatcmpl-abc123",
  "object": "chat.completion",
  "created": 1782036794,
  "model": "gemma4:e2b-hermes",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "Here is a reusable Figma button component specification..."
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 120,
    "completion_tokens": 512,
    "total_tokens": 632
  },
  "hermes": {
    "completed": true,
    "partial": false,
    "failed": false,
    "error": null,
    "error_code": null
  }
}
```

**Hermes-specific response headers**

| Header | Description |
|--------|-------------|
| `X-Hermes-Session-Id` | Unique session ID for this conversation |
| `X-Hermes-Completed` | `true` if the agent finished its task |
| `X-Hermes-Partial` | `true` if the response was truncated |
| `X-Hermes-Error` | Error message if the request failed |

**Response `200 OK` (streaming — `"stream": true`)**

Server-Sent Events, one JSON chunk per line:

```
data: {"id":"chatcmpl-abc123","object":"chat.completion.chunk","choices":[{"delta":{"content":"Here"},"finish_reason":null}]}

data: {"id":"chatcmpl-abc123","object":"chat.completion.chunk","choices":[{"delta":{"content":" is"},"finish_reason":null}]}

data: {"id":"chatcmpl-abc123","object":"chat.completion.chunk","choices":[{"delta":{},"finish_reason":"stop"}]}

data: [DONE]
```

**Multi-turn example**

```json
{
  "model": "gemma4:e2b-hermes",
  "messages": [
    { "role": "user",      "content": "What are Figma variants?" },
    { "role": "assistant", "content": "Figma variants allow you to bundle related component states..." },
    { "role": "user",      "content": "Show me a JSON schema for a button variant." }
  ],
  "stream": false
}
```

**Error responses**

| Status | Condition |
|--------|-----------|
| `401 Unauthorized` | Missing or wrong `Authorization` header |
| `500 Internal Server Error` | Agent error (e.g. model context too small) |

---

## 12. Postman Collection

See [`hermes-figmagen.postman_collection.json`](hermes-figmagen.postman_collection.json) — import it directly into Postman.

The collection includes a `HERMES_API_KEY` collection variable. Set it once under **Collection → Variables** and all requests will use it automatically.

---

## 13. Troubleshooting

### "Response remained truncated after 3 continuation attempts"

The model's `num_ctx` is too small to fit Hermes's tool definitions (~15 600 tokens).

**Fix:** Ensure `Modelfile.gemma4` has `PARAMETER num_ctx 65536` (or higher), recreate the model, and restart Hermes:
```bash
ollama create gemma4:e2b-hermes -f Modelfile.gemma4
docker compose restart hermes
```

---

### "Model X has a context window of Y tokens, which is below the minimum 64,000"

Hermes detected the model's architectural context as too small.

**Fix:** Add `context_length: 65536` and `ollama_num_ctx: 65536` to the `model:` section of `hermes-data/config.yaml`, then restart.

---

### "Ollama runtime context too small for Hermes tool use"

Ollama loaded the model with a smaller `num_ctx` than Hermes needs at runtime.

**Fix:** Same as above — bake `num_ctx` into the Modelfile so Ollama always loads with the correct context window.

---

### Container exits immediately

```bash
docker compose logs hermes
```

Common causes:
- Missing `hermes-data/.env` — run `docker compose run --rm hermes setup` first.
- Port 8642 or 9119 already in use — change the host-side port in `docker-compose.yml`.

---

### "Empty reply from server" from the Python app

The app timed out waiting for Hermes. The default timeout is 120 seconds. Either:

- The model is taking too long (see §6 for context length tuning).
- Hermes hasn't finished starting — check `docker compose logs hermes`.

---

### Ollama "timed out" on first request after model change

Loading a large KV cache (65 K tokens) takes longer on first load. Run a warm-up request directly on Ollama before sending traffic through Hermes:

```bash
curl -s http://localhost:11434/api/generate \
  -d '{"model":"gemma4:e2b-hermes","prompt":"hi","options":{"num_ctx":65536},"stream":false}'
```

---

### Permission errors on `hermes-data/`

```bash
chmod -R 755 hermes-data/
```

Or set the UID/GID in `docker-compose.yml`:
```yaml
environment:
  - HERMES_UID=1000
  - HERMES_GID=1000
```
