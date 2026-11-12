import json

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
HEADER = b"x-requested-with"


class RequireAjaxHeader:
    """CSRF defence on top of SameSite=Lax: state-changing requests must carry X-Requested-With.

    Browsers won't add a custom header to a cross-site form post without a CORS preflight,
    and we never answer preflights. Pure ASGI so it doesn't interfere with SSE streaming.
    """

    def __init__(self, app, prefix: str):
        self.app = app
        self.prefix = prefix

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] == "http"
            and scope["method"] not in SAFE_METHODS
            and scope["path"].startswith(self.prefix)
            and not any(k == HEADER for k, _ in scope["headers"])
        ):
            body = json.dumps({"detail": "Missing X-Requested-With header"}).encode()
            await send(
                {"type": "http.response.start", "status": 403, "headers": [(b"content-type", b"application/json")]}
            )
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)
