"""Simple, grounded RAG pipeline over a single PDF using ChromaDB and Gemini."""

import json
import os
from pathlib import Path
import urllib.request

import chromadb
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
from dotenv import load_dotenv
from google import genai
from pypdf import PdfReader

load_dotenv()

CHROMA_DIR = os.getenv("CHROMA_DIR", "chroma_db")
COLLECTION_NAME = os.getenv("COLLECTION_NAME", "pdf_rag")
CHAT_MODEL = os.getenv("CHAT_MODEL", "gemini-3.5-flash-lite")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "200"))

SYSTEM_PROMPT = (
    "You are a strict document QA assistant. Answer the user's question using ONLY "
    "the provided context excerpts from the PDF.\n"
    "Rules:\n"
    "1. Do not use any external knowledge, prior knowledge, or assumptions.\n"
    "2. If the answer is unavailable or not explicitly stated in the provided context, "
    "reply with ONLY this exact string and nothing else: [not found]\n"
    "3. Keep the answer concise, accurate, and faithful to the exact numbers, "
    "timeframes, and conditions in the context."
)

_COLLECTION_CACHE = {}
_EMBED_FN = None


def _generate_answer(prompt: str) -> str:
    """Call Gemini (primary + backup key), falling back to OpenAI if configured."""
    last_err = None
    seen_keys = set()
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY_BACKUP"):
        key = os.getenv(env_name)
        if not key or key in seen_keys:
            continue
        seen_keys.add(key)
        try:
            client = genai.Client(api_key=key)
            resp = client.interactions.create(
                model=CHAT_MODEL,
                system_instruction=SYSTEM_PROMPT,
                input=prompt,
                generation_config={"temperature": 0.0},
                store=False,
            )
            return (resp.output_text or "").strip()
        except Exception as exc:
            last_err = exc

    openai_key = os.getenv("OPENAI_API_KEY")
    if openai_key:
        payload = json.dumps({
            "model": OPENAI_MODEL,
            "temperature": 0.0,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        }).encode("utf-8")
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=payload,
            headers={
                "Authorization": f"Bearer {openai_key}",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return (data["choices"][0]["message"]["content"] or "").strip()

    if last_err:
        raise last_err
    raise RuntimeError("Missing GEMINI_API_KEY or OPENAI_API_KEY in .env or environment.")


def _get_embed_fn() -> DefaultEmbeddingFunction:
    global _EMBED_FN
    if _EMBED_FN is None:
        _EMBED_FN = DefaultEmbeddingFunction()
    return _EMBED_FN


def _resolve_pdf_path(pdf_path: str | None = None) -> Path:
    candidate = pdf_path or os.getenv("PDF_PATH")
    if candidate:
        path = Path(candidate)
        if path.is_file():
            return path.resolve()
        raise FileNotFoundError(f"PDF not found at: {path}")

    pdfs = sorted(Path(".").glob("*.pdf")) + sorted(Path("data").glob("*.pdf"))
    if len(pdfs) == 1:
        return pdfs[0].resolve()
    if not pdfs:
        raise FileNotFoundError("No PDF found. Set PDF_PATH in .env or place one PDF in data/.")
    raise ValueError(f"Multiple PDFs found ({[str(p) for p in pdfs]}). Set PDF_PATH in .env.")


def load_pdf(pdf_path: Path) -> list[dict]:
    """Extract non-empty text per page (1-indexed) from a PDF."""
    reader = PdfReader(str(pdf_path))
    pages = []
    for page_num, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append({"page": page_num, "text": text})
    if not pages:
        raise ValueError(f"No extractable text found in {pdf_path}.")
    return pages


def chunk_pages(
    pages: list[dict], chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP
) -> list[dict]:
    """Split page text into overlapping chunks while avoiding mid-word cuts."""
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    chunks = []
    for page in pages:
        text = " ".join(page["text"].split())
        start = 0
        chunk_idx = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            if end < len(text):
                space = text.rfind(" ", start + chunk_size // 2, end)
                if space != -1:
                    end = space
            piece = text[start:end].strip()
            if piece:
                chunks.append({
                    "id": f"p{page['page']}_c{chunk_idx}",
                    "page": page["page"],
                    "text": piece,
                })
                chunk_idx += 1
            if end >= len(text):
                break
            start = max(end - overlap, start + 1)
    return chunks


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Generate local dense vector embeddings for text chunks or queries."""
    ef = _get_embed_fn()
    return [list(map(float, vec)) for vec in ef(texts)]


def get_collection(
    pdf_path: str | None = None, force_reindex: bool = False
) -> chromadb.Collection:
    """Load persisted ChromaDB collection, or ingest the PDF once and persist it."""
    chroma_client = chromadb.PersistentClient(path=CHROMA_DIR)
    resolved_path = _resolve_pdf_path(pdf_path)
    existing_names = {c.name for c in chroma_client.list_collections()}

    if COLLECTION_NAME in existing_names:
        existing = chroma_client.get_collection(name=COLLECTION_NAME)
        if (
            not force_reindex
            and existing.count() > 0
            and (existing.metadata or {}).get("source_pdf") == str(resolved_path)
        ):
            return existing
        chroma_client.delete_collection(name=COLLECTION_NAME)

    collection = chroma_client.create_collection(
        name=COLLECTION_NAME,
        metadata={"source_pdf": str(resolved_path), "hnsw:space": "cosine"},
    )

    pages = load_pdf(resolved_path)
    chunks = chunk_pages(pages)
    embeddings = embed_texts([c["text"] for c in chunks])

    collection.add(
        ids=[c["id"] for c in chunks],
        documents=[c["text"] for c in chunks],
        metadatas=[{"page": c["page"], "chunk_id": c["id"]} for c in chunks],
        embeddings=embeddings,
    )
    return collection


def answer(question: str, top_k: int = 3) -> dict:
    """Returns {"answer": <str>, "sources": [<page_or_chunk_id>, ...]}"""
    if not question or not question.strip():
        return {"answer": "[not found]", "sources": []}

    cache_key = os.path.abspath(CHROMA_DIR)
    collection = _COLLECTION_CACHE.get(cache_key)
    if collection is None:
        collection = get_collection()
        _COLLECTION_CACHE[cache_key] = collection

    query_vec = embed_texts([question.strip()])[0]

    n_results = min(top_k, collection.count())
    if n_results == 0:
        return {"answer": "[not found]", "sources": []}

    results = collection.query(
        query_embeddings=[query_vec],
        n_results=n_results,
        include=["documents", "metadatas"],
    )

    docs = results["documents"][0] if results.get("documents") else []
    metas = results["metadatas"][0] if results.get("metadatas") else []
    if not docs:
        return {"answer": "[not found]", "sources": []}

    context_blocks = []
    sources = []
    for doc, meta in zip(docs, metas):
        ref = f"Page {meta['page']} ({meta['chunk_id']})"
        context_blocks.append(f"[{ref}]\n{doc}")
        if ref not in sources:
            sources.append(ref)

    prompt = (
        "Context:\n"
        + "\n\n---\n\n".join(context_blocks)
        + f"\n\nQuestion: {question.strip()}"
    )
    text = _generate_answer(prompt)
    if not text or text.rstrip(".") == "[not found]":
        return {"answer": "[not found]", "sources": []}

    return {"answer": text, "sources": sources}


ASSESSMENT_QUESTIONS = [
    "What is the cliff period and total vesting schedule for Employee Stock Ownership Plans (ESOPs) granted to Band-3 engineers?",
    "Which items are listed on the 4th-floor cafeteria lunch menu for this Friday?",
    "What is the maximum daily hotel-lodging reimbursement limit, in USD, for employee business travel to Tier-1 international cities?",
    "How many weeks of paid paternity leave are full-time employees entitled to, and within what period after the child's birth must the leave be taken?",
    "What annual percentage rate (APR) is charged on NovaPay's consumer gold credit card?",
]


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        print(answer(" ".join(sys.argv[1:])))
    else:
        col = get_collection()
        print(f"ChromaDB collection '{COLLECTION_NAME}' ready ({col.count()} chunks persisted in '{CHROMA_DIR}/').\n")
        for i, q in enumerate(ASSESSMENT_QUESTIONS, 1):
            res = answer(q)
            print(f"Q{i}: {q}")
            print(f"Answer : {res['answer']}")
            print(f"Sources: {res['sources']}\n")
