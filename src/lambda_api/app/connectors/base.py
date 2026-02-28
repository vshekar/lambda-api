from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Protocol, Tuple, runtime_checkable

from lambda_api.app.models import ExperimentResult, HealthResponse, SearchFilters


@runtime_checkable
class FacilityConnectorProtocol(Protocol):
    def search(self, filters: SearchFilters) -> List[ExperimentResult]:
        ...

    def health(self) -> HealthResponse:
        ...

    def get_image(self, experiment_id: str, image_number: int) -> Optional[Dict[str, Any]]:
        ...

    def get_image_shape(self, experiment_id: str) -> Optional[Tuple[int, int, int]]:
        ...


class FacilityConnector(ABC):
    @abstractmethod
    def search(self, filters: SearchFilters) -> List[ExperimentResult]:
        raise NotImplementedError

    @abstractmethod
    def health(self) -> HealthResponse:
        raise NotImplementedError

    @abstractmethod
    def get_image(self, experiment_id: str, image_number: int) -> Optional[Dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def get_image_shape(self, experiment_id: str) -> Optional[Tuple[int, int, int]]:
        raise NotImplementedError
