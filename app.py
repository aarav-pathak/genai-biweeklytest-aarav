"""Minimal stdlib web server exposing rag.answer() and serving index.html."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path

import rag

INDEX_HTML = Path(__file__).with_name("index.html")


class RagHandler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            html_bytes = INDEX_HTML.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html_bytes)))
            self.end_headers()
            self.wfile.write(html_bytes)
            return

        if self.path == "/api/info":
            try:
                col = rag.get_collection()
                source_pdf = Path((col.metadata or {}).get("source_pdf", "novapay_global_hr_manual_50p.pdf")).name
                self._send_json(200, {
                    "pdf": source_pdf,
                    "chunks": col.count(),
                    "questions": rag.ASSESSMENT_QUESTIONS,
                })
            except Exception as exc:
                self._send_json(500, {"error": str(exc)})
            return

        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        if self.path != "/api/ask":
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
