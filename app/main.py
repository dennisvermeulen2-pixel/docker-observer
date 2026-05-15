from __future__ import annotations

import time
from typing import Any

import docker
from docker.errors import APIError, NotFound
from fastapi import Depends, FastAPI, HTTPException, Query, status

from app.auth import require_token

app = FastAPI(
    title="docker-observer",
    description="Read-only Docker introspection API for Optimus.",
    version="0.1.0",
)

_client = docker.from_env()


def _container_summary(c: Any) -> dict[str, Any]:
    attrs = c.attrs
    state = attrs.get("State", {}) or {}
    cfg = attrs.get("Config", {}) or {}
    started_at = state.get("StartedAt") or ""
    return {
        "name": c.name,
        "id": c.short_id,
        "image": (cfg.get("Image") or ""),
        "status": c.status,
        "state": state.get("Status"),
        "health": (state.get("Health") or {}).get("Status"),
        "started_at": started_at,
        "restart_count": attrs.get("RestartCount", 0),
    }


def _get(name: str):
    try:
        return _client.containers.get(name)
    except NotFound:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"container {name!r} not found",
        )
    except APIError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"docker API error: {e}",
        )


@app.get("/health")
def health() -> dict[str, Any]:
    try:
        _client.ping()
        return {"status": "ok", "docker": "reachable"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"docker unreachable: {e}",
        )


@app.get("/containers", dependencies=[Depends(require_token)])
def list_containers() -> dict[str, Any]:
    containers = _client.containers.list(all=True)
    return {"containers": [_container_summary(c) for c in containers]}


@app.get("/containers/{name}", dependencies=[Depends(require_token)])
def container_detail(
    name: str,
    lines: int = Query(default=50, ge=1, le=500),
) -> dict[str, Any]:
    c = _get(name)
    try:
        raw = c.logs(tail=lines, timestamps=True, stdout=True, stderr=True)
        log_text = raw.decode("utf-8", errors="replace")
    except APIError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"docker logs error: {e}",
        )
    summary = _container_summary(c)
    summary["logs"] = {
        "lines_requested": lines,
        "text": log_text,
    }
    return summary


def _cpu_percent(s: dict[str, Any]) -> float | None:
    try:
        cpu = s["cpu_stats"]
        pre = s["precpu_stats"]
        cpu_delta = cpu["cpu_usage"]["total_usage"] - pre["cpu_usage"]["total_usage"]
        sys_delta = cpu["system_cpu_usage"] - pre["system_cpu_usage"]
        online = cpu.get("online_cpus") or len(cpu["cpu_usage"].get("percpu_usage") or []) or 1
        if cpu_delta > 0 and sys_delta > 0:
            return round((cpu_delta / sys_delta) * online * 100.0, 2)
        return 0.0
    except (KeyError, TypeError, ZeroDivisionError):
        return None


def _mem(s: dict[str, Any]) -> dict[str, Any]:
    mem = s.get("memory_stats", {}) or {}
    usage = mem.get("usage")
    limit = mem.get("limit")
    cache = (mem.get("stats") or {}).get("cache", 0) or 0
    used = (usage - cache) if (usage is not None) else None
    pct = round(used / limit * 100.0, 2) if (used is not None and limit) else None
    return {
        "used_bytes": used,
        "limit_bytes": limit,
        "percent": pct,
    }


def _net(s: dict[str, Any]) -> dict[str, Any]:
    nets = s.get("networks") or {}
    rx = sum(int(n.get("rx_bytes", 0) or 0) for n in nets.values())
    tx = sum(int(n.get("tx_bytes", 0) or 0) for n in nets.values())
    return {"rx_bytes": rx, "tx_bytes": tx, "interfaces": list(nets.keys())}


@app.get("/containers/{name}/stats", dependencies=[Depends(require_token)])
def container_stats(name: str) -> dict[str, Any]:
    c = _get(name)
    try:
        s = c.stats(stream=False)
    except APIError as e:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"docker stats error: {e}",
        )
    return {
        "name": c.name,
        "id": c.short_id,
        "sampled_at": time.time(),
        "cpu_percent": _cpu_percent(s),
        "memory": _mem(s),
        "network": _net(s),
    }
