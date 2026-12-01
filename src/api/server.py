"""Stdlib JSON API + dashboard. Runs without FastAPI/Streamlit installs."""

from __future__ import annotations

import argparse
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv
from sqlalchemy.orm import Session

from api.schemas import ApiError
from api import services
from database.connection import make_engine
from observability.logging import configure_logging, get_logger, new_request_id


LOG = get_logger("api.server")


def project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "pyproject.toml").exists():
            return parent
    return Path.cwd()


class FinSightHandler(BaseHTTPRequestHandler):
    engine = None
    dashboard_html = ""

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        # Structured request logs are emitted from _send / handlers.
        return

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length > 50_000:
            raise ApiError(413, "payload_too_large", "Request body exceeds 50 KB.")
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ApiError(400, "invalid_json", "Body must be JSON.") from exc

    def _send(
        self,
        status: int,
        payload: dict | list | str,
        content_type: str = "application/json",
        *,
        request_id: str | None = None,
        started: float | None = None,
    ) -> None:
        if isinstance(payload, (dict, list)):
            body = json.dumps(payload, default=str).encode("utf-8")
        else:
            body = str(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Request-Id")
        if request_id:
            self.send_header("X-Request-Id", request_id)
        self.end_headers()
        self.wfile.write(body)
        if request_id is not None and started is not None:
            LOG.info(
                "request completed",
                extra={
                    "request_id": request_id,
                    "method": self.command,
                    "path": self.path.split("?", 1)[0],
                    "status": status,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                },
            )

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._send(204, "", request_id=new_request_id(), started=time.perf_counter())

    def do_GET(self) -> None:  # noqa: N802
        request_id = self.headers.get("X-Request-Id") or new_request_id()
        started = time.perf_counter()
        try:
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            query = {key: values[0] for key, values in parse_qs(parsed.query).items()}
            if path in {"/", "/dashboard"}:
                self._send(
                    200,
                    self.dashboard_html,
                    "text/html; charset=utf-8",
                    request_id=request_id,
                    started=started,
                )
                return
            with Session(self.engine) as session:
                if path == "/api/v1/health":
                    self._send(200, services.health(session), request_id=request_id, started=started)
                    return
                if path == "/api/v1/ready":
                    self._send(200, services.readiness(session), request_id=request_id, started=started)
                    return
                if path == "/api/v1/metrics":
                    self._send(
                        200,
                        services.metrics_snapshot(session),
                        request_id=request_id,
                        started=started,
                    )
                    return
                if path == "/api/v1/companies":
                    self._send(200, services.companies(session), request_id=request_id, started=started)
                    return
                if path.startswith("/api/v1/companies/") and path.endswith("/financials"):
                    ticker = path.split("/")[4]
                    self._send(
                        200,
                        services.company_financials(
                            session,
                            ticker,
                            period=query.get("period", "2024"),
                            statement=query.get("statement", "income"),
                            as_of=query.get("as_of"),
                        ),
                        request_id=request_id,
                        started=started,
                    )
                    return
                if path.startswith("/api/v1/companies/") and path.endswith("/ratios"):
                    ticker = path.split("/")[4]
                    periods = query.get("periods", "2024,2025").split(",")
                    metrics = query.get("metrics")
                    self._send(
                        200,
                        services.company_trends(
                            session,
                            ticker,
                            periods=periods,
                            metrics=None if not metrics else metrics.split(","),
                            as_of=query.get("as_of"),
                        ),
                        request_id=request_id,
                        started=started,
                    )
                    return
                if path.startswith("/api/v1/companies/") and path.endswith("/series"):
                    ticker = path.split("/")[4]
                    periods = [int(value) for value in query.get("periods", "2021,2022,2023,2024,2025").split(",")]
                    self._send(
                        200,
                        services.metric_series(
                            session,
                            ticker=ticker,
                            metric=query.get("metric", "revenue"),
                            periods=periods,
                        ),
                        request_id=request_id,
                        started=started,
                    )
                    return
                if path == "/api/v1/filings":
                    self._send(
                        200,
                        services.list_filings(
                            session,
                            ticker=query.get("ticker"),
                            form=query.get("form"),
                            limit=int(query.get("limit", "50")),
                        ),
                        request_id=request_id,
                        started=started,
                    )
                    return
                if path.startswith("/api/v1/filings/"):
                    filing_id = int(path.rsplit("/", 1)[-1])
                    self._send(
                        200,
                        services.filing_detail(session, filing_id),
                        request_id=request_id,
                        started=started,
                    )
                    return
            raise ApiError(404, "not_found", f"No route for {path}")
        except ApiError as exc:
            LOG.warning(
                "request rejected",
                extra={
                    "request_id": request_id,
                    "method": self.command,
                    "path": self.path.split("?", 1)[0],
                    "status": exc.status_code,
                    "error_code": exc.code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                },
            )
            self._send(exc.status_code, exc.to_dict(), request_id=request_id, started=started)
        except Exception as exc:  # noqa: BLE001
            LOG.exception(
                "request failed",
                extra={
                    "request_id": request_id,
                    "method": self.command,
                    "path": self.path.split("?", 1)[0],
                    "status": 500,
                    "error_code": "internal_error",
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                },
            )
            self._send(
                500,
                {"error": {"code": "internal_error", "message": str(exc)}},
                request_id=request_id,
                started=started,
            )

    def do_POST(self) -> None:  # noqa: N802
        request_id = self.headers.get("X-Request-Id") or new_request_id()
        started = time.perf_counter()
        try:
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/")
            payload = self._read_json()
            with Session(self.engine) as session:
                if path == "/api/v1/chat":
                    result = services.chat(session, payload)
                    LOG.info(
                        "chat completed",
                        extra={
                            "request_id": request_id,
                            "method": "POST",
                            "path": path,
                            "status": 200,
                            "intent": result.get("intent"),
                            "tools": result.get("tools_used"),
                            "verification_status": result.get("verification_status"),
                            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                        },
                    )
                    self._send(200, result, request_id=request_id, started=started)
                    return
                if path == "/api/v1/compare":
                    self._send(
                        200,
                        services.compare(session, payload),
                        request_id=request_id,
                        started=started,
                    )
                    return
                if path == "/api/v1/search":
                    self._send(
                        200,
                        services.search(session, payload),
                        request_id=request_id,
                        started=started,
                    )
                    return
            raise ApiError(404, "not_found", f"No route for {path}")
        except ApiError as exc:
            self._send(exc.status_code, exc.to_dict(), request_id=request_id, started=started)
        except Exception as exc:  # noqa: BLE001
            LOG.exception("request failed", extra={"request_id": request_id, "status": 500})
            self._send(
                500,
                {"error": {"code": "internal_error", "message": str(exc)}},
                request_id=request_id,
                started=started,
            )


def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    root = project_root()
    load_dotenv(root / ".env")
    configure_logging()
    engine = make_engine()
    html_path = root / "app" / "dashboard.html"
    FinSightHandler.engine = engine
    FinSightHandler.dashboard_html = html_path.read_text(encoding="utf-8")
    server = ThreadingHTTPServer((host, port), FinSightHandler)
    LOG.info("FinSight API + dashboard listening on http://%s:%s/dashboard", host, port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOG.info("Stopping server")
    finally:
        server.server_close()
        engine.dispose()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Serve the FinSight API and dashboard.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    serve(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
