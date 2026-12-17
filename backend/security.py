import os
import secrets
import time
from collections import defaultdict, deque
from datetime import UTC, datetime

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .db import Session, hosted
from .schema_v1 import Audit, Role, User

demo = os.getenv("DEMO", "false" if hosted else "true").lower() == "true"
secret = os.getenv("JWT_SECRET") or secrets.token_hex(32)
password = os.getenv("ADMIN_PASSWORD") or "local-demo"
if (hosted or not demo) and (
    len(os.getenv("JWT_SECRET", "")) < 32 or len(password) < 12
):
    raise RuntimeError("Configure production secrets")
hasher = PasswordHasher()
roles = ["Viewer", "Analyst", "Admin"]
attempts: dict[str, deque] = defaultdict(deque)


class Login(BaseModel):
    username: str = Field(pattern=r"^[\w.-]{1,48}$")
    password: str = Field(min_length=8, max_length=128)


def audit(actor, action, resource):
    with Session.begin() as db:
        db.add(
            Audit(actor=actor, action=action, resource=resource, ts=datetime.now(UTC))
        )


def bootstrap():
    with Session.begin() as db:
        for role in roles:
            db.merge(Role(id=role))
        db.flush()
        admin = db.get(User, "admin")
        if admin and (hosted or not demo):
            try:
                hasher.verify(admin.password, "local-demo")
            except VerifyMismatchError:
                pass
            else:
                raise RuntimeError("Use a fresh database for non-demo deployments")
        if not admin:
            db.add(User(id="admin", password=hasher.hash(password), role="Admin"))


def verify(token, kind="access"):
    try:
        claims = jwt.decode(token or "", secret, algorithms=["HS256"])
        with Session() as db:
            u = db.get(User, claims["sub"])
            if u and claims["kind"] == kind and u.epoch == claims["epoch"]:
                return u
    except jwt.InvalidTokenError:
        pass
    raise HTTPException(401, "Sign in required")


def current(request: Request):
    return verify(request.cookies.get("access"))


def require(role):
    def guard(u=Depends(current)):
        if roles.index(u.role) < roles.index(role):
            raise HTTPException(403, "Access denied")
        return u

    return Depends(guard)


def issue(response, u):
    for kind, ttl in [("access", 900), ("refresh", 28800)]:
        token = jwt.encode(
            dict(sub=u.id, kind=kind, epoch=u.epoch, exp=time.time() + ttl),
            secret,
            algorithm="HS256",
        )
        response.set_cookie(
            kind,
            token,
            max_age=ttl,
            httponly=True,
            secure=hosted or not demo,
            samesite="strict",
            path="/v1",
        )
    return dict(name=u.id, role=u.role, demo=demo)


def login(body: Login, request: Request, response: Response):
    q = attempts[request.client.host if request.client else "local"]
    while q and time.time() - q[0] > 60:
        q.popleft()
    if len(q) >= 12:
        raise HTTPException(429, "Try again in one minute")
    q.append(time.time())
    with Session() as db:
        u = db.get(User, body.username)
        try:
            if u and hasher.verify(u.password, body.password):
                audit(u.id, "login", "session")
                return issue(response, u)
        except VerifyMismatchError:
            pass
    audit(body.username, "denied", "session")
    raise HTTPException(401, "Invalid credentials")
