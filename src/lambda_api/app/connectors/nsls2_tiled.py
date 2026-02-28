from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from typing import List, Optional
from urllib.error import URLError
from urllib.parse import urljoin
from urllib.request import urlopen

import matplotlib
import matplotlib.colors as mcolors
import numpy as np

from lambda_api.app.config import get_settings
from lambda_api.app.connectors.base import FacilityConnector
from lambda_api.app.models import ExperimentResult, HealthResponse, PIInfo, SearchFilters

matplotlib.use("Agg")
import matplotlib.pyplot as plt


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
        if self._config.api_key:
            return from_uri(self._config.uri, api_key=self._config.api_key)
        else:
            return from_uri(self._config.uri)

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
                Key,
                In,
                Eq,
                FullText,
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

    def _record_to_result(self, node) -> ExperimentResult:
        try:
            from bluesky_tiled_plugins.clients.bluesky_run import BlueskyRun
        except ImportError as exc:
            raise RuntimeError(
                "bluesky_tiled_plugins is not installed. Install with `pip install bluesky-tiled-plugin` to use the NSLS-II connector."
            ) from exc
        node: BlueskyRun
        record_metadata = node.metadata
        keys = self._config.metadata_key_map

        def _get_value(metadata: dict, key_path: str, default: object = None) -> object:
            current: object = metadata
            for part in key_path.split("."):
                if part not in current:
                    return default
                current = current[part]
            return current

        pi_value = _get_value(record_metadata, keys["PI"], {})
        pi_info = PIInfo(**pi_value) if isinstance(pi_value, dict) and pi_value else pi_value
        creation_date = datetime.fromtimestamp(_get_value(record_metadata, keys["creation_date"]))

        return ExperimentResult(
            experiment_id=_get_value(record_metadata, keys["experiment_id"]),
            pid=str(_get_value(record_metadata, keys["pid"])),
            # facility=_get_value(record_metadata, keys["facility"]),
            facility="nsls2",
            facility_endpoint=node.uri,
            is_public=_get_value(record_metadata, keys["is_public"]),
            seguid=_get_value(record_metadata, keys["seguid"]),
            protein_name=_get_value(record_metadata, keys["protein_name"]),
            technique=_get_value(record_metadata, keys["technique"]),
            instrument=_get_value(record_metadata, keys["instrument"]),
            creation_date=creation_date.isoformat(),
            size=_get_value(record_metadata, keys["size"]),
            PI=pi_info,
        )

    def search(self, filters: SearchFilters) -> List[ExperimentResult]:
        queries = self._build_queries(filters)

        experiments: List[ExperimentResult] = []
        for root in self._root_nodes():
            # Apply each query as a chained search call on the returned client tree.
            results = root
            for query in queries:
                results = results.search(query)

            print(root)
            for _, node in results.items():
                # metadata = getattr(node, "metadata", None) or {}
                # TODO: Adjust for nested metadata structure if needed.
                result = self._record_to_result(node)
                # result.facility = "NSLS2"
                experiments.append(result)

        return experiments

    def get_image(self, experiment_id: str, image_number: int) -> Optional[dict[str, object]]:
        c = self._client()
        subtrees = self._config.subtrees or [""]

        for subtree in subtrees:
            subtree_prefix = subtree.strip("/")
            image_path = (
                f"{subtree_prefix}/{experiment_id}/primary/eiger_image"
                if subtree_prefix
                else f"{experiment_id}/primary/eiger_image"
            )
            try:
                array_like = c[image_path][image_number]
            except Exception:
                continue

            if hasattr(array_like, "read"):
                array_like = array_like.read()
            array = np.asarray(array_like)
            if array.size == 0 or array.ndim < 2:
                return None
            image_bytes = self._array_to_png_bytes(array)
            if image_bytes is None:
                return None
            height = int(array.shape[-2])
            width = int(array.shape[-1])
            return {
                "image_bytes": image_bytes,
                "mime": "image/png",
                "width": width,
                "height": height,
            }

        return None

    def get_image_shape(self, experiment_id: str) -> Optional[tuple[int, int, int]]:
        c = self._client()
        subtrees = self._config.subtrees or [""]

        for subtree in subtrees:
            subtree_prefix = subtree.strip("/")
            image_path = (
                f"{subtree_prefix}/{experiment_id}/primary/eiger_image"
                if subtree_prefix
                else f"{experiment_id}/primary/eiger_image"
            )
            try:
                shape = c[image_path].shape
            except Exception:
                continue

            if not shape or len(shape) != 3:
                return None
            return int(shape[0]), int(shape[1]), int(shape[2])

        return None

    def _array_to_png_bytes(self, array: np.ndarray) -> Optional[bytes]:
        array = np.asarray(array, dtype=float)
        positive = array[array > 0]
        if positive.size == 0:
            return None

        figure, axis = plt.subplots(figsize=(6, 6), dpi=120)
        try:
            axis.imshow(array, norm=mcolors.LogNorm())
            axis.axis("off")
            buffer = BytesIO()
            figure.savefig(buffer, format="png", bbox_inches="tight", pad_inches=0)
        finally:
            plt.close(figure)

        return buffer.getvalue()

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
    return NSLS2TiledConnector(config, "NSLS2", facility_endpoint, seguid_algorithm)
