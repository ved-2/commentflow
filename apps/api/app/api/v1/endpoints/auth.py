
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
    status,
)
from fastapi.responses import RedirectResponse
import logging
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.session import get_db
from app.integrations.google_oauth import oauth
from app.models.user import User
from app.services.refresh_token_service import (
    create_refresh_token,
    revoke_refresh_token,
    rotate_refresh_token,
)
from app.services.workspace_service import ensure_default_workspace


router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = logging.getLogger(__name__)


def _refresh_cookie_policy(settings) -> tuple[bool, str]:
    if settings.FRONTEND_URL.startswith("https://"):
        return True, "none"
    return not settings.DEBUG, "lax"


class CurrentUserResponse(BaseModel):
    id: str
    email: str
    full_name: str | None
    is_active: bool


@router.get("/google/login")
async def google_login(request: Request):
    """
    Redirect the user to Google's login page.
    """
    settings = get_settings()
    redirect_uri = settings.GOOGLE_REDIRECT_URI or str(
        request.url_for("google_callback")
    )

    try:
        return await oauth.google.authorize_redirect(
            request,
            redirect_uri,
        )
    except Exception as exc:
        logger.warning("Unable to start Google OAuth flow: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="Google authentication is temporarily unavailable. Please try again.",
        ) from exc


@router.get("/google/callback", name="google_callback")
async def google_callback(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Handle Google's OAuth callback and redirect to the frontend.
    """

    # Exchange authorization code and validate the OIDC response.
    try:
        token = await oauth.google.authorize_access_token(request)
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Google authentication failed",
        )

    # Authlib validates the OIDC identity token and provides userinfo.
    userinfo = token.get("userinfo")

    if not userinfo:
        raise HTTPException(
            status_code=400,
            detail="Google identity information is unavailable",
        )

    google_id = userinfo.get("sub")
    email = userinfo.get("email")
    email_verified = userinfo.get("email_verified")

    if not google_id or not email or email_verified is not True:
        raise HTTPException(
            status_code=400,
            detail="Google account information is invalid or unverified",
        )

    email = email.strip().lower()

    # Find an existing CommentFlow account.
    result = await db.execute(
        select(User).where(User.email == email)
    )

    user = result.scalar_one_or_none()

    # Create an account for a first-time user.
    if user is None:
        user = User(
            email=email,
            full_name=userinfo.get("name"),
            is_active=True,
        )

        db.add(user)
        await db.flush()

    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail="This account has been disabled",
        )

    await ensure_default_workspace(db, user)

    refresh_token = await create_refresh_token(
        db=db,
        user=user,
        user_agent=request.headers.get("user-agent"),
        ip_address=(
            request.client.host if request.client else None
        ),
    )

    await db.commit()

    settings = get_settings()

    redirect_response = RedirectResponse(
        url=f"{settings.FRONTEND_URL.rstrip('/')}/auth/callback",
        status_code=303,
    )

    cookie_secure, cookie_samesite = _refresh_cookie_policy(settings)
    redirect_response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=cookie_secure,
        samesite=cookie_samesite,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        path="/api/v1/auth",
    )

    return redirect_response


@router.get("/me", response_model=CurrentUserResponse)
async def get_me(
    current_user: User = Depends(get_current_user),
):
    """
    Return the currently authenticated CommentFlow user.
    """
    return CurrentUserResponse(
        id=str(current_user.id),
        email=current_user.email,
        full_name=current_user.full_name,
        is_active=current_user.is_active,
    )


@router.post("/refresh")
async def refresh_session(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    raw_token = request.cookies.get("refresh_token")

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing",
        )

    try:
        new_refresh_token, user = await rotate_refresh_token(
            db=db,
            raw_token=raw_token,
            user_agent=request.headers.get("user-agent"),
            ip_address=(
                request.client.host if request.client else None
            ),
        )

        await db.commit()

    except ValueError as exc:
        # Commit first so reuse detection revocation is persisted.
        await db.commit()

        err_settings = get_settings()
        cookie_secure, cookie_samesite = _refresh_cookie_policy(err_settings)
        response.delete_cookie(
            key="refresh_token",
            httponly=True,
            secure=cookie_secure,
            samesite=cookie_samesite,
            path="/api/v1/auth",
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    access_token = create_access_token(user.id)

    settings = get_settings()
    cookie_secure, cookie_samesite = _refresh_cookie_policy(settings)

    response.set_cookie(
        key="refresh_token",
        value=new_refresh_token,
        httponly=True,
        secure=cookie_secure,
        samesite=cookie_samesite,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        path="/api/v1/auth",
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    }


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    raw_token = request.cookies.get("refresh_token")

    if raw_token:
        await revoke_refresh_token(db, raw_token)
        await db.commit()

    cookie_secure, cookie_samesite = _refresh_cookie_policy(get_settings())
    response.delete_cookie(
        key="refresh_token",
        httponly=True,
        secure=cookie_secure,
        samesite=cookie_samesite,
        path="/api/v1/auth",
    )

    return {
        "success": True,
        "message": "Logged out successfully",
    }
