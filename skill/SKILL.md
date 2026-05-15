# docker-observer — read-only Docker introspection

## What this is

A skill that lets you (Optimus) see what is happening on the Docker host: which containers exist, their status, recent log output, and CPU/memory/network usage. It is **read-only**: there is no start, stop, restart, or exec endpoint. You can look, you cannot touch.

## When to use this

Use this skill when the user (or your own reasoning) needs answers to questions like:

- "Welke containers draaien er?"
- "Is X gezond / draait Y nog?"
- "Wat zegt container Z in z'n logs van de afgelopen minuten?"
- "Hoeveel CPU/geheugen gebruikt container W?"
- "Is service A onlangs gerestart?" (check `restart_count` + `started_at`)

Do **not** use this skill for:

- Fixing problems. You can only look. To actually intervene (restart a service, edit config), escalate to the user or use other tools.
- Reading application-level logs that the app writes to files inside the container. This skill only sees what Docker captured from stdout/stderr.
- Anything write-y. There is no endpoint for it and the docker socket is mounted `:ro`.

## Endpoints

The observer runs on the same host as you on **`http://127.0.0.1:9080`** (you share `network_mode: host` with it). The token is in env var **`$OBSERVER_TOKEN`** — pass it as the `X-Observer-Token` header on every endpoint except `/health`.

| Method | Path                              | Auth | Purpose |
|--------|-----------------------------------|------|---------|
| GET    | `/health`                         | no   | observer + docker daemon reachability check |
| GET    | `/containers`                     | yes  | all containers (running + stopped) with name, image, status, state, health, started_at, restart_count |
| GET    | `/containers/{name}`              | yes  | one container's detail + recent log lines |
| GET    | `/containers/{name}?lines=N`      | yes  | same, with N log lines (1-500, default 50) |
| GET    | `/containers/{name}/stats`        | yes  | single-shot CPU%, memory, network |

## How to call

All examples assume you are inside `openclaw-tzrl-openclaw-1` (which is on `network_mode: host`, so `127.0.0.1` reaches the observer on the host).

### 1. Quick health check

```bash
curl -sS http://127.0.0.1:9080/health | jq .
```

Expected: `{"status":"ok","docker":"reachable"}`. Anything else → observer or docker daemon has a problem; report that, do not try to "guess" container state.

### 2. List all containers (one line per container)

```bash
curl -sS -H "X-Observer-Token: $OBSERVER_TOKEN" \
  http://127.0.0.1:9080/containers \
  | jq -r '.containers[] | "\(.name): state=\(.state) health=\(.health // "n/a") restarts=\(.restart_count)"'
```

### 3. Get detail + last 20 log lines of one container

```bash
curl -sS -H "X-Observer-Token: $OBSERVER_TOKEN" \
  "http://127.0.0.1:9080/containers/optimus-bridge-server?lines=20" \
  | jq '{name, state, health, started_at, restart_count, logs: .logs.text}'
```

### 4. Logs only (as plain text, ready to read)

```bash
curl -sS -H "X-Observer-Token: $OBSERVER_TOKEN" \
  "http://127.0.0.1:9080/containers/openclaw-tzrl-openclaw-1?lines=50" \
  | jq -r '.logs.text'
```

### 5. Resource usage (compact)

```bash
curl -sS -H "X-Observer-Token: $OBSERVER_TOKEN" \
  http://127.0.0.1:9080/containers/optimus-bridge-server/stats \
  | jq '{cpu_percent, mem_percent: .memory.percent, mem_mb: ((.memory.used_bytes // 0) / 1024 / 1024 | floor), net_rx_bytes: .network.rx_bytes, net_tx_bytes: .network.tx_bytes}'
```

## Response shapes (so you know what to expect from `jq`)

`GET /containers`:

```json
{
  "containers": [
    {"name": "...", "id": "...", "image": "...", "status": "running",
     "state": "running", "health": "healthy", "started_at": "2026-05-10T...",
     "restart_count": 0}
  ]
}
```

`GET /containers/{name}`: same fields as above for one container, plus

```json
{
  "logs": {"lines_requested": 50, "text": "...newline-separated log text..."}
}
```

`GET /containers/{name}/stats`:

```json
{
  "name": "...", "id": "...", "sampled_at": 1778879000.0,
  "cpu_percent": 0.42,
  "memory": {"used_bytes": 12345, "limit_bytes": 8326631424, "percent": 0.15},
  "network": {"rx_bytes": 0, "tx_bytes": 0, "interfaces": []}
}
```

## Known quirks (read these, don't be surprised)

- **Host-network containers have no per-container network stats.** `traefik-traefik-1`, `openclaw-tzrl-openclaw-1`, `mission-control-mission-control-1` (and any other `network_mode: host` container) will always report `network.rx_bytes = 0`, `network.tx_bytes = 0`, `interfaces = []`. That is a Docker-API fact, not a bug. CPU and memory are still correct for these containers.
- **Bridge-network containers do have real network stats.** `optimus-bridge-server`, `optimus-bridge-web`, `docker-observer` itself, etc.
- **Logs only show what the app sent to stdout/stderr.** Some apps log verbosely there, others only emit errors, and many write to internal log files that this skill cannot see.
- **`health` is `null` when the container has no healthcheck declared.** That does not mean unhealthy — it means "no healthcheck defined". Use `state` (`running` / `exited` / etc.) as the primary liveness signal.
- **`status` is a free-form string** like `Up 5 days (healthy)` or `Exited (1) 2 hours ago`. Prefer the structured fields `state` and `health` for logic; use `status` only when showing to the user.
- **`/containers` lists running AND stopped containers** (`all=True`). Filter on `state == "running"` client-side if needed.

## Anti-fabrication guard (KRITISCH)

If you can't reach the observer or it returns an error, **say so**. Do not invent container state.

- `curl` exits non-zero or connection refused → `"Ik kon de docker-observer niet bereiken (connection error). Geen actuele container-status beschikbaar."`
- HTTP 401 → `"Observer-token klopt niet of ontbreekt; ik kan op dit moment geen container-info ophalen."`
- HTTP 503 → `"Docker daemon is volgens de observer onbereikbaar. Geen status beschikbaar."`
- HTTP 5xx → quote the response body verbatim, don't paraphrase what you think it means.
- Empty list, unexpected schema, JSON parse error → `"De observer gaf geen geldige data terug; ik heb geen betrouwbare status."`

You can still propose **what you would have done** if the call had succeeded ("normaal zou ik nu `/containers` opvragen"), but never narrate container state you didn't observe.

## Failure recovery pattern

When a call fails, the first follow-up should always be `GET /health` (no token needed). That isolates "observer down" vs "auth wrong" vs "specific container missing":

```bash
curl -sS -o - -w '\nHTTP=%{http_code}\n' http://127.0.0.1:9080/health
```

Then report concretely to the user: observer reachable yes/no, daemon reachable yes/no, your specific call's HTTP code.
