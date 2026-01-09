from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Protocol, runtime_checkable

from lambda_api.app.models import ExperimentResult, HealthResponse, SearchFilters


@runtime_checkable
class FacilityConnectorProtocol(Protocol):
    def search(self, filters: SearchFilters) -> List[ExperimentResult]:
        ...

    def health(self) -> HealthResponse:
        ...


class FacilityConnector(ABC):
    @abstractmethod
    def search(self, filters: SearchFilters) -> List[ExperimentResult]:
        raise NotImplementedError

    @abstractmethod
    def health(self) -> HealthResponse:
        raise NotImplementedError
