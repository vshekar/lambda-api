from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse
from fastapi.templating import Jinja2Templates
from starlette.responses import Response

from lambda_api.app.config import get_settings
from lambda_api.app.connectors import create_in_memory_connector, create_nsls2_tiled_connector, get_connector, register_connector
from lambda_api.app.models import ApiHealthResponse, ErrorResponse, ExperimentResult, SearchFilters, SearchResponse

DATETIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

settings = get_settings()
app = FastAPI(title="LAMBDA Search API", version=settings.api_version)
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


@app.get("/")
async def search_form(request: Request) -> Response:
    return templates.TemplateResponse(
        "search_form.html",
        {
            "request": request,
            "facilities": settings.controlled_vocabularies.facilities,
            "techniques": settings.controlled_vocabularies.techniques,
        },
    )


@app.get("/search", response_model=SearchResponse)
async def search_experiments(
    seguid: Optional[str] = Query(None),
    protein_name: Optional[str] = Query(None),
    technique: Optional[List[str]] = Query(None),
    facility: Optional[List[str]] = Query(None),
    instrument: Optional[str] = Query(None),
    is_public: Optional[bool] = Query(None),
    creation_date_start: Optional[str] = Query(None),
    creation_date_end: Optional[str] = Query(None),
) -> JSONResponse:
    try:
        seguid_list = _parse_seguid(seguid) if seguid else None
        if technique:
            _validate_controlled_list(
                technique,
                settings.controlled_vocabularies.techniques,
                "technique",
            )
        if facility:
            _validate_controlled_list(
                facility,
                settings.controlled_vocabularies.facilities,
                "facility",
            )
        start_dt = _parse_datetime(creation_date_start, "creation_date_start") if creation_date_start else None
        end_dt = _parse_datetime(creation_date_end, "creation_date_end") if creation_date_end else None
    except ValueError as exc:
        return _bad_request(str(exc))

    filters = SearchFilters(
        seguid=seguid_list,
        protein_name=protein_name,
        technique=technique,
        facility=facility,
        instrument=instrument,
        is_public=is_public,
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

    response = SearchResponse(results=results, count=len(results))
    return JSONResponse(status_code=200, content=response.model_dump(exclude_none=True))


@app.get("/health")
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
