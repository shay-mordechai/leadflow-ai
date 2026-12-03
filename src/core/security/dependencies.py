# src/security/dependencies.py
import jwt  # New import
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import PyJWTError  # New import
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.database.models import User
from src.core.database.session import get_db, set_current_tenant_context
from src.core.security.token_revocation import ensure_token_not_revoked

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def get_token(request: Request, token: str = Depends(oauth2_scheme)) -> str:
    # Check header first (via OAuth2PasswordBearer)
    if token:
        return token

    # Fallback to HttpOnly cookie
    cookie_token = request.cookies.get("access_token")
    if cookie_token:
        if cookie_token.startswith("Bearer "):
            return cookie_token.split(" ")[1]
        return cookie_token

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    token: str = Depends(get_token),
    db: Session = Depends(get_db),
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        if (
            not isinstance(payload.get("jti"), str)
            or not payload["jti"]
            or not isinstance(payload.get("token_version"), int)
            or payload["token_version"] < 0
            or not isinstance(payload.get("exp"), int)
        ):
            raise credentials_exception
        await ensure_token_not_revoked(token)
        # Support both 'email' and 'sub' claims for flexibility
        email: str = payload.get("email") or payload.get("sub")
        if email is None:
            raise credentials_exception
    except PyJWTError:
        raise credentials_exception

    user = db.query(User).filter(User.email == email).first()
    if user is None or payload["token_version"] != (user.token_version or 0):
        raise credentials_exception
    set_current_tenant_context(str(user.id))
    return user
