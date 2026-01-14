from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List, Optional

import yaml
from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

API_VERSION = "0.1.0"
CONFIG_ENV_VAR = "LAMBDA_API_CONFIG"


class ControlledVocabConfig(BaseModel):
    facilities: List[str] = Field(default_factory=list)
    techniques: List[str] = Field(default_factory=list)


class NSLS2TiledConfig(BaseModel):
    uri: str = "https://tiled-demo.nsls2.bnl.gov"
    api_key: Optional[str] = ""
    subtrees: List[str] = Field(default_factory=list)
    metadata_key_map: Dict[str, str] = Field(
        default_factory=lambda: {
            "experiment_id": "experiment_id",
            "pid": "pid",
            "facility": "facility",
            "facility_endpoint": "facility_endpoint",
            "is_public": "is_public",
            "seguid": "seguid",
            "protein_name": "protein_name",
            "technique": "technique",
            "instrument": "instrument",
            "creation_date": "creation_date",
            "size": "size",
            "PI": "PI",
            "creation_date_query": "start.time",
        }
    )


class AppConfig(BaseSettings):
    api_version: str = API_VERSION
    facility_name: str = "ALS"
    facility_endpoint: str = "http://localhost:8000"
    seguid_algorithm: str = "SEGUID_v1"
    connectors: List[str] = Field(default_factory=lambda: ["in_memory"])
    controlled_vocabularies: ControlledVocabConfig = Field(default_factory=ControlledVocabConfig)
    nsls2_tiled: Optional[NSLS2TiledConfig] = None

    model_config = SettingsConfigDict(
        env_prefix="",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        def config_file_settings() -> Dict[str, object]:
            config_path = os.environ.get(CONFIG_ENV_VAR)
            if not config_path:
                raise RuntimeError(
                    "Config file required. Provide --config or set LAMBDA_API_CONFIG."
                )
            path = Path(config_path)
            if not path.exists():
                raise RuntimeError(f"Config file not found: {path}")
            with path.open("r", encoding="utf-8") as handle:
                data = yaml.safe_load(handle) or {}
            connectors = data.get("connectors") or []
            if "nsls2_tiled" not in connectors:
                data.pop("nsls2_tiled", None)
            return data

        return (
            init_settings,
            env_settings,
            config_file_settings,
            file_secret_settings,
        )

    @model_validator(mode="after")
    def _validate_connectors(self) -> "AppConfig":
        if "nsls2_tiled" in self.connectors and self.nsls2_tiled is None:
            raise ValueError("nsls2_tiled config is required when using the nsls2_tiled connector")
        return self


_settings: AppConfig | None = None


def get_settings() -> AppConfig:
    global _settings
    if _settings is None:
        _settings = AppConfig()
    return _settings
