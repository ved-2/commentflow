import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.youtube.token_service import (
    get_valid_youtube_access_token,
    refresh_youtube_access_token,
)
from app.models.oauth_credential import OAuthCredential

YOUTUBE_API_BASE_URL = "https://www.googleapis.com/youtube/v3"


class YouTubeAPIError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        reason: str | None = None,
    ):
        self.status_code = status_code
        self.reason = reason
        super().__init__(message)


class YouTubeClient:
    def __init__(
        self,
        db: AsyncSession,
        credential: OAuthCredential,
    ):
        self.db = db
        self.credential = credential

    async def get(
        self,
        endpoint: str,
        params: dict | None = None,
    ) -> dict:
        """
        Make an authenticated GET request to YouTube Data API.
        Automatically refresh the access token once after a 401.
        """

        access_token = await get_valid_youtube_access_token(
            self.db,
            self.credential,
        )

        url = f"{YOUTUBE_API_BASE_URL}/{endpoint.lstrip('/')}"

        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(
                url,
                params=params,
                headers={
                    "Authorization": f"Bearer {access_token}",
                },
            )

            if response.status_code == 401:
                access_token = await refresh_youtube_access_token(
                    self.db,
                    self.credential,
                )

                response = await client.get(
                    url,
                    params=params,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                    },
                )

        if response.status_code >= 400:
            try:
                error_data = response.json().get("error", {})
                errors = error_data.get("errors", [])

                reason = (
                    errors[0].get("reason")
                    if errors
                    else None
                )
                message = error_data.get("message", "Unknown error")

            except (ValueError, AttributeError):
                reason = None
                message = "Could not read YouTube error response"

            raise YouTubeAPIError(
                f"YouTube API error {response.status_code}: "
                f"{reason or message}",
                status_code=response.status_code,
                reason=reason,
            )

        try:
            return response.json()
        except ValueError as exc:
            raise YouTubeAPIError(
                "YouTube API returned an invalid response."
            ) from exc

    async def get_my_channel(self) -> dict:
        data = await self.get(
            "channels",
            params={
                "part": "snippet,contentDetails,statistics",
                "mine": "true",
            },
        )

        items = data.get("items", [])

        if not items:
            raise YouTubeAPIError(
                "No YouTube channel found for this account."
            )

        return items[0]

    async def get_video(self, video_id: str) -> dict:
        data = await self.get(
            "videos",
            params={
                "part": "snippet,contentDetails,statistics",
                "id": video_id,
            },
        )

        items = data.get("items", [])

        if not items:
            raise YouTubeAPIError("YouTube video not found.")

        return items[0]

    async def get_videos(self, video_ids: list[str]) -> list[dict]:
        """
        Retrieve details for multiple YouTube videos in one API request.
        YouTube supports up to 50 IDs per request.
        """

        if not video_ids:
            return []

        if len(video_ids) > 50:
            raise ValueError("Maximum 50 video IDs per request.")

        data = await self.get(
            "videos",
            params={
                "part": "snippet,contentDetails,statistics",
                "id": ",".join(video_ids),
            },
        )

        return data.get("items", [])

    async def get_uploads_playlist_id(self) -> str:
        """
        Retrieve the uploads playlist ID of the authenticated channel.
        """

        data = await self.get(
            "channels",
            params={
                "part": "contentDetails",
                "mine": "true",
            },
        )

        items = data.get("items", [])

        if not items:
            raise YouTubeAPIError(
                "No YouTube channel found for this account."
            )

        playlist_id = (
            items[0]
            .get("contentDetails", {})
            .get("relatedPlaylists", {})
            .get("uploads")
        )

        if not playlist_id:
            raise YouTubeAPIError(
                "Could not retrieve the channel uploads playlist."
            )

        return playlist_id

    async def get_playlist_videos(
        self,
        playlist_id: str,
        max_results: int = 50,
    ) -> list[dict]:
        """
        Retrieve video IDs and playlist metadata with pagination.

        max_results controls the maximum total number of videos.
        """

        if max_results < 1:
            raise ValueError("max_results must be at least 1.")

        videos = []
        next_page_token = None

        while len(videos) < max_results:
            page_size = min(50, max_results - len(videos))

            params = {
                "part": "snippet,contentDetails",
                "playlistId": playlist_id,
                "maxResults": page_size,
            }

            if next_page_token:
                params["pageToken"] = next_page_token

            data = await self.get(
                "playlistItems",
                params=params,
            )

            items = data.get("items", [])

            for item in items:
                resource_id = item.get("snippet", {}).get(
                    "resourceId", {}
                )

                video_id = resource_id.get("videoId")

                if video_id:
                    videos.append({
                        "video_id": video_id,
                        "title": item.get("snippet", {}).get(
                            "title"
                        ),
                        "description": item.get(
                            "snippet", {}
                        ).get("description"),
                        "thumbnail_url": (
                            item.get("snippet", {})
                            .get("thumbnails", {})
                            .get("high", {})
                            .get("url")
                        ),
                        "published_at": item.get(
                            "contentDetails", {}
                        ).get("videoPublishedAt"),
                    })

                    if len(videos) >= max_results:
                        break

            next_page_token = data.get("nextPageToken")

            if not next_page_token:
                break

        return videos

    async def get_video_comments(
        self,
        video_id: str,
        max_results: int = 100,
    ) -> list[dict]:
        """
        Fetch top-level comments for a YouTube video.
        Supports pagination through YouTube's pageToken.
        Maximum 100 comments per API request.
        """

        if not 1 <= max_results <= 500:
            raise ValueError("max_results must be between 1 and 500.")

        comments = []
        next_page_token = None
        seen_page_tokens = set()

        while len(comments) < max_results:
            remaining = max_results - len(comments)
            page_size = min(remaining, 100)

            params = {
                "part": "snippet",
                "videoId": video_id,
                "maxResults": page_size,
                "order": "time",
                "textFormat": "plainText",
            }

            if next_page_token:
                if next_page_token in seen_page_tokens:
                    raise YouTubeAPIError(
                        "YouTube returned a repeated comment page token.",
                        reason="paginationLoop",
                    )
                seen_page_tokens.add(next_page_token)
                params["pageToken"] = next_page_token

            data = await self.get(
                "commentThreads",
                params=params,
            )

            page_items = data.get("items", [])
            comments.extend(page_items)

            new_page_token = data.get("nextPageToken")

            if not new_page_token or not page_items:
                break

            next_page_token = new_page_token

        return comments[:max_results]

    async def post(
        self,
        endpoint: str,
        payload: dict,
        params: dict | None = None,
    ) -> dict:
        """Make an authenticated JSON POST request to YouTube Data API."""
        access_token = await get_valid_youtube_access_token(self.db, self.credential)
        url = f"{YOUTUBE_API_BASE_URL}/{endpoint.lstrip('/')}"
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                url, params=params, json=payload,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if response.status_code == 401:
                access_token = await refresh_youtube_access_token(self.db, self.credential)
                response = await client.post(
                    url, params=params, json=payload,
                    headers={"Authorization": f"Bearer {access_token}"},
                )
        if response.status_code >= 400:
            try:
                error_data = response.json().get("error", {})
                errors = error_data.get("errors", [])
                reason = errors[0].get("reason") if errors else None
                message = error_data.get("message", "Unknown error")
            except (ValueError, AttributeError):
                reason, message = None, "Could not read YouTube error response"
            raise YouTubeAPIError(
                f"YouTube API error {response.status_code}: {reason or message}",
                status_code=response.status_code, reason=reason,
            )
        try:
            return response.json()
        except ValueError as exc:
            raise YouTubeAPIError("YouTube API returned an invalid response.") from exc

    async def get_comment(self, comment_id: str) -> dict:
        data = await self.get("comments", params={"part": "snippet", "id": comment_id})
        items = data.get("items", [])
        if items and (items[0].get("snippet", {}).get("videoId") or items[0].get("snippet", {}).get("topLevelComment")):
            return items[0]
        thread_data = await self.get(
            "commentThreads",
            params={"part": "snippet", "id": comment_id},
        )
        threads = thread_data.get("items", [])
        if threads:
            return threads[0]
        raise YouTubeAPIError(
            "YouTube comment not found.",
            status_code=404,
            reason="commentNotFound",
        )

    async def find_reply(self, parent_id: str, text: str) -> dict | None:
        data = await self.get(
            "comments",
            params={"part": "snippet", "parentId": parent_id, "maxResults": 100, "textFormat": "plainText"},
        )
        for item in data.get("items", []):
            snippet = item.get("snippet", {})
            if snippet.get("textOriginal") == text or snippet.get("textDisplay") == text:
                return item
        return None

    async def get_comment_replies(
        self,
        parent_id: str,
        max_results: int = 100,
    ) -> list[dict]:
        """Fetch replies for a top-level YouTube comment thread."""
        if not 1 <= max_results <= 500:
            raise ValueError("max_results must be between 1 and 500.")

        replies: list[dict] = []
        next_page_token = None
        seen_page_tokens: set[str] = set()

        while len(replies) < max_results:
            page_size = min(max_results - len(replies), 100)
            params: dict = {
                "part": "snippet",
                "parentId": parent_id,
                "maxResults": page_size,
                "textFormat": "plainText",
            }
            if next_page_token:
                if next_page_token in seen_page_tokens:
                    raise YouTubeAPIError(
                        "YouTube returned a repeated reply page token.",
                        reason="paginationLoop",
                    )
                seen_page_tokens.add(next_page_token)
                params["pageToken"] = next_page_token

            data = await self.get("comments", params=params)
            page_items = data.get("items", [])
            replies.extend(page_items)

            new_page_token = data.get("nextPageToken")
            if not new_page_token or not page_items:
                break
            next_page_token = new_page_token

        return replies[:max_results]

    async def insert_reply(self, parent_id: str, text: str) -> dict:
        return await self.post(
            "comments",
            {"snippet": {"parentId": parent_id, "textOriginal": text}},
            params={"part": "snippet"},
        )
