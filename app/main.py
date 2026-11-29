"""Application factory."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import bootstrap
from app.config import Settings, get_settings
from app.core.errors import DomainError, NotFound
from app.db import make_engine
from app.security.deps import (
    CsrfError,
    LoginRequiredError,
    authenticate_request,
    login_url,
    verify_csrf,
)
from app.security.headers import SecurityHeadersMiddleware
from app.web.responses import is_htmx, render
from app.web.templates import STATIC_DIR


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    bootstrap.setup(settings)
    engine = make_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        engine.dispose()

    app = FastAPI(
        title="Kaizen",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        # Every route: authenticate (unless public), then verify CSRF on unsafe methods.
        dependencies=[Depends(authenticate_request), Depends(verify_csrf)],
    )
    app.state.settings = settings
    app.state.engine = engine

    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.cookie_secure)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    app.mount("/static", CachedStaticFiles(directory=STATIC_DIR), name="static")
    _mount_pwa(app, STATIC_DIR)

    @app.exception_handler(LoginRequiredError)
    def _login_required(request: Request, exc: LoginRequiredError) -> Response:
        url = login_url(exc.next_url)
        if is_htmx(request):
            return Response(status_code=401, headers={"HX-Redirect": url})
        return Response(status_code=303, headers={"Location": url})

    @app.exception_handler(CsrfError)
    def _csrf_failed(_request: Request, _exc: CsrfError) -> Response:
        return PlainTextResponse("CSRF check failed. Reload the page and try again.", 403)

    @app.exception_handler(NotFound)
    def _not_found(request: Request, exc: NotFound) -> Response:
        return render(
            request, "error.html", {"status": 404, "message": exc.message}, status_code=404
        )

    @app.exception_handler(DomainError)
    def _domain_error(request: Request, exc: DomainError) -> Response:
        return render(
            request, "error.html", {"status": 400, "message": exc.message}, status_code=400
        )

    @app.get("/offline", include_in_schema=False)
    def offline(request: Request) -> Response:
        return render(request, "offline.html")

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> PlainTextResponse:
        return PlainTextResponse("ok")

    from app.assistant.routes import router as assistant_router
    from app.modules.dashboard.routes import router as dashboard_router
    from app.modules.health.routes.nutrition import router as nutrition_router
    from app.modules.health.routes.training import router as training_router
    from app.modules.planner.routes import router as planner_router
    from app.security.routes import router as security_router

    app.include_router(security_router)
    app.include_router(dashboard_router)
    app.include_router(nutrition_router)
    app.include_router(training_router)
    app.include_router(planner_router)
    app.include_router(assistant_router)
    return app


class CachedStaticFiles(StaticFiles):
    """Static files; versioned URLs (?v=<hash>) are cached forever by browsers."""

    async def get_response(self, path: str, scope) -> Response:
        response = await super().get_response(path, scope)
        if b"v=" in scope.get("query_string", b""):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers.setdefault("Cache-Control", "public, max-age=3600")
        return response


def _mount_pwa(app: FastAPI, static_dir: Path) -> None:
    """Manifest and service worker must be served from the root scope."""

    @app.get("/manifest.webmanifest", include_in_schema=False)
    def manifest() -> FileResponse:
        return FileResponse(
            static_dir / "manifest.webmanifest", media_type="application/manifest+json"
        )

    @app.get("/sw.js", include_in_schema=False)
    def service_worker() -> FileResponse:
        return FileResponse(
            static_dir / "js" / "sw.js",
            media_type="text/javascript",
            headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
        )
