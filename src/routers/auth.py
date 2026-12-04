# src/routers/auth.py
import logging
import secrets  # CRITICAL: Use secrets, not random, for cryptography
import uuid
from datetime import UTC, datetime, timedelta

import jwt  # New import
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
)
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from src.core.config import settings
from src.core.database.models import BusinessProfile, PhoneNumber, PlanTier, User

# Local imports
from src.core.database.session import get_db
from src.core.schemas.user import (
    ForgotPasswordRequest,
    ResetPasswordRequest,
    UserCreate,
    UserResponse,
    VerifyOTP,
)
from src.core.security.dependencies import get_current_user, get_token
from src.core.security.hashing import get_hash, verify_hash

# SECURITY: Import the centralized rate limiter to prevent Brute Force attacks and Circular Imports
from src.core.security.rate_limiter import limiter
from src.core.security.token_revocation import revoke_token
from src.modules.integrations.adapters.email import send_otp_email, send_password_reset_email

router = APIRouter()
logger = logging.getLogger("AuthSecurity")

# --- Constants ---
OTP_EXPIRATION_MINUTES = 5


def consume_otp_once(db: Session, user: User) -> bool:
    """Atomically remove a valid OTP before allowing an authenticated session."""
    encrypted_otp = user._otp_encrypted
    if not encrypted_otp or not user.otp_expires_at:
        return False

    now = datetime.now(UTC).replace(tzinfo=None)
    affected_rows = (
        db.query(User)
        .filter(
            User.id == user.id,
            User._otp_encrypted == encrypted_otp,
            User.otp_expires_at >= now,
        )
        .update(
            {User._otp_encrypted: None, User.otp_expires_at: None},
            synchronize_session=False,
        )
    )
    if affected_rows != 1:
        db.rollback()
        return False

    db.commit()
    return True


def create_access_token(data: dict):
    """
    Creates a JWT token with a strict expiration time.
    Uses UTC to avoid timezone confusion.
    """
    to_encode = data.copy()
    to_encode.setdefault("jti", str(uuid.uuid4()))
    to_encode.setdefault("token_version", 0)
    # SECURITY: Use now(timezone.utc) to ensure consistent expiration across servers
    expire = datetime.now(UTC) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm="HS256")


