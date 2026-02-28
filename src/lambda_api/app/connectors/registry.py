from __future__ import annotations

from typing import Callable, Dict

from lambda_api.app.connectors.base import FacilityConnector, FacilityConnectorProtocol

ConnectorFactory = Callable[[], FacilityConnector]

_registry: Dict[str, ConnectorFactory] = {}


def register_connector(name: str, factory: ConnectorFactory) -> None:
    _registry[name] = factory


def get_connector(name: str) -> FacilityConnector:
    try:
        connector = _registry[name]()
    except KeyError as exc:
        raise KeyError(f"Unknown connector '{name}'. Registered: {sorted(_registry)}") from exc

    if not isinstance(connector, FacilityConnectorProtocol):
        raise TypeError(
            f"Connector '{name}' does not satisfy FacilityConnectorProtocol. "
            "Implement search(), health(), get_image(), and get_image_shape()."
        )
    return connector
