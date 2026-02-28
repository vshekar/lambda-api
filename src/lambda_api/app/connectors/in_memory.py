from __future__ import annotations

from dataclasses import dataclass
import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from lambda_api.app.config import get_settings
from lambda_api.app.connectors.base import FacilityConnector
from lambda_api.app.models import ExperimentResult, HealthResponse, SearchFilters


@dataclass(frozen=True)
class _Record:
    experiment: ExperimentResult
    creation_date: datetime


def _parse_creation_date(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")


def _build_sample_records(facility: str, facility_endpoint: str) -> List[_Record]:
    records_path = Path(__file__).with_name("in_memory_records.json")
    with records_path.open("r", encoding="utf-8") as handle:
        raw_records = json.load(handle)

    records: List[_Record] = []
    for record in raw_records:
        record.setdefault("facility_endpoint", facility_endpoint)
        experiment = ExperimentResult(**record)
        records.append(_Record(experiment=experiment, creation_date=_parse_creation_date(experiment.creation_date)))
    return records


def _matches(filters: SearchFilters, record: _Record) -> bool:
    experiment = record.experiment

    if filters.protein_name:
        if filters.protein_name.lower() not in experiment.protein_name.lower():
            return False
    if filters.technique and experiment.technique not in filters.technique:
        return False
    if filters.facility and experiment.facility not in filters.facility:
        return False
    if filters.instrument:
        if filters.instrument.lower() not in experiment.instrument.lower():
            return False
    if filters.is_public is not None and experiment.is_public is not filters.is_public:
        return False
    if filters.seguid:
        if not experiment.seguid:
            return False
        if not all(seg in experiment.seguid for seg in filters.seguid):
            return False
    if filters.creation_date_start and record.creation_date < filters.creation_date_start:
        return False
    if filters.creation_date_end and record.creation_date > filters.creation_date_end:
        return False

    return True


class InMemoryConnector(FacilityConnector):
    def __init__(self, facility: str, facility_endpoint: str, seguid_algorithm: Optional[str]) -> None:
        self._facility = facility
        self._facility_endpoint = facility_endpoint
        self._seguid_algorithm = seguid_algorithm
        self._records = _build_sample_records(facility, facility_endpoint)

    def search(self, filters: SearchFilters) -> List[ExperimentResult]:
        return [record.experiment for record in self._records if _matches(filters, record)]

    def health(self) -> HealthResponse:
        return HealthResponse(
            status="healthy",
            facility=self._facility,
            api_version=get_settings().api_version,
            seguid_algorithm=self._seguid_algorithm,
            details={
                "data_source": {
                    "status": "in_memory",
                    "error": None,
                }
            },
        )

    def get_image(self, experiment_id: str, image_number: int) -> Optional[dict[str, object]]:
        return None

    def get_image_shape(self, experiment_id: str) -> Optional[tuple[int, int, int]]:
        return None

class APSConnector(InMemoryConnector):
    
    def health(self) -> HealthResponse:
        return HealthResponse(
            status="healthy",
            facility=self._facility,
            api_version=get_settings().api_version,
            seguid_algorithm=self._seguid_algorithm,
            details={
                "data_source": {
                    "status": "UP",
                    "error": None,
                }
            },
        )


def create_in_memory_connector(
    facility: str, facility_endpoint: str, seguid_algorithm: Optional[str]
) -> InMemoryConnector:
    # return InMemoryConnector(facility, facility_endpoint, seguid_algorithm)
    return APSConnector(facility="APS", facility_endpoint="https://lambda-api.aps.anl.gov/", seguid_algorithm=seguid_algorithm)
