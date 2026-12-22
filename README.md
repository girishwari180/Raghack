# RuleWise AI

RuleWise AI is a local full-stack academic regulations assistant for the supplied KLH Y25 B.Tech Artificial Intelligence and Data Science regulations PDF. It includes a React/Vite responsive client, FastAPI service, page-aware PDF extraction (including tabular text), sentence-transformer embeddings, persistent FAISS retrieval, Gemini answer generation, source citations, a source viewer, and SQLite history/feedback.

## Requirements

- Node.js 20 or newer
- Python 3.10–3.12 (3.12 recommended)
- A Gemini API key for generated answers. Retrieval and citation inspection run locally.

## Setup

1. Copy `backend/.env.example` to `backend/.env` and set `GEMINI_API_KEY`.
2. Install and start the API:

   ```powershell
   cd backend
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   uvicorn app.main:app --reload --port 8000
   ```

   The first start downloads `all-MiniLM-L6-v2`, extracts all 28 PDF pages, and builds a persistent FAISS index in `backend/data/index/`. Keep the original PDF at `backend/data/klh_regulations.pdf` or set `RULEWISE_PDF`.
3. In a second terminal, from the project root:

   ```powershell
   npm install
   npm run dev
   ```

   Open http://localhost:5173. Vite proxies API calls to `http://localhost:8000` (set `VITE_API_URL` is not currently supported; use the same origin/proxy locally).

For a production frontend bundle, run `npm run build`. Start the API with a process manager or container in deployment. Configure CORS and authentication before exposing the API publicly.

## Features

- Ten official hackathon questions submit through the same retrieval and answer endpoint as user questions; the UI contains no prewritten regulatory answers.
- Quick, detailed, and structured response modes.
- Page and section citations with source excerpt and retrieval score, linking into the original PDF viewer.
- Academic Rule Explorer retrieves passages by topic.
- SQLite conversation history and feedback, plus persisted FAISS index and chunk metadata.
- Retrieval fallback response when evidence is missing; model key and backend failures are shown honestly.

## API

- `GET /api/health`
- `POST /api/ask` `{ "question": "...", "mode": "quick|detailed|structured" }`
- `GET /api/history`
- `POST /api/feedback`
- `GET /api/categories/{category}`
- `POST /api/reindex`

The attached regulations PDF is included as `backend/data/klh_regulations.pdf` and `public/regulations.pdf`. If the university publishes an updated regulation, replace both copies and call `/api/reindex`.
