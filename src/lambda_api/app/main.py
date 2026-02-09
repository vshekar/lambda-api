from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, List

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.responses import Response

from lambda_api.app.config import get_settings
from lambda_api.app.connectors import create_in_memory_connector, create_nsls2_tiled_connector, get_connector, register_connector
from lambda_api.app.models import ApiHealthResponse, ErrorResponse, ExperimentResult, SearchFilters, SearchResponse

DATETIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

settings = get_settings()
app = FastAPI(
    title="LAMBDA API",
    description="Provides experimental data from different light sources",
    version="0.0.1",
)
templates = Jinja2Templates(directory=Path(__file__).resolve().parent / "templates")

if "in_memory" in settings.connectors:
    register_connector(
        "in_memory",
        lambda: create_in_memory_connector(
            settings.facility_name,
            settings.facility_endpoint,
            settings.seguid_algorithm,
        ),
    )
if "nsls2_tiled" in settings.connectors:
    register_connector(
        "nsls2_tiled",
        lambda: create_nsls2_tiled_connector(
            settings.nsls2_tiled.uri,
            settings.nsls2_tiled.api_key,
            settings.nsls2_tiled.subtrees,
            settings.nsls2_tiled.metadata_key_map,
            settings.facility_name,
            settings.facility_endpoint,
            settings.seguid_algorithm,
        ),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content=ErrorResponse(
            error="Internal Server Error",
            code=500,
            message="Facility encountered an unexpected error",
        ).model_dump(),
    )


def _bad_request(message: str) -> JSONResponse:
    return JSONResponse(
        status_code=400,
        content=ErrorResponse(error="Bad Request", code=400, message=message).model_dump(),
    )


def _parse_datetime(value: str, field_name: str) -> datetime:
    try:
        return datetime.strptime(value, DATETIME_FORMAT)
    except ValueError as exc:
        raise ValueError(
            f"{field_name} must use YYYY-MM-DDTHH:MM:SSZ format (UTC, trailing Z)"
        ) from exc


def _parse_seguid(value: str) -> List[str]:
    parts = [segment.strip() for segment in value.split(",")]
    segs = [segment for segment in parts if segment]
    if not segs:
        raise ValueError("seguid must contain at least one non-empty value")
    return segs


def _validate_controlled_list(values: List[str], allowed: List[str], field_name: str) -> None:
    invalid = [value for value in values if value not in allowed]
    if invalid:
        raise ValueError(f"Invalid {field_name} values: {', '.join(invalid)}")


class SearchFormModel(BaseModel):
    """Request body for the search tool endpoint."""

    seguid: str | list[str] | None = Field(
        default=None,
        description=(
            "One SEGUID value or multiple values. A string may be comma-separated "
            "(e.g. 'abc123,def456')."
        ),
    )
    protein_name: str | None = Field(
        default=None,
        description="Full-text style filter for protein name.",
    )
    technique: list[str] | None = Field(
        default=None,
        description=(
            "Controlled-vocabulary technique values. "
            "Use `GET /techniques` to discover allowed values."
        ),
    )
    facility: list[str] | None = Field(
        default=None,
        description=(
            "Controlled-vocabulary facility values. "
            "Use `GET /facilities` to discover allowed values."
        ),
    )
    instrument: str | None = Field(
        default=None,
        description="Full-text style filter for instrument name.",
    )
    is_public: bool | None = Field(
        default=None,
        description="Filter by public visibility. Omit to include both public and non-public records.",
    )
    creation_date_start: str | None = Field(
        default=None,
        description="Inclusive UTC start datetime in `YYYY-MM-DDTHH:MM:SSZ` format.",
    )
    creation_date_end: str | None = Field(
        default=None,
        description="Inclusive UTC end datetime in `YYYY-MM-DDTHH:MM:SSZ` format.",
    )


class SearchResponseModel(BaseModel):
    """Response envelope returned by the search tool endpoint."""

    result: dict[str, Any] = Field(
        default_factory=dict,
        description="Search payload containing `results` and `count` from the API backend.",
    )


@app.get(
    "/",
    summary="Search form UI",
    description=(
        "Human-friendly HTML form for testing the API. "
        "The form submits JSON to `POST /search` and renders the JSON response."
    ),
)
async def search_form(request: Request) -> Response:
    return templates.TemplateResponse(
        "search_form.html",
        {
            "request": request,
            "facilities": settings.controlled_vocabularies.facilities,
            "techniques": settings.controlled_vocabularies.techniques,
        },
    )


@app.get(
    "/facilities",
    response_model=list[str],
    summary="Facilities",
    description=(
        "Return the controlled-vocabulary facility values from `config.yaml` "
        "(`controlled_vocabularies.facilities`). LLM clients should call this endpoint "
        "before `/search` to construct valid `facility` filters."
    ),
)
async def facilities() -> JSONResponse:
    return JSONResponse(status_code=200, content=settings.controlled_vocabularies.facilities)


