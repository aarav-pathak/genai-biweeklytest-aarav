# genai-biweeklytest-aarav — NovaPay HR Policy RAG Assistant

A Retrieval-Augmented Generation (RAG) assistant that answers employee HR policy questions strictly from `novapay_global_hr_manual_50p.pdf` using ChromaDB and the Google Gemini API.

## RAG Architecture & Workflow

```text
novapay_global_hr_manual_50p.pdf (50 pages)
   │
   ▼  load_pdf() [pypdf]
Page-level text (pages 1–50)
   │
   ▼  chunk_pages() [chunk_size=1000, overlap=200]
100 overlapping chunks (p{page}_c{idx})
   │
   ▼  embed_texts() [all-MiniLM-L6-v2 ONNX]
384-dim dense embeddings
   │
   ▼  get_collection() [ChromaDB PersistentClient -> chroma_db/]
Persisted local vector store (reloaded without re-embedding)
   │
   ▼  answer(question) -> top-3 cosine similarity retrieval
Retrieved chunks + Page/Chunk IDs
   │
   ▼  Gemini (gemini-3.5-flash-lite, temperature=0.0, strict grounding)
{"answer": "...", "sources": ["Page X (pX_cY)", ...]}  or  {"answer": "[not found]", "sources": []}
```

## Technical Implementation

- **PDF Ingestion (`load_pdf` in `rag.py`)**: Reads `novapay_global_hr_manual_50p.pdf` page-by-page using `pypdf.PdfReader` and tracks 1-indexed page numbers.
- **Text Chunking (`chunk_pages` in `rag.py`)**: Normalizes whitespace and splits each page into overlapping chunks (`CHUNK_SIZE=1000`, `CHUNK_OVERLAP=200`), snapping boundaries to spaces to avoid splitting words. Each chunk receives a deterministic ID (`p{page}_c{idx}`).
- **Embedding Generation (`embed_texts` in `rag.py`)**: Generates 384-dimensional dense embeddings via ChromaDB's local `DefaultEmbeddingFunction` (`all-MiniLM-L6-v2`).
- **ChromaDB Persistence (`get_collection` in `rag.py`)**: Stores embeddings, documents, and `{page, chunk_id}` metadata in a local `chromadb.PersistentClient(path="chroma_db")` collection (`pdf_rag`, `hnsw:space: cosine`). Subsequent runs verify `source_pdf` metadata and reload existing vectors directly from disk without re-embedding.
- **Strict Grounding & `answer(question: str) -> dict`**: Retrieves the top-3 matching chunks, instructs `gemini-3.5-flash-lite` (`google-genai` Interactions API, `temperature=0.0`, with optional `GEMINI_API_KEY_BACKUP` and `OPENAI_API_KEY` `gpt-4o-mini` fallback) to answer using only retrieved excerpts, and returns `{"answer": "[not found]", "sources": []}` when the answer is absent from the PDF.
- **Environment Variables**: Secrets (`GEMINI_API_KEY`, optional `GEMINI_API_KEY_BACKUP` / `OPENAI_API_KEY`) and `PDF_PATH` are stored in `.env` (ignored by git; see `.env.example`).

## Setup & Usage

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # add your GEMINI_API_KEY
```

Run all five assessment questions in CLI:

```bash
python rag.py
```

Or start the web UI (`http://127.0.0.1:8000` — serves `web/dist` React/TypeScript/Tailwind UI with `AquariumPrompt`, or falls back to `index.html`):

```bash
python app.py
```

Frontend development (`web/` with Vite, React, TypeScript, Tailwind CSS, shadcn `src/components/ui/aquarium-prompt.tsx`):

```bash
cd web
npm install
npm run dev   # http://localhost:5173 (proxies /api to 127.0.0.1:8000)
npm run build # builds web/dist/ served by app.py
```

Or import the required function in Python:

```python
from rag import answer

result = answer("What is the maximum daily hotel-lodging reimbursement limit, in USD, for employee business travel to Tier-1 international cities?")
print(result)
```

Run automated verification checks:

```bash
python test_rag.py
```

## Assessment Questions & Results (Q1–Q5)

| # | Question | Expected Answer (from PDF) | Actual Generated Answer | Source References |
|---|---|---|---|---|
| **Q1** | What is the cliff period and total vesting schedule for Employee Stock Ownership Plans (ESOPs) granted to Band-3 engineers? | 1-year (12-month) cliff period (25% vests); 4-year (48-month) total vesting schedule (remaining 75% vests quarterly over 12 quarters). (Page 11) | Based on the provided document, the cliff period for Band-3 ESOP grants is a mandatory 1-year (12-month) cliff period, and the total vesting schedule is 4 years (48 months). | `['Page 11 (p11_c0)', 'Page 5 (p5_c1)', 'Page 7 (p7_c1)']` |
| **Q2** | Which items are listed on the 4th-floor cafeteria lunch menu for this Friday? | `[not found]` (not present in handbook) | `[not found]` | `[]` |
| **Q3** | What is the maximum daily hotel-lodging reimbursement limit, in USD, for employee business travel to Tier-1 international cities? | `$350 USD` per night (excluding local occupancy taxes). (Page 27) | `$350 USD per night` | `['Page 27 (p27_c0)', 'Page 11 (p11_c0)', 'Page 44 (p44_c1)']` |
| **Q4** | How many weeks of paid paternity leave are full-time employees entitled to, and within what period after the child's birth must the leave be taken? | `6 weeks` (`30 working days`) of 100% paid paternity leave, taken within `6 months` (`26 weeks`) of birth or adoption placement. (Page 39) | Based on the provided document, full-time NovaPay employees are entitled to 6 weeks of paid paternity leave, and the leave must be taken within 6 months (26 weeks) of the date of birth or adoption placement. | `['Page 39 (p39_c0)', 'Page 9 (p9_c1)', 'Page 25 (p25_c1)']` |
| **Q5** | What annual percentage rate (APR) is charged on NovaPay's consumer gold credit card? | `[not found]` (not present in handbook) | `[not found]` | `[]` |

## Execution Output Screenshot

![Execution Output](screenshots/execution_output.png)
