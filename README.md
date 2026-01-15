# LAMBDA API

A FastAPI service for searching facility experiment metadata.

## Start the app

Prereqs: `pixi` installed.

```bash
pixi run serve
```

The server requires a config file path; `pixi run serve` provides it automatically.

By default, the API starts with the `in_memory` connector.

Run a dev server with overrides:

```bash
pixi run serve --config path/to/config.yaml --host 127.0.0.1 --port 8000 --log-level debug
```

## Add a connector

1) Add the connector name to `connectors` in `src/lambda_api/app/config.yaml`.
2) Add any connector-specific settings under its section (for example `nsls2_tiled`).
3) Register the connector in `src/lambda_api/app/main.py` if it is a new connector type.

Example (enable `nsls2_tiled`):

```yaml
connectors:
  - "in_memory"
  - "nsls2_tiled"

nsls2_tiled:
  uri: "https://tiled-demo.nsls2.bnl.gov"
  api_key: ""
  subtrees:
    - "amx"
```

## Write and test a connector

Use `src/lambda_api/app/connectors/in_memory.py` as a reference for connector structure. A connector should:

- implement `search(self, filters: SearchFilters) -> List[ExperimentResult]`
- implement `health(self) -> HealthResponse`
- provide a `create_<name>_connector(...)` factory

You can define your own connector settings block in the YAML config file. The block can be any shape you need; it does not have to match other connectors. Example:

```yaml
connectors:
  - "in_memory"
  - "my_connector"

my_connector:
  endpoint: "https://example.org"
  api_key: "..."
  feature_flags:
    - "fast_path"
```

To test your connector:

- add unit tests that call `search()` and `health()` with representative data
- run `pixi run test`
