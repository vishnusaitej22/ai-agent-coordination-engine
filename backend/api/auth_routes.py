from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.api.auth_schemas import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from backend.api.auth_security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from backend.database.connection import get_db
from backend.database.models import UserModel


router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    request: RegisterRequest,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Register a new user account."""
    email = str(request.email).strip().lower()

    existing_user = db.scalar(
        select(UserModel).where(UserModel.email == email)
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = UserModel(
        full_name=request.full_name.strip(),
        email=email,
        hashed_password=hash_password(request.password),
    )

    if not user.full_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Full name cannot be empty.",
        )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from None

    return user


@router.post("/login", response_model=TokenResponse)
def login(
    request: LoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate a user and return a JWT access token."""
    email = str(request.email).strip().lower()

    user = db.scalar(
        select(UserModel).where(UserModel.email == email)
    )

    if (
        user is None
        or not user.is_active
        or not verify_password(request.password, user.hashed_password)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return TokenResponse(
        access_token=create_access_token(user.id),
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse)
def get_me(
    current_user: UserModel = Depends(get_current_user),
) -> UserResponse:
    """Return the currently authenticated user's profile."""
    return current_user


@router.post("/logout")
def logout(
    current_user: UserModel = Depends(get_current_user),
) -> dict[str, str]:
    """Confirm logout; the client must discard its access token."""
    return {"message": "Logged out. Please discard your access token."}
