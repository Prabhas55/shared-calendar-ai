"""Bearer-token auth. API_KEYS='keyA=User A;keyB=User B;keyFE=*'
A key mapped to '*' (the frontend server) must send X-Acting-User."""
import hmac
from typing import Optional

from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import pairs

bearer = HTTPBearer(auto_error=False)  # makes the Authorize button appear in /docs


def get_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
    x_acting_user: Optional[str] = Header(None),
) -> str:
    if creds is None:
        raise HTTPException(401, "Missing bearer token")
    token = creds.credentials.strip()
    for key, name in pairs("API_KEYS").items():
        if hmac.compare_digest(key, token):
            if name == "*":
                if not x_acting_user:
                    raise HTTPException(400, "X-Acting-User header required")
                return x_acting_user
            return name
    raise HTTPException(401, "Invalid API key")

