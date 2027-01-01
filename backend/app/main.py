import asyncio
import contextlib
import logging
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import delete, func, select, text

from . import alerts, live, mqtt
from .analytics import service
from .api import admin, stock
from .config import settings
from .db import SessionLocal, engine, init_db, session
from .models import Bin, Device, SeenMessage, Tenant, User
from .security import check_secret, hash_password, user_from_token

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("stocksense")


def first_admin():
    if not (settings.admin_email and settings.admin_password):
        return
    with session() as db:
        if db.scalar(select(func.count()).select_from(User)):
            return
        import re

        slug = re.sub(r"[^a-z0-9]+", "-", settings.company_name.lower()).strip("-")[:38] or "main"
        t = Tenant(slug=slug, name=settings.company_name)
        db.add(t)
        db.flush()
        db.add(User(tenant_id=t.id, email=settings.admin_email.lower(), name="Administrator", role="admin", password_hash=hash_password(settings.admin_password)))
        log.info("created the first administrator")


def check_nodes():
    """Nodes that went silent, and stock that is about to expire."""
    now = datetime.now(timezone.utc)
    with session() as db:
        for d in db.scalars(select(Device).where(Device.online)):
            limit = max(settings.offline_after_s, 3 * d.interval_s)
            if d.last_seen and now - d.last_seen > timedelta(seconds=limit) and mqtt.stats["connected"]:
                d.online = False
                alerts.raise_alert(db, "DEVICE_OFFLINE", d, None, now)
        for b in db.scalars(select(Bin).where(Bin.expiry_date.is_not(None), Bin.expiry_date <= date.today() + timedelta(days=30), Bin.qty > 0)):
            gone = b.expiry_date < date.today()
            if gone:
                alerts.close_alerts(db, ("EXPIRY_SOON",), bin_id=b.id)
            alerts.raise_alert(db, "EXPIRED" if gone else "EXPIRY_SOON", None, b, now, date=b.expiry_date.isoformat())
        for b in db.scalars(select(Bin).where((Bin.expiry_date.is_(None)) | (Bin.expiry_date > date.today() + timedelta(days=30)))):
            alerts.close_alerts(db, ("EXPIRED", "EXPIRY_SOON"), bin_id=b.id)
        db.execute(delete(SeenMessage).where(SeenMessage.time < now - timedelta(days=60)))
        db.commit()
        alerts.after_commit(db)


async def every(seconds: int, fn, first_delay=5):
    await asyncio.sleep(first_delay)
    while True:
        try:
            await asyncio.to_thread(fn)
        except Exception:
            log.exception("%s failed", fn.__name__)
        await asyncio.sleep(seconds)


@contextlib.asynccontextmanager
async def lifespan(_app):
    check_secret()
    await asyncio.to_thread(init_db)
    await asyncio.to_thread(first_admin)
    live.attach(asyncio.get_running_loop())
    alerts.start_worker()
    if settings.mqtt_enabled:
        mqtt.start()
    jobs = [asyncio.create_task(every(20, check_nodes)), asyncio.create_task(every(settings.forecast_every_s, service.compute_all, 10))]
    yield
    for j in jobs:
        j.cancel()
    if settings.mqtt_enabled:
        mqtt.stop()
    alerts.stop_worker()


app = FastAPI(title="StockSense API", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1024)
if settings.cors_origins:
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","), allow_methods=["*"], allow_headers=["Authorization", "Content-Type"])


@app.middleware("http")
async def headers(req, call_next):
    r = await call_next(req)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "no-referrer"
    if not req.url.path.startswith("/api/docs"):
        r.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' ws: wss:; frame-ancestors 'none'"
    return r


api = APIRouter(prefix="/api/v1")
api.include_router(stock.r)
api.include_router(admin.r)


@api.get("/health")
def health():
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        db = True
    except Exception:
        db = False
    ok = db and (mqtt.stats["connected"] or not settings.mqtt_enabled)
    return JSONResponse({"ok": ok, "database": db, "broker": mqtt.stats["connected"], "messages": {k: mqtt.stats[k] for k in ("received", "stored", "rejected")}}, 200 if ok else 503)


@api.websocket("/live")
async def websocket(ws: WebSocket):
    """The token travels in the first message, so it never shows up in a proxy's access log."""
    await ws.accept()
    try:
        token = await asyncio.wait_for(ws.receive_text(), 10)

        def who():
            with SessionLocal() as db:
                u = user_from_token(token, db)
                return u.tenant_id if u else None

        tenant = await asyncio.to_thread(who)
        if tenant is None:
            await ws.close(4401)
            return
        live.join(ws, tenant)
        await ws.send_text('{"kind":"ready"}')
        while True:
            await ws.receive_text()
    except (WebSocketDisconnect, asyncio.TimeoutError, RuntimeError):
        pass
    finally:
        live.leave(ws)


app.include_router(api)

if settings.web_dir:
    root = Path(settings.web_dir).resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def web(path: str):
        f = (root / path).resolve()
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, 404)
        if f.is_file() and root in f.parents:
            return FileResponse(f, headers={"Cache-Control": "public, max-age=31536000, immutable"} if "/assets/" in f.as_posix() else {})
        return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})
