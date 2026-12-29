from app.main import app


class StripApiPrefix:
    """Vercel forwards /api/... unchanged, but the routes are defined without /api."""

    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket") and scope["path"].startswith("/api/"):
            scope = dict(scope, path=scope["path"][4:])
        await self.inner(scope, receive, send)


app.add_middleware(StripApiPrefix)

__all__ = ["app"]