@app.get(
    "/techniques",
    response_model=list[str],
    summary="Techniques",
    description=(
        "Return the controlled-vocabulary technique values from `config.yaml` "
        "(`controlled_vocabularies.techniques`). LLM clients should call this endpoint "
        "before `/search` to construct valid `technique` filters."
    ),
)
async def techniques() -> JSONResponse:
    return JSONResponse(status_code=200, content=settings.controlled_vocabularies.techniques)


@app.post(
    "/search",
    response_model=SearchResponseModel | Any,
    summary="Search",
    description=(
        "Search facility experiments (`GET /search`).\n\n"
        "    Parameters:\n"
        "    - `seguid`: string or list; sent to REST as comma-separated string.\n"
        "      Example: `seguid=[\"abc123\", \"def456\"]`\n"
        "    - `protein_name`: full-text style name filter.\n"
        "      Example: `protein_name=\"hemoglobin\"`\n"
        "    - `technique`: list of techniques.\n"
        "      Example: `technique=[\"cryo-EM\", \"SAXS\"]`\n"
        "    - `facility`: list of facilities.\n"
        "      Example: `facility=[\"ALS\", \"NSLSII\"]`\n"
        "    - `instrument`: full-text style instrument filter.\n"
        "      Example: `instrument=\"Titan Krios\"`\n"
        "    - `is_public`: boolean.\n"
        "      Example: `is_public=True`\n"
        "    - `creation_date_start`, `creation_date_end`: UTC datetime strings.\n"
        "      Example: `creation_date_start=\"2025-01-01T00:00:00Z\"`\n\n"
        "    Usage examples:\n"
        "    - Public cryo-EM at ALS:\n"
        "      `search(facility=[\"ALS\"], technique=[\"cryo-EM\"], is_public=True)`\n"
        "    - Date-bounded query:\n"
        "      `search(creation_date_start=\"2025-01-01T00:00:00Z\", creation_date_end=\"2025-12-31T23:59:59Z\")`\n"
        "    - Multiple seguid values:\n"
        "      `search(seguid=[\"abc123\", \"def456\"])`\n\n"
        "    Notes:\n"
        "    - Datetimes must be `YYYY-MM-DDTHH:MM:SSZ` (UTC, trailing `Z`).\n"
        "    - Invalid controlled-vocabulary values or invalid datetime formats return 400."
    ),
    operation_id="tool_search_post",
)
async def search_experiments(
    form: SearchFormModel,
) -> JSONResponse:
    try:
        if isinstance(form.seguid, str):
            seguid_list = _parse_seguid(form.seguid)
        else:
            seguid_list = form.seguid

        if form.technique:
            _validate_controlled_list(
                form.technique,
                settings.controlled_vocabularies.techniques,
                "technique",
            )
        if form.facility:
            _validate_controlled_list(
                form.facility,
                settings.controlled_vocabularies.facilities,
                "facility",
            )
        start_dt = _parse_datetime(form.creation_date_start, "creation_date_start") if form.creation_date_start else None
        end_dt = _parse_datetime(form.creation_date_end, "creation_date_end") if form.creation_date_end else None
    except ValueError as exc:
        return _bad_request(str(exc))

    filters = SearchFilters(
        seguid=seguid_list,
        protein_name=form.protein_name,
        technique=form.technique,
        facility=form.facility,
        instrument=form.instrument,
        is_public=form.is_public,
        creation_date_start=start_dt,
        creation_date_end=end_dt,
    )

    results: List[ExperimentResult] = []
    try:
        for name in settings.connectors:
            connector = get_connector(name)
            results.extend(connector.search(filters))
    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content=ErrorResponse(
                error="Internal Server Error",
                code=500,
                message=str(exc),
            ).model_dump(),
        )

    payload = SearchResponse(results=results, count=len(results)).model_dump(exclude_none=True)
    response = SearchResponseModel(result=payload)
    return JSONResponse(status_code=200, content=response.model_dump(exclude_none=True))


@app.post(
    "/health",
    summary="Health",
    description="Fetch API and connector health (`GET /health`).\n\n    Use this before search calls to verify service readiness.\n\n    Example:\n    - `health()`",
    operation_id="tool_health_post",
    responses={200: {"description": "Successful Response", "content": {"application/json": {"schema": {}}}}},
)
async def health() -> JSONResponse:
    connectors = {}
    overall_status = "healthy"

    for name in settings.connectors:
        try:
            connector = get_connector(name)
            health_response = connector.health()
            connectors[name] = health_response.model_dump(exclude_none=True)
            if health_response.status != "healthy":
                overall_status = "unhealthy"
        except Exception as exc:
            connectors[name] = {"status": "unhealthy", "error": str(exc)}
            overall_status = "unhealthy"

    response = ApiHealthResponse(
        status=overall_status,
        api={
            "status": "healthy",
            "api_version": settings.api_version,
            "facility": settings.facility_name,
        },
        connectors=connectors,
    )
    return JSONResponse(status_code=200, content=response.model_dump(exclude_none=True))
