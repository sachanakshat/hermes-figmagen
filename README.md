# hermes-figmagen

A sample Python application that uses **[Hermes Agent](https://hermes-agent.nousresearch.com)** as a Docker sidecar, powered by a local **[Ollama](https://ollama.com)** model (`gemma4:e2b`).

```
HTTP client → Python app (:8000) → Hermes sidecar (:8642) → Ollama on host (:11434)
```

---

## Requirements

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (macOS / Windows / Linux)
- [Ollama](https://ollama.com) — running on the host machine

---

## Quick Start

### 1. Pull the model and create the Hermes variant

Hermes ships ~24 built-in tools whose schemas consume ~15 600 tokens per request.  
The default Ollama context window (4 096 tokens) is too small — a 65 536-token variant is required.

```bash
ollama pull gemma4:e2b
ollama create gemma4:e2b-hermes -f Modelfile.gemma4
```

### 2. Configure secrets

```bash
cp .env.example .env
# Paste the output of the next command as HERMES_API_KEY in .env
openssl rand -hex 32
```

### 3. Run the Hermes setup wizard (first time only)

```bash
docker compose run --rm hermes setup
```

### 4. Start the stack

```bash
docker compose up -d --build
```

| Service | URL | Description |
|---------|-----|-------------|
| Python app | http://localhost:8000 | Your application |
| Hermes API | http://localhost:8642 | OpenAI-compatible gateway |
| Hermes Dashboard | http://localhost:9119 | Web UI (enable with `HERMES_DASHBOARD=1`) |

### 5. Test

```bash
# App health
curl http://localhost:8000/health

# Generate via the Python app
curl "http://localhost:8000/generate?prompt=Design+a+Figma+button+component"

# Call Hermes directly (replace KEY with value from .env)
curl http://localhost:8642/v1/chat/completions \
  -H "Authorization: Bearer $HERMES_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"gemma4:e2b-hermes","messages":[{"role":"user","content":"Hello"}],"stream":false}'
```

---

## Project Structure

```
hermes-figmagen/
├── app.py                  # Python HTTP server (GET /health, GET /generate)
├── Dockerfile              # Builds the figmagen-app image
├── requirements.txt
├── docker-compose.yml      # app + hermes sidecar on a shared bridge network
├── .env.example            # Copy → .env and set HERMES_API_KEY
├── Modelfile.gemma4        # gemma4:e2b-hermes — 65 536-token context window
├── Modelfile.qwen3         # qwen3:8b-hermes   — 8 192-token context window
└── hermes-data/            # Mounted into /opt/data in the Hermes container
    └── config.yaml         # Hermes model, agent, and tool configuration
```

---

## Configuration

### Changing the model

Edit [`hermes-data/config.yaml`](hermes-data/config.yaml):

```yaml
model:
  model: gemma4:e2b-hermes          # any name from `ollama list`
  base_url: http://host.docker.internal:11434/v1
  context_length: 65536
  ollama_num_ctx: 65536
```

Then restart: `docker compose restart hermes`

### Changing the context window

1. Edit `Modelfile.gemma4` — change `PARAMETER num_ctx <value>`
2. Recreate the model: `ollama create gemma4:e2b-hermes -f Modelfile.gemma4`
3. Update `context_length` and `ollama_num_ctx` in `hermes-data/config.yaml` to match
4. Restart: `docker compose restart hermes`

**Recommended minimum: `65536`** — smaller values cause Hermes tool definitions to overflow the context.

### Using a different Ollama model

```bash
# Example: switch to qwen3:8b
ollama pull qwen3:8b
ollama create qwen3:8b-hermes -f Modelfile.qwen3   # 8K ctx variant
```

Then update `hermes-data/config.yaml`:
```yaml
model:
  model: qwen3:8b-hermes
  context_length: 8192
  ollama_num_ctx: 8192
```

---

## Docker Compose Lifecycle

```bash
# Start all services (build app image on first run)
docker compose up -d --build

# Stop (preserve data)
docker compose stop

# Stop and remove containers
docker compose down

# Restart Hermes after config changes
docker compose restart hermes

# Rebuild and restart the Python app after code changes
docker compose up -d --build app

# View logs
docker compose logs -f
docker compose logs -f hermes
```

---

## API Reference

### Python App — `http://localhost:8000`

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Liveness probe |
| `GET` | `/generate?prompt=<text>` | Generate text via Hermes + Ollama |

### Hermes Gateway — `http://localhost:8642`

All `/v1/*` endpoints require `Authorization: Bearer <HERMES_API_KEY>`.

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Gateway health + version (no auth) |
| `GET` | `/v1/models` | List available model IDs |
| `POST` | `/v1/chat/completions` | OpenAI-compatible chat — streaming and non-streaming |

See [DOCS.md](DOCS.md) for the full API reference and [hermes-figmagen.postman_collection.json](hermes-figmagen.postman_collection.json) for a ready-to-import Postman collection.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `Response remained truncated after 3 continuation attempts` | `num_ctx` too small (Ollama default is 4 096) | Rebuild model with `PARAMETER num_ctx 65536` in Modelfile |
| `Model X has a context window below the minimum 64,000` | Hermes architecture check failed | Add `context_length: 65536` to `hermes-data/config.yaml` |
| `Ollama runtime context too small` | Model loaded at 4 K despite Modelfile | Recreate the Ollama model and restart Hermes |
| Container exits immediately | Missing `hermes-data/.env` | Re-run `docker compose run --rm hermes setup` |
| `Empty reply from server` from app | Hermes timeout (120 s) | Check `docker compose logs hermes`; warm up the model first |

Full troubleshooting guide: [DOCS.md § 13](DOCS.md#13-troubleshooting)

---

## Further Reading

- [Hermes Agent Docs](https://hermes-agent.nousresearch.com/docs/user-guide/docker)
- [Ollama Model Library](https://ollama.com/library)
- [Full project documentation](DOCS.md)
- [Postman collection](hermes-figmagen.postman_collection.json)
