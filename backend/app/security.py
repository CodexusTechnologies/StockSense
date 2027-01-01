import base64
import hashlib
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import Prehashed
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import AuditLog, User

_ph = PasswordHasher()
_DUMMY = _ph.hash("nobody")
RANK = {"viewer": 0, "manager": 1, "admin": 2}


def check_secret():
    if len(settings.jwt_secret) < 32:
        raise RuntimeError("Set SS_JWT_SECRET to a random value of at least 32 characters")


def hash_password(p: str) -> str:
    return _ph.hash(p)


def verify_password(h: str | None, p: str) -> bool:
    try:
        return _ph.verify(h or _DUMMY, p) and h is not None  # same time for unknown users
    except (Argon2Error, InvalidHashError):
        return False


def make_token(u: User) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=settings.token_hours)
    return jwt.encode({"sub": str(u.id), "v": u.token_version, "exp": exp}, settings.jwt_secret, "HS256")


def user_from_token(token: str, db: Session) -> User | None:
    try:
        c = jwt.decode(token, settings.jwt_secret, ["HS256"], options={"require": ["exp", "sub"]})
        u = db.get(User, int(c["sub"]))
    except (jwt.PyJWTError, ValueError):
        return None
    return u if u and u.active and u.token_version == c.get("v") else None


_bearer = HTTPBearer(auto_error=False)


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)) -> User:
    u = user_from_token(cred.credentials, db) if cred else None
    if not u:
        raise HTTPException(401, "Sign in again")
    return u


def need(role: str):
    def dep(u: User = Depends(current_user)) -> User:
        if RANK[u.role] < RANK[role]:
            raise HTTPException(403, f"This needs the {role} role")
        return u

    return dep


class Limiter:
    """Sliding-window limit kept in memory: enough for a single API process."""

    def __init__(self, limit: int, window_s: int):
        self.limit, self.window, self.hits = limit, window_s, defaultdict(deque)

    def refund(self, key: str):
        """Take back the latest hit: the attempt turned out to be genuine."""
        if self.hits.get(key):
            self.hits[key].pop()

    def hit(self, key: str):
        t, q = time.monotonic(), self.hits[key]
        while q and t - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            raise HTTPException(429, "Too many attempts. Wait a few minutes and try again")
        q.append(t)
        if len(self.hits) > 10000:
            self.hits.clear()

    def clear(self, key: str):
        self.hits.pop(key, None)


def audit(db: Session, u: User, action: str, detail: str = ""):
    db.add(AuditLog(tenant_id=u.tenant_id, user=u.name, action=action, detail=detail[:300]))


_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I/L


def new_claim() -> str:
    c = "".join(secrets.choice(_ALPHABET) for _ in range(12))
    return f"{c[:4]}-{c[4:8]}-{c[8:]}"


def claim_hash(code: str) -> str:
    return hashlib.sha256(code.strip().upper().encode()).hexdigest()


def _ota_key():
    f = settings.data_dir / "ota_key.pem"
    if not f.exists():
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        k = ec.generate_private_key(ec.SECP256R1())
        f.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        f.chmod(0o600)
    return serialization.load_pem_private_key(f.read_bytes(), None)


def ota_public_key() -> str:
    return _ota_key().public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def sign_image(data: bytes) -> tuple[str, str]:
    d = hashlib.sha256(data).digest()
    return d.hex(), base64.b64encode(_ota_key().sign(d, ec.ECDSA(Prehashed(hashes.SHA256())))).decode()
