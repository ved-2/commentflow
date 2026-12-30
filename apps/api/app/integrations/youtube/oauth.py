from authlib.integrations.starlette_client import OAuth

from app.core.config import get_settings

oauth = OAuth()


def register_youtube_oauth():
    settings = get_settings()

    oauth.register(
        name="youtube",
        # Keep OAuth endpoint discovery out of the request path. The discovery
        # document is not needed for YouTube OAuth and a transient DNS failure
        # should not turn /connect into an unhandled 500.
        authorize_url="https://accounts.google.com/o/oauth2/v2/auth",
        access_token_url="https://oauth2.googleapis.com/token",
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        client_kwargs={
            "scope": settings.YOUTUBE_SCOPES,
        },
        authorize_params={
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
        },
    )

    return oauth.youtube
