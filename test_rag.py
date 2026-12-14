"""Minimal verification checks for chunking, persistence, and answer() contract."""

import tempfile
from unittest.mock import MagicMock, patch

import rag


def run_checks() -> None:
    pages = [{"page": 1, "text": "Band-3 engineers have a 1-year cliff. " * 20}]
    small_chunks = rag.chunk_pages(pages, chunk_size=200, overlap=50)
    assert len(small_chunks) > 1
    assert small_chunks[0]["id"] == "p1_c0"
    default_chunks = rag.chunk_pages(pages)

    fake_client = MagicMock()
    fake_client.interactions.create.return_value = MagicMock(output_text="1-year cliff.")

    with tempfile.TemporaryDirectory() as tmp:
        rag.CHROMA_DIR = tmp
        rag._COLLECTION_CACHE.clear()

        with (
            patch("rag._get_genai_client", return_value=fake_client),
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

            fake_client.interactions.create.return_value = MagicMock(output_text="[not found]")
            missing = rag.answer("What is the cafeteria menu?")
            assert missing == {"answer": "[not found]", "sources": []}

    print("All RAG checks passed.")


if __name__ == "__main__":
    run_checks()