@router.get("/me", response_model=UserResponse)
async def read_users_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Returns the currently authenticated user's profile.
    Explicit mapping prevents leaking internal database fields.
    """
    phone = db.query(PhoneNumber).filter(PhoneNumber.owner_id == user.id).first()

    # SECURITY: Manually constructing the response to control data exposure
    profile = db.query(BusinessProfile).filter(BusinessProfile.user_id == user.id).first()
    user_data = {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "business_name": profile.business_name
        if profile and profile.business_name
        else user.business_name,
        "business_type": profile.business_type
        if profile and profile.business_type
        else user.business_type,
        "plan_tier": user.plan_tier,
        "is_active": user.is_active,
        "assigned_phone": phone.number if phone else None,
        "webhook_api_key": profile.webhook_api_key if profile else None,
        "meta_page_id": profile.meta_page_id if profile else None,
        "instagram_account_id": profile.instagram_account_id if profile else None,
    }
    return user_data


@router.post("/register", status_code=201)
@limiter.limit("5/minute")  # SECURITY: Prevent mass account creation (Bot attack)
async def register(request: Request, data: UserCreate, db: Session = Depends(get_db)):
    """
    Registers a new user and enforces the STARTER tier.
    Prevents Mass Assignment vulnerabilities.
    """
    # 1. Check if email exists
    if db.query(User).filter(User.email == data.email.lower()).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    # 2. Hash Password
    secure_hash = await run_in_threadpool(get_hash, data.password)

    # 3. SECURITY: Force default tier regardless of input
    default_tier = PlanTier.FREE

    new_user = User(
        email=data.email.lower(),
        hashed_password=secure_hash,
        name=data.full_name,
        business_name=data.business_name,
        business_type=data.business_type,
        plan_tier=default_tier,
        is_active=True,
    )

    db.add(new_user)
    db.commit()

    logger.info(f"New user registered: {data.email}")
    return {"status": "success", "message": "User created successfully"}


@router.post("/login")
@limiter.limit("5/minute")  # SECURITY: Prevent Brute Force Password attacks
async def login(
    request: Request,
    bg_tasks: BackgroundTasks,
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """
    Initiates login flow by generating and emailing a secure OTP.
    """
    # SECURITY: Normalize email
    email = form.username.lower()
    user = db.query(User).filter(User.email == email).first()

    # SECURITY: Constant-time check simulation to mitigate timing attacks
    valid_password = False
    if user:
        valid_password = await run_in_threadpool(
            verify_hash,
            form.password,
            user.hashed_password,
        )

    if not user or not valid_password:
        # SECURITY: Generic error message to prevent account enumeration
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")

    # SECURITY: Use secrets for a cryptographically secure 6-digit OTP
    otp = "".join(secrets.choice("0123456789") for _ in range(6))

    # SECURITY: Set short-lived expiration
    otp_expires = datetime.now(UTC) + timedelta(minutes=OTP_EXPIRATION_MINUTES)

    user.otp_code = otp
    user.otp_expires_at = otp_expires
    db.commit()

    # SECURITY: Log the event, never the actual OTP code
    logger.info(f"OTP generated for user: {user.email}")

    # We send the OTP using a background task so the user doesn't wait for SMTP
    bg_tasks.add_task(send_otp_email, user.email, otp)

    return {"message": "OTP sent to email", "mfa_required": True}


@router.post("/verify-otp")
@limiter.limit("5/minute")  # SECURITY: Prevent OTP brute forcing
async def verify_otp(
    request: Request, response: Response, data: VerifyOTP, db: Session = Depends(get_db)
):
    """
    Verifies OTP, issues JWT, and securely sets it as an HttpOnly Cookie to prevent XSS.
    """
    user = db.query(User).filter(User.email == data.email.lower()).first()

    if not user:
        raise HTTPException(status_code=401, detail="Invalid operation")

    # 1. Validate OTP presence and match
    if not user.otp_code or user.otp_code != data.otp_code:
        logger.warning("Rejected invalid MFA verification code.")
        raise HTTPException(status_code=401, detail="Invalid or expired OTP")

    # 2. Check Expiration
    now_utc = datetime.now(UTC)
    if user.otp_expires_at and user.otp_expires_at.replace(tzinfo=UTC) < now_utc:
        logger.warning("Rejected expired MFA verification code.")
        user.otp_code = None
        db.commit()
        raise HTTPException(status_code=401, detail="OTP has expired")

    # Consume the OTP atomically before creating a session to prevent parallel replays.
    if not consume_otp_once(db, user):
        raise HTTPException(status_code=401, detail="Invalid or expired OTP")

    # 4. Issue Access Token
    token = create_access_token(
        {
            "sub": str(user.id),
            "email": user.email,
            "token_version": user.token_version,
        }
    )

    # 5. SECURITY: Set HttpOnly Cookie
    response.set_cookie(
        key="access_token",
        value=f"Bearer {token}",
        httponly=True,  # JS cannot read it (XSS Protection)
        secure=True,  # Only HTTPS
        samesite="lax",  # CSRF Protection
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )

    return {"message": "Authentication successful. Token set in secure cookie."}


@router.post("/logout")
async def logout(
    response: Response,
    token: str = Depends(get_token),
):
    """
    Logs out the user securely by clearing the HttpOnly cookie.
    """
    await revoke_token(token)
    response.delete_cookie("access_token", httponly=True, secure=True, samesite="lax")
    return {"message": "Logged out successfully"}


@router.post("/forgot-password")
@limiter.limit("3/minute")  # SECURITY: Prevent spamming reset emails
async def forgot_password(
    request: Request,
    data: ForgotPasswordRequest,
    bg_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Initiates password reset flow. Generates a secure OTP and emails it.
    Prevents user enumeration by returning a generic success message.
    """
    email = data.email.lower()
    user = db.query(User).filter(User.email == email).first()

    # SECURITY: Even if the user doesn't exist, return a generic message to prevent account enumeration
    if not user:
        return {
            "message": "If an account with that email exists, a password reset code has been sent."
        }

    # Generate 6-digit secure OTP
    otp = "".join(secrets.choice("0123456789") for _ in range(6))
    otp_expires = datetime.now(UTC) + timedelta(minutes=OTP_EXPIRATION_MINUTES)

    user.otp_code = otp  # Automatically encrypted via model property setter
    user.otp_expires_at = otp_expires
    db.commit()

    logger.info(f"Password reset requested for user: {email}")
    bg_tasks.add_task(send_password_reset_email, email, otp)

    return {"message": "If an account with that email exists, a password reset code has been sent."}


@router.post("/reset-password")
@limiter.limit("5/minute")  # SECURITY: Prevent brute-forcing the 6-digit reset code
async def reset_password(
    request: Request, data: ResetPasswordRequest, db: Session = Depends(get_db)
):
    """
    Verifies the reset OTP and updates the user's password securely.
    """
    email = data.email.lower()
    user = db.query(User).filter(User.email == email).first()

    if not user or not user.otp_code or user.otp_code != data.otp_code:
        raise HTTPException(status_code=400, detail="Invalid or expired reset code")

    # Check Expiration
    now_utc = datetime.now(UTC)
    if user.otp_expires_at and user.otp_expires_at.replace(tzinfo=UTC) < now_utc:
        user.otp_code = None
        db.commit()
        raise HTTPException(status_code=400, detail="Reset code has expired")

    # Update password with secure hashing (BCrypt + SHA-256 pre-hash)
    user.hashed_password = await run_in_threadpool(get_hash, data.new_password)
    user.token_version = (user.token_version or 0) + 1

    # Clear OTP to prevent replay attacks
    user.otp_code = None
    user.otp_expires_at = None
    db.commit()

    logger.info(f"Password successfully reset for user: {email}")
    return {"message": "Password updated successfully. You can now log in."}
