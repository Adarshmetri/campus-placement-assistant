import argparse
import json
import math
from contextlib import closing
from datetime import date
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from . import database, rag

STATIC = Path(__file__).resolve().parent / "static"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


def parse_filters(query: str, default_as_of: date) -> dict:
    values = parse_qs(query, max_num_fields=12)
    if any(len(items) != 1 for items in values.values()):
        raise ValueError("Provide each filter once.")
    fields = {key: items[0].strip() for key, items in values.items()}
    raw_cgpa = fields.get("cgpa")
    cgpa = float(raw_cgpa) if raw_cgpa else None
    if cgpa is not None and (not math.isfinite(cgpa) or not 0 <= cgpa <= 10):
        raise ValueError("Enter a CGPA between 0 and 10.")
    try:
        as_of = date.fromisoformat(fields["as_of"]) if fields.get("as_of") else default_as_of
        closing_by = date.fromisoformat(fields["closing_by"]) if fields.get("closing_by") else None
    except ValueError:
        raise ValueError("Use a valid date for the application deadline.") from None
    return {"branch": fields.get("branch") or None, "cgpa": cgpa, "as_of": as_of,
            "closing_by": closing_by, "include_closed": fields.get("include_closed") == "1"}


class PlacementServer(ThreadingHTTPServer):
    def __init__(self, port: int, db_path: Path, *, model: str | None,
                 top_k: int, temperature: float, demo_date: date):
        super().__init__(("127.0.0.1", port), PlacementHandler)
        self.db_path = db_path
        self.model = model
        self.top_k = top_k
        self.temperature = temperature
        self.demo_date = demo_date


class PlacementHandler(BaseHTTPRequestHandler):
    server: PlacementServer

    def send_bytes(self, status: HTTPStatus, mime_type: str, payload: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", mime_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(payload)

    def send_json(self, status: HTTPStatus, payload: dict) -> None:
        self.send_bytes(status, "application/json; charset=utf-8",
                        json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        if url.path in ASSETS:
            filename, mime_type = ASSETS[url.path]
            self.send_bytes(HTTPStatus.OK, mime_type, (STATIC / filename).read_bytes())
            return
        if url.path == "/api/meta":
            with closing(database.connect(self.server.db_path)) as connection:
                options = database.branches(connection)
            self.send_json(HTTPStatus.OK, {"branches": options,
                           "as_of": self.server.demo_date.isoformat(),
                           "generation_enabled": bool(self.server.model)})
            return
        if url.path != "/api/drives":
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "Page not found."})
            return
        try:
            filters = parse_filters(url.query, self.server.demo_date)
        except ValueError as error:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        with closing(database.connect(self.server.db_path)) as connection:
            drives = database.find_drives(connection, **filters)
        self.send_json(HTTPStatus.OK, {"drives": drives})

    def do_POST(self) -> None:
        if self.path != "/api/ask":
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "Page not found."})
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Send a JSON request."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 8192:
                raise ValueError
            data = json.loads(self.rfile.read(length))
            drive_id = data["drive_id"]
            question = data["question"]
            if type(drive_id) is not int or not 1 <= drive_id <= 2**63 - 1:
                raise ValueError
            if not isinstance(question, str) or not 1 <= len(question.strip()) <= 500:
                raise ValueError
            question = question.strip()
        except (ValueError, KeyError, TypeError):
            self.send_json(HTTPStatus.BAD_REQUEST,
                           {"error": "Choose a drive and enter a question up to 500 characters."})
            return
        with closing(database.connect(self.server.db_path)) as connection:
            exists = connection.execute("SELECT 1 FROM drives WHERE id = ?", (drive_id,)).fetchone()
            if not exists:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "That drive could not be found."})
                return
            sources = database.retrieve(connection, drive_id, question, self.server.top_k)
        result = rag.answer_question(question, sources, model=self.server.model,
                                     temperature=self.server.temperature)
        self.send_json(HTTPStatus.OK, result)

    def log_message(self, _format: str, *args) -> None:
        # Avoid logging query parameters or question text.
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local Campus Placement Assistant.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--demo-date", type=date.fromisoformat, default=database.campus_today())
    parser.add_argument("--model", help="Name of a model already available in local Ollama")
    parser.add_argument("--top-k", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--temperature", type=float, default=0.1)
    args = parser.parse_args()
    if not 0 <= args.temperature <= 1:
        parser.error("--temperature must be between 0 and 1")
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")

    with TemporaryDirectory(prefix="campus-placement-") as directory:
        path = Path(directory) / "placement.sqlite3"
        database.seed(path, args.demo_date)
        with PlacementServer(args.port, path, model=args.model, top_k=args.top_k,
                             temperature=args.temperature, demo_date=args.demo_date) as server:
            print(f"Campus Placement Assistant: http://127.0.0.1:{server.server_port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
