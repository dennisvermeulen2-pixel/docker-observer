# docker-observer

Read-only Docker introspection API. Lets Optimus (in `openclaw-tzrl-openclaw-1`) inspect container state without giving any control over Docker.

## Security model

- Docker socket mounted **read-only** (`:ro`).
- API exposes **only GET endpoints** — no exec / start / stop / restart.
- Bound to host loopback only (`127.0.0.1:9080`) — never on a public Traefik route.
- Bearer token required on every endpoint except `/health` (`X-Observer-Token` header).
- Container runs as non-root (UID 1000), `read_only` rootfs, `cap_drop: ALL`, `no-new-privileges`.

## Endpoints

| Method | Path                              | Auth | Notes |
|--------|-----------------------------------|------|-------|
| GET    | `/health`                         | no   | observer + docker daemon reachability |
| GET    | `/containers`                     | yes  | list of name, image, status, state, started_at |
| GET    | `/containers/{name}`              | yes  | detail + last N log lines (`?lines=1..500`, default 50) |
| GET    | `/containers/{name}/stats`        | yes  | single-shot CPU%, mem, net rx/tx |

## Run

Token is generated once and stored in `.env` (chmod 600). To rotate:

```bash
TOKEN=$(openssl rand -hex 32)
sed -i "s|^OBSERVER_TOKEN=.*|OBSERVER_TOKEN=$TOKEN|" .env
docker compose up -d --force-recreate
```

Start / stop:

```bash
docker compose up -d --build
docker compose logs -f
docker compose down
```

## Smoke test

```bash
TOKEN=$(grep '^OBSERVER_TOKEN=' .env | cut -d= -f2)
curl -sS http://127.0.0.1:9080/health | jq .
curl -sS -H "X-Observer-Token: $TOKEN" http://127.0.0.1:9080/containers | jq .
curl -sS -H "X-Observer-Token: $TOKEN" "http://127.0.0.1:9080/containers/traefik-traefik-1?lines=20" | jq .
curl -sS -H "X-Observer-Token: $TOKEN" http://127.0.0.1:9080/containers/traefik-traefik-1/stats | jq .
```

## Optimus integration

The canonical SKILL.md lives in this repo at `skill/SKILL.md`. The runtime copy lives at `/docker/openclaw-tzrl/data/.openclaw/skills/docker-observer/SKILL.md` (the openclaw `data` volume is bind-mounted into the openclaw container; symlinks outside `/docker/openclaw-tzrl/data` would not resolve from within the container, so we copy).

To redeploy after editing `skill/SKILL.md`:

```bash
sudo ./deploy-skill.sh
sudo docker compose -f /docker/openclaw-tzrl/docker-compose.yml up -d openclaw
```

The token is passed into the openclaw container as the `OBSERVER_TOKEN` env var (configured in `/docker/openclaw-tzrl/docker-compose.yml`). See `NEXT-STEPS.md` for the wiring procedure.
