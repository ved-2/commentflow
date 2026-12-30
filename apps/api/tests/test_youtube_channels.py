from types import SimpleNamespace

import app.api.v1.endpoints.youtube as youtube


def test_youtube_status_redirect_returns_to_channels_page(monkeypatch):
    monkeypatch.setattr(
        youtube,
        "get_settings",
        lambda: SimpleNamespace(FRONTEND_URL="http://localhost:3000/"),
    )

    response = youtube.youtube_status_redirect("connected")

    assert response.status_code == 303
    assert (
        response.headers["location"]
        == "http://localhost:3000/channels?youtube=connected"
    )
