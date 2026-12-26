"""Dependency untuk melindungi endpoint."""
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlmodel import Session

from app.auth.security import decode_access_token
from app.db.models import User
from app.db.session import get_session

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme), session: Session = Depends(get_session)
) -> User:
    error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token tidak sah atau kedaluwarsa",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        user_id = decode_access_token(token)
    except jwt.InvalidTokenError:
        raise error

    user = session.get(User, user_id)
    if user is None:
        raise error
    return user


def ensure_owner(owner_id: str, user: User) -> None:
    """Cegah user mengakses data milik orang lain. 404 agar keberadaan data tidak bocor."""
    if owner_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Data tidak ditemukan")
