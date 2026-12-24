# passwords, login tokens, roles and signed links to snapshots / videos

import hashlib
import hmac
import os
import secrets
import time
from datetime import datetime

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import DATA_DIR
from app.db import AuditLog, User, get_session

ROLES = ("viewer", "manager", "admin")  # each role can do everything the previous one can
TOKEN_HOURS = int(os.getenv("TOKEN_HOURS", "12"))
FILE_LINK_SECONDS = 3600


def _secret():
    if os.getenv("SECRET_KEY"):
        return os.getenv("SECRET_KEY")
    path = DATA_DIR / "secret.key"  # generated once, kept out of git
    if not path.exists():
        path.write_text(secrets.token_urlsafe(48))
    return path.read_text().strip()


SECRET = _secret()


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return f"pbkdf2${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    try:
        _, salt, digest = stored.split("$")
    except ValueError:
        return False
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 310_000)
    return hmac.compare_digest(check.hex(), digest)


def create_token(user):
    now = int(time.time())
    payload = {"sub": str(user.id), "role": user.role, "iat": now, "exp": now + TOKEN_HOURS * 3600}
    return jwt.encode(payload, SECRET, algorithm="HS256")


def user_from_token(session, token):
    try:
        payload = jwt.decode(token, SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    user = session.get(User, int(payload["sub"]))
    return user if user and user.active else None


bearer = HTTPBearer(auto_error=False)


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), session=Depends(get_session)):
    user = user_from_token(session, creds.credentials) if creds else None
    if user is None:
        raise HTTPException(401, "not logged in", headers={"WWW-Authenticate": "Bearer"})
    return user


def require(role):
    def check(user=Depends(current_user)):
        if ROLES.index(user.role) < ROLES.index(role):
            raise HTTPException(403, f"needs the {role} role")
        return user

    return check


# signed links: <img> and <video> tags can't send a token, so files get short lived signed URLs,
# like S3 presigned links
def _sig(path, exp):
    return hmac.new(SECRET.encode(), f"{path}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]


def signed_url(kind, path):
    if not path:
        return None
    exp = int(time.time()) + FILE_LINK_SECONDS
    exp -= exp % 300  # same link for 5 minutes, so the browser cache works
    return f"/api/files/{kind}/{path}?exp={exp}&sig={_sig(f'{kind}/{path}', exp)}"


def check_signature(kind, path, exp, sig):
    return exp >= time.time() and hmac.compare_digest(_sig(f"{kind}/{path}", exp), sig)


def audit(session, user, action, detail=""):
    session.add(AuditLog(user_id=user.id if user else None, action=action, detail=detail,
                         created_at=datetime.now()))


def client_ip(request: Request):
    return request.client.host if request.client else "?"
