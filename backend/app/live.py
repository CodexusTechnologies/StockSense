"""Pushes changes to open dashboards over WebSocket."""
import asyncio
import json

from fastapi import WebSocket

_loop: asyncio.AbstractEventLoop | None = None
_clients: dict[WebSocket, int] = {}


def attach(loop):
    global _loop
    _loop = loop


def join(ws: WebSocket, tenant_id: int):
    _clients[ws] = tenant_id


def leave(ws: WebSocket):
    _clients.pop(ws, None)


async def _send(tenant_id: int, text: str):
    async def one(ws):
        try:
            await asyncio.wait_for(ws.send_text(text), 3)
        except Exception:
            leave(ws)

    await asyncio.gather(*(one(w) for w, t in list(_clients.items()) if t == tenant_id))


def publish(tenant_id: int, kind: str, **data):
    """Safe to call from any thread."""
    if _loop and not _loop.is_closed() and _clients:
        asyncio.run_coroutine_threadsafe(_send(tenant_id, json.dumps({"kind": kind, **data}, default=str)), _loop)
