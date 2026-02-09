from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    error: str
    code: int
    message: str


class PIInfo(BaseModel):
    name: str
    institute: str
    orcid: str


class ExperimentResult(BaseModel):
    experiment_id: str
    pid: Optional[str] = None
    facility: str
    facility_endpoint: str
    is_public: Optional[bool]
    seguid: Optional[List[str]] = None
    protein_name: str
    technique: str
    instrument: str
    creation_date: str
    size: Optional[int] = None
    PI: PIInfo

    class Config:
        extra = "allow"
        validate_by_name = True


class SearchResponse(BaseModel):
    results: List[ExperimentResult]
    count: int


class HealthResponse(BaseModel):
    status: str
    facility: str
    api_version: str
    seguid_algorithm: Optional[str] = None
    details: Optional[Dict[str, Any]] = None


class ApiHealthResponse(BaseModel):
    status: str
    api: Dict[str, Any]
    connectors: Dict[str, Any]


@dataclass(frozen=True)
class SearchFilters:
    seguid: Optional[List[str]]
    protein_name: Optional[str]
    technique: Optional[List[str]]
    facility: Optional[List[str]]
    instrument: Optional[str]
    is_public: bool
    creation_date_start: Optional[datetime]
    creation_date_end: Optional[datetime]
