"""Minimal verification checks for chunking, persistence, fallback, and answer()."""

import json
import os
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import MagicMock, patch

import app
import rag


def run_checks() -> None:
    pages = [{"page": 1, "text": "Band-3 engineers have a 1-year cliff. " * 20}]
    small_chunks = rag.chunk_pages(pages, chunk_size=200, overlap=50)
    assert len(small_chunks) > 1
    assert small_chunks[0]["id"] == "p1_c0"
    default_chunks = rag.chunk_pages(pages)

    with tempfile.TemporaryDirectory() as tmp:
        rag.CHROMA_DIR = tmp
        rag._COLLECTION_CACHE.clear()

        with (
            patch("rag._generate_answer", return_value="1-year cliff."),
            patch("rag._resolve_pdf_path", return_value="dummy.pdf"),
            patch("rag.load_pdf", return_value=pages),
        ):
            res = rag.answer("What is the cliff?")
            assert res["answer"] == "1-year cliff."
            assert res["sources"] and res["sources"][0].startswith("Page 1")

            # Verify persisted DB reloads without calling load_pdf again
            rag._COLLECTION_CACHE.clear()
            with patch("rag.load_pdf", side_effect=AssertionError("Should not re-ingest")):
                col = rag.get_collection()
                assert col.count() == len(default_chunks)

        with (
            patch("rag._generate_answer", return_value="[not found]"),
            patch("rag._resolve_pdf_path", return_value="dummy.pdf"),
        ):
            missing = rag.answer("What is the cafeteria menu?")
            assert missing == {"answer": "[not found]", "sources": []}

    # Verify Gemini failure falls back to OpenAI cleanly
    fake_resp = MagicMock()
    fake_resp.read.return_value = json.dumps(
        {"choices": [{"message": {"content": "Fallback answer."}}]}
    ).encode("utf-8")
    fake_resp.__enter__.return_value = fake_resp

    with (
        patch.dict(os.environ, {"GEMINI_API_KEY": "bad", "OPENAI_API_KEY": "sk-test"}, clear=True),
        patch("rag.genai.Client", side_effect=RuntimeError("Gemini down")),
        patch("rag.urllib.request.urlopen", return_value=fake_resp),
    ):
        assert rag._generate_answer("test") == "Fallback answer."

    # Verify HTTP server serves index.html, /api/info, and /api/ask
    fake_col = MagicMock()
    fake_col.count.return_value = 100
    fake_col.metadata = {"source_pdf": "novapay_global_hr_manual_50p.pdf"}
    server = ThreadingHTTPServer(("127.0.0.1", 0), app.RagHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with patch("rag.get_collection", return_value=fake_col):
            resp = urllib.request.urlopen(f"http://127.0.0.1:{port}/")
            html = resp.read().decode("utf-8")
            assert "NovaPay HR Manual" in html
            assert resp.headers.get("Access-Control-Allow-Origin") == "*"
            info = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/info").read())
            assert info["chunks"] == 100 and len(info["questions"]) == 5

        with patch("rag.answer", return_value={"answer": "$350 USD per night", "sources": ["Page 27 (p27_c0)"]}):
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/ask",
                data=json.dumps({"question": "Hotel cap?"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            ans = json.loads(urllib.request.urlopen(req).read())
            assert ans == {"answer": "$350 USD per night", "sources": ["Page 27 (p27_c0)"]}
    finally:
        server.shutdown()
        server.server_close()

    print("All RAG checks passed.")


if __name__ == "__main__":
    run_checks()
