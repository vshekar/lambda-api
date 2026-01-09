from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional
from urllib.error import URLError
from urllib.parse import urljoin
from urllib.request import urlopen

from lambda_api.app.config import get_settings
from lambda_api.app.connectors.base import FacilityConnector
from lambda_api.app.models import ExperimentResult, HealthResponse, PIInfo, SearchFilters


@dataclass(frozen=True)
class TiledQueryConfig:
    uri: str
    api_key: Optional[str]
    subtrees: List[str]
    metadata_key_map: dict


def _default_key_map() -> dict:
    settings = get_settings()
    if settings.nsls2_tiled:
        return dict(settings.nsls2_tiled.metadata_key_map)
    return {}


class NSLS2TiledConnector(FacilityConnector):
    def __init__(
        self, config: TiledQueryConfig, facility: str, facility_endpoint: str, seguid_algorithm: str
    ) -> None:
        self._config = config
        self._facility = facility
        self._facility_endpoint = facility_endpoint
        self._seguid_algorithm = seguid_algorithm

    def _client(self):
        # Lazy import so environments without tiled still start for other connectors.
        try:
            from tiled.client import from_uri
        except ImportError as exc:
            raise RuntimeError(
                "tiled is not installed. Install with `pip install tiled` to use the NSLS-II connector."
            ) from exc

        return from_uri(self._config.uri, api_key=self._config.api_key)

    def _root_nodes(self):
        client = self._client()
        if not self._config.subtrees:
            return [client]

        roots = []
        for subtree in self._config.subtrees:
            node = client
            for part in subtree.split("/"):
                if not part:
                    continue
                node = node[part]
            roots.append(node)
        return roots

    def _build_queries(self, filters: SearchFilters):
        try:
            from tiled.queries import (
                FullText,
                Key,
                In,
                Eq,
            )
        except ImportError as exc:
            raise RuntimeError(
                "tiled is not installed. Install with `pip install tiled` to use the NSLS-II connector."
            ) from exc

        keys = self._config.metadata_key_map
        queries = []
        if filters.protein_name:
            queries.append(FullText(filters.protein_name))
        if filters.technique:
            queries.append(In(keys["technique"], filters.technique))
        if filters.facility:
            queries.append(In(keys["facility"], filters.facility))
        if filters.instrument:
            queries.append(FullText(filters.instrument))
        if filters.is_public is not None:
            queries.append(Eq(keys["is_public"], filters.is_public))
        if filters.seguid:
            queries.append(In(keys["seguid"], filters.seguid))
        if filters.creation_date_start:
            queries.append(
                Key(keys["creation_date_query"]) > filters.creation_date_start.timestamp()
            )
        if filters.creation_date_end:
            queries.append(
                Key(keys["creation_date_query"]) < filters.creation_date_end.timestamp()
            )

        return queries

    def _record_to_result(self, record_metadata: dict) -> ExperimentResult:
        keys = self._config.metadata_key_map
        pi_value = record_metadata.get(keys["PI"], {})
        pi_info = PIInfo(**pi_value) if isinstance(pi_value, dict) else pi_value
        return ExperimentResult(
            experiment_id=record_metadata[keys["experiment_id"]],
            pid=record_metadata.get(keys["pid"]),
            facility=record_metadata[keys["facility"]],
            facility_endpoint=self._facility_endpoint,
            is_public=record_metadata[keys["is_public"]],
            seguid=record_metadata.get(keys["seguid"]),
            protein_name=record_metadata[keys["protein_name"]],
            technique=record_metadata[keys["technique"]],
            instrument=record_metadata[keys["instrument"]],
            creation_date=record_metadata[keys["creation_date"]],
            size=record_metadata.get(keys["size"]),
            PI=pi_info,
        )

    def search(self, filters: SearchFilters) -> List[ExperimentResult]:
        queries = self._build_queries(filters)

        experiments: List[ExperimentResult] = []
        for root in self._root_nodes():
            # The search API expects `client.search(*queries)` to return a client tree.
            if queries:
                results = root.search(*queries)
            else:
                results = root

            for _, node in results.items():
                metadata = getattr(node, "metadata", None) or {}
                # TODO: Adjust for nested metadata structure if needed.
                experiments.append(self._record_to_result(metadata))

        return experiments

    def health(self) -> HealthResponse:
        healthz_url = urljoin(self._config.uri.rstrip("/") + "/", "healthz")
        error = None
        status = "healthy"
        try:
            with urlopen(healthz_url, timeout=5) as response:
                if response.status != 200:
                    status = "unhealthy"
                    error = f"healthz returned {response.status}"
        except URLError as exc:
            status = "unhealthy"
            error = str(exc)

        return HealthResponse(
            status=status,
            facility=self._facility,
            api_version=get_settings().api_version,
            seguid_algorithm=self._seguid_algorithm,
            details={
                "data_source": {
                    "status": "tiled",
                    "error": error,
                    "uri": self._config.uri,
                    "healthz_url": healthz_url,
                }
            },
        )


def create_nsls2_tiled_connector(
    uri: str,
    api_key: Optional[str],
    subtrees: List[str],
    metadata_key_map: dict,
    facility: str,
    facility_endpoint: str,
    seguid_algorithm: str,
) -> NSLS2TiledConnector:
    config = TiledQueryConfig(
        uri=uri,
        api_key=api_key,
        subtrees=subtrees,
        metadata_key_map=metadata_key_map or _default_key_map(),
    )
    return NSLS2TiledConnector(config, facility, facility_endpoint, seguid_algorithm)
