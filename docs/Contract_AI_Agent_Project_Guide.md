# Contract AI Agent — Project Guide

**Document version:** 1.0  
**Purpose:** Technical stack, architecture, and workflow reference.

---

## 1. Project Overview

**Contract AI Agent** is a full-stack application that:

- Accepts **PDF contracts** (uploaded via the web UI).
- Extracts text (no OCR), **chunks** the document into clause-like segments.
- Uses **OpenAI embeddings** and **FAISS** for retrieval.
- Runs **LLM-based risk analysis** per clause and computes an **overall contract risk** score.
- Supports **optional Q&A** over the contract via **RAG** (retrieval-augmented generation).

The backend caches analysis by **SHA-256 hash of the PDF bytes** so repeat uploads of the same file do not re-run GPT/embedding calls.

---

## 2. Tech Stack

### 2.1 Backend

| Layer | Technology |
|--------|------------|
| Language | Python 3.10+ |
| API framework | **FastAPI** |
| LLM orchestration | **LangChain** (OpenAI integrations) |
| LLM | **OpenAI Chat** (configured model: `gpt-5-nano` in `rag.py` — verify in OpenAI dashboard) |
| Embeddings | **OpenAI `text-embedding-3-large`** |
| Vector store | **FAISS** (in-memory, local) |
| PDF parsing | **PyMuPDF** (`fitz`) |
| Environment | **python-dotenv** (`.env` for `OPENAI_API_KEY`) |
| CORS | **CORSMiddleware** (FastAPI) — allows `http://localhost:3000` and `http://127.0.0.1:3000` |

### 2.2 Frontend

| Layer | Technology |
|--------|------------|
| Framework | **Next.js** 16 (App Router) |
| UI | **React** 19 |
| Language | **TypeScript** |
| Styling | **Tailwind CSS** 4 |
| HTTP | **Fetch API** (no extra HTTP client) |
| API base URL | `NEXT_PUBLIC_API_URL` (default `http://127.0.0.1:8000`) |

### 2.3 DevOps / Runtime

- **Backend:** `uvicorn` ASGI server.
- **Frontend:** `npm run dev` (Next.js dev server, typically port **3000**).
- **No** production database, authentication, or queue in this project (in-memory only).

---

## 3. Repository Layout

```
Contract AI Agent/
├── .env                    # OPENAI_API_KEY (project root; loaded by backend)
├── backend/
│   ├── main.py             # FastAPI app, routes, CORS, analyze + ask
│   ├── rag.py              # Embeddings, FAISS, clause analysis, RAG Q&A, cache helpers
│   ├── prompts.py          # LLM prompt templates
│   ├── pdf_loader.py       # PyMuPDF text extraction
│   └── chunker.py          # Text chunking (~1500 chars, overlap)
├── frontend/
│   ├── app/
│   │   ├── layout.tsx      # Root layout, metadata, fonts
│   │   └── page.tsx        # Upload, analyze, results UI
│   ├── .env.local          # Optional: NEXT_PUBLIC_API_URL
│   └── package.json
└── docs/
    └── Contract_AI_Agent_Project_Guide.md   # This document
```

---

## 4. End-to-End Workflow

### 4.1 User flow (analyze)

1. User opens the **Next.js** app (e.g. `http://localhost:3000`).
2. User selects or drags a **PDF**; clicks **Analyze Contract**.
3. Browser sends **POST** `multipart/form-data` with field name **`file`** to:
   - `{NEXT_PUBLIC_API_URL}/analyze`  
   - Default: `http://127.0.0.1:8000/analyze`
4. **FastAPI** receives the file, reads bytes, computes **SHA-256** → `document_id`.
5. **Cache lookup:** If `document_id` exists in **AnalysisCache** → return cached JSON (**no** embeddings, **no** GPT).
6. Otherwise:
   - Save temp PDF → **PyMuPDF** extract text.
   - **chunk_text** → list of strings (then **cap** at **MAX_CLAUSES = 8** in `main.py`).
   - **create_embeddings** → FAISS index from chunks.
   - **analyze_clauses** → one LLM call per chunk (risk + explanation).
   - **calculate_overall_risk** → numeric average (LOW=1, MEDIUM=2, HIGH=3) → bands: ≥2.3 HIGH, ≥1.5 MEDIUM, else LOW.
   - **ContractStore** saves **UUID `contract_id`** + vectorstore + chunks for `/ask`.
   - **cache_analysis_result** stores full API payload under `document_id`.
7. Response is JSON (see §5). Frontend renders overall risk, score, and per-clause details.

### 4.2 User flow (Q&A — optional)

1. After a successful analyze, client holds **`contract_id`** from the response.
2. **POST** `/ask` with JSON: `{ "question": "...", "contract_id": "..." }`.
3. Backend loads FAISS from **ContractStore**, runs **similarity_search** (k=3), sends only context to LLM, returns `{ "answer": "..." }`.

---

## 5. API Contract (Summary)

### `POST /analyze`

- **Body:** `multipart/form-data`, field **`file`** (PDF).
- **Response (conceptual):**  
  `contract_id`, `total_clauses`, `risky_clauses_count`, `risky_clauses`, `all_analysis`,  
  `overall_risk`, `risk_score`, `total_clauses_analyzed`.

### `POST /ask`

- **Body:** JSON `{ "question": string, "contract_id": string }`.
- **Response:** `{ "answer": string }`.

### `GET /`

- Health/info JSON.

---

## 6. Risk Scoring Logic

- Per clause: **LOW** = 1, **MEDIUM** = 2, **HIGH** = 3.
- **Average** of analyzed clauses → **risk_score** (rounded).
- **overall_risk** mapping:
  - **avg ≥ 2.3** → HIGH  
  - **avg ≥ 1.5** → MEDIUM  
  - **avg < 1.5** → LOW  

---

## 7. Caching & Cost Control

- **Key:** SHA-256 hash of raw PDF bytes.
- **Value:** Full API response object (same shape as live analyze).
- **Effect:** Re-uploading the **identical** file skips embeddings and all GPT calls for analysis.
- **Note:** `/ask` still uses the LLM; vector retrieval is **not** re-embedded for cached analyze if you only hit cache (no new `contract_id` from cache path — **cache returns stored JSON** including prior `contract_id` if present in cached payload).

---

## 8. How to Run Locally

### Backend

From project root (where `backend` is a package):

```bash
pip install fastapi uvicorn python-dotenv pymupdf langchain-openai langchain-community langchain-core faiss-cpu pydantic
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

- API docs: `http://127.0.0.1:8000/docs`
- Ensure `.env` contains `OPENAI_API_KEY=...`

### Frontend

```bash
cd frontend
npm install
# Optional: copy .env.local.example to .env.local and set NEXT_PUBLIC_API_URL
npm run dev
```

- App: `http://localhost:3000`

### Port alignment

- If the API runs on another port, set **`NEXT_PUBLIC_API_URL`** in `frontend/.env.local` and restart `npm run dev`.

---

## 9. Security & Limitations (MVP)

- No authentication; **no** legal advice disclaimer in code; for demo/internal use only.
- **CORS** restricted to local dev origins.
- **In-memory** stores reset on server restart.

---

## 10. Generating This Document as PDF

- **VS Code / Cursor:** Open this `.md` file → Markdown preview → Print → Save as PDF.
- **Or** use `pandoc` if installed:  
  `pandoc docs/Contract_AI_Agent_Project_Guide.md -o Contract_AI_Agent_Project_Guide.pdf`

---

*End of document.*
