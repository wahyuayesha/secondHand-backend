"""Endpoint /auth: register, login, refresh, logout, dan profil."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select, update

from app.auth.dependencies import get_current_user
from app.auth.schemas import ProfileUpdate, RefreshRequest, RegisterRequest, TokenResponse, UserPublic
from app.auth.security import (
    DUMMY_HASH,
    REFRESH_EXPIRE_DAYS,
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from app.db.models import RefreshToken, User
from app.db.session import get_session

router = APIRouter(prefix="/auth", tags=["auth"])


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def issue_tokens(user_id: str, session: Session) -> TokenResponse:
    refresh = new_refresh_token()
    session.add(
        RefreshToken(
            user_id=user_id,
            token_hash=hash_refresh_token(refresh),
            expires_at=utc_now() + timedelta(days=REFRESH_EXPIRE_DAYS),
        )
    )
    session.commit()
    return TokenResponse(access_token=create_access_token(user_id), refresh_token=refresh)


def revoke(token: str, session: Session) -> bool:
    """Mencabut token yang masih aktif. Satu UPDATE, jadi token hanya bisa dipakai sekali."""
    result = session.exec(
        update(RefreshToken)
        .where(
            RefreshToken.token_hash == hash_refresh_token(token),
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > utc_now(),
        )
        .values(revoked_at=utc_now())
    )
    return result.rowcount == 1


@router.post("/register", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, session: Session = Depends(get_session)):
    user = User(
        email=data.email.lower(),
        password_hash=hash_password(data.password),
        display_name=data.display_name,
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email sudah terdaftar")
    session.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(form: OAuth2PasswordRequestForm = Depends(), session: Session = Depends(get_session)):
    # Standar OAuth2: field "username" diisi email
    user = session.exec(select(User).where(User.email == form.username.lower())).first()
    valid = verify_password(form.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not valid:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Email atau password salah",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return issue_tokens(user.id, session)


@router.post("/refresh", response_model=TokenResponse)
def refresh(data: RefreshRequest, session: Session = Depends(get_session)):
    if not revoke(data.refresh_token, session):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh token tidak sah atau kedaluwarsa")
    row = session.exec(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(data.refresh_token))
    ).one()
    return issue_tokens(row.user_id, session)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(data: RefreshRequest, session: Session = Depends(get_session)):
    revoke(data.refresh_token, session)
    session.commit()


@router.get("/me", response_model=UserPublic)
def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserPublic)
def update_me(
    data: ProfileUpdate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    if data.display_name and data.display_name.strip():
        user.display_name = data.display_name.strip()
    if data.email:
        user.email = data.email.lower()
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email sudah terdaftar")
    session.refresh(user)
    return user
