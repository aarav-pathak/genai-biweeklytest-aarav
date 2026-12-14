"""Minimal stdlib web server exposing rag.answer() and serving the frontend."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path

import rag

ROOT_DIR = Path(__file__).resolve().parent
DIST_DIR = ROOT_DIR / "web" / "dist"
LEGACY_HTML = ROOT_DIR / "index.html"


class RagHandler(BaseHTTPRequestHandler):
    def _cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self._cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path) -> None:
        data = path.read_bytes()
        mime, _ = mimetypes.guess_type(str(path))
        self.send_response(200)
        self._cors_headers()
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors_headers()
        self.end_headers()

    def do_GET(self) -> None:
        route = self.path.split("?", 1)[0]
        if route == "/api/info":
            try:
                col = rag.get_collection()
                source_pdf = Path(
                    (col.metadata or {}).get("source_pdf", "novapay_global_hr_manual_50p.pdf")
                ).name
                self._send_json(200, {
                    "pdf": source_pdf,
                    "chunks": col.count(),
                    "questions": rag.ASSESSMENT_QUESTIONS,
                })
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
            return

        if DIST_DIR.is_dir():
            rel = "index.html" if route in ("/", "/index.html") else route.lstrip("/")
            candidate = (DIST_DIR / rel).resolve()
            if candidate.is_file() and candidate.is_relative_to(DIST_DIR.resolve()):
                self._send_file(candidate)
                return
            if (DIST_DIR / "index.html").is_file() and not route.startswith("/api/"):
                self._send_file(DIST_DIR / "index.html")
                return

        if route in ("/", "/index.html") and LEGACY_HTML.is_file():
            self._send_file(LEGACY_HTML)
            return

        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        if self.path.split("?", 1)[0] != "/api/ask":
            self._send_json(404, {"error": "Not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._send_json(400, {"error": "Invalid JSON body"})
            return

        question = data.get("question", "")
        if not isinstance(question, str) or not question.strip():
            self._send_json(400, {"error": "Field 'question' must be a non-empty string"})
            return

        try:
            result = rag.answer(question.strip())
            self._send_json(200, result)
        except Exception as exc:
            self._send_json(500, {"error": str(exc)})

    def log_message(self, format: str, *args) -> None:
        return


def main() -> None:
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    rag.get_collection()
    server = ThreadingHTTPServer((host, port), RagHandler)
    print(f"Serving NovaPay HR RAG at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
