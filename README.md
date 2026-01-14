# LAMBDA API

A FastAPI service for searching facility experiment metadata.

## Start the app

Prereqs: `pixi` installed.

```bash
pixi run serve
```

The server requires a config file path; `pixi run serve` provides it automatically.

By default, the API starts with the `in_memory` connector.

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
