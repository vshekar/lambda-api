from __future__ import annotations

import argparse
import os
import sys

import uvicorn

from lambda_api.app.config import CONFIG_ENV_VAR


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the LAMBDA API server.")
    parser.add_argument("--config", help="Path to the YAML config file.")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind.")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind.")
    parser.add_argument("--log-level", default="info", help="Uvicorn log level.")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload.")
    args = parser.parse_args(argv)

    if not args.config:
        print("Config file required. Provide --config.", file=sys.stderr)
        return 2

    os.environ[CONFIG_ENV_VAR] = args.config
    uvicorn.run(
        "lambda_api.app.main:app",
        host=args.host,
        port=args.port,
        log_level=args.log_level,
        reload=args.reload,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
