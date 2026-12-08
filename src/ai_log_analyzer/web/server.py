"""FastAPI endpoints for the operator dashboard."""

from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ai_log_analyzer.finops.exceptions import FinOpsError
from ai_log_analyzer.providers.bedrock import BedrockResponseError
from ai_log_analyzer.providers.exceptions import BedrockRequestError
from ai_log_analyzer.web.dashboard import (
    Dashboard,
    InvestigationRequest,
)
from ai_log_analyzer.web.deployment import configured_dashboard


def create_app(dashboard: Dashboard | None = None) -> FastAPI:
    dashboard = dashboard or configured_dashboard()
    app = FastAPI(
        title="AWS AI Log Analyzer", docs_url=None, redoc_url=None, openapi_url=None
    )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request, _error):
        return JSONResponse(
            {"detail": "Invalid investigation request."}, status_code=422
        )

    def owner(
        response: Response, authorization: Annotated[str | None, Header()] = None
    ) -> str:
        response.headers["Cache-Control"] = "no-store"
        try:
            return dashboard.authenticate(authorization)
        except PermissionError:
            raise HTTPException(
                401, "Authentication required.", headers={"WWW-Authenticate": "Bearer"}
            ) from None

    @app.get("/api/health")
    def health():
        return {
            "status": "ok",
            "mode": "demo" if dashboard.demo else "enterprise",
            "operator_token_required": dashboard.operator_token_required,
        }

    @app.get("/api/targets")
    def targets(_owner: str = Depends(owner)):
        return dashboard.targets

    @app.get("/api/usage")
    def usage(_owner: str = Depends(owner)):
        return dashboard.usage()

    @app.get("/api/investigations")
    def investigations(identity: str = Depends(owner)):
        return dashboard.history.list(identity)

    @app.get("/api/investigations/{report_id}")
    def investigation(report_id: str, identity: str = Depends(owner)):
        report = dashboard.history.get(identity, report_id)
        if report is None:
            raise HTTPException(404, "Report not found.")
        return report

    @app.post("/api/investigations", status_code=201)
    def create_investigation(
        request: InvestigationRequest, identity: str = Depends(owner)
    ):
        try:
            return dashboard.investigate(identity, request)
        except PermissionError:
            raise HTTPException(403, "Investigation is not authorized.") from None
        except FinOpsError:
            raise HTTPException(
                409, "Investigation budget or limits were exceeded."
            ) from None
        except ValueError:
            raise HTTPException(422, "Unable to validate the investigation.") from None
        except (BedrockRequestError, BedrockResponseError):
            raise HTTPException(
                502, "The analysis provider could not complete the request."
            ) from None

    return app
