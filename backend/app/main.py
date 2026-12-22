from __future__ import annotations

import json
import os
import re
import sqlite3
from pathlib import Path
from typing import Literal

import faiss
import numpy as np
import pdfplumber
import pymupdf
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
PDF = Path(os.getenv("RULEWISE_PDF", ROOT / "data" / "klh_regulations.pdf"))
DB = Path(os.getenv("RULEWISE_DB", ROOT / "data" / "rulewise.sqlite3"))
INDEX_DIR = Path(os.getenv("RULEWISE_INDEX", ROOT / "data" / "index"))
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
UNAVAILABLE = "I couldn't find this information in the available KLH academic regulations document. Please contact the appropriate university academic office for clarification."
app = FastAPI(title="RuleWise AI", version="1.0.0")
allowed_origins = [x.strip() for x in os.getenv("RULEWISE_ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:5174,http://127.0.0.1:5173").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=allowed_origins, allow_methods=["*"], allow_headers=["*"])
_model = None
_index = None
_chunks: list[dict] = []

class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    mode: Literal["quick", "detailed", "structured"] = "quick"
    conversation_id: str | None = None

class FeedbackRequest(BaseModel):
    conversation_id: str
    helpful: bool

def model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(MODEL_NAME)
    return _model

def clean(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()

def extract_chunks() -> list[dict]:
    if not PDF.exists():
        raise FileNotFoundError(f"Regulations PDF not found at {PDF}")
    pages: list[dict] = []
    with pdfplumber.open(PDF) as pdf:
        for page_no, page in enumerate(pdf.pages, start=1):
            text = page.extract_text(layout=False) or ""
            table_text = []
            for table in page.extract_tables() or []:
                rows = [[clean(str(cell or "")) for cell in row] for row in table]
                rows = [r for r in rows if any(r)]
                if rows:
                    table_text.append("\n[TABLE]\n" + "\n".join(" | ".join(r) for r in rows) + "\n[/TABLE]")
            pages.append({"page": page_no, "text": clean(text + "\n" + "\n".join(table_text))})
    chunks = []
    heading = "Academic Regulations"
    for p in pages:
        lines = [x.strip() for x in p["text"].splitlines() if x.strip()]
        # Keep heading context and page boundaries. Split around 900 characters with overlap.
        paragraphs = []
        for line in lines:
            numbered_heading = bool(re.match(r"^\d+(?:\.\d+)*\.?\s+[A-Z][A-Za-z &/()'’-]{2,70}$", line)) and "|" not in line
            caps_heading = bool(re.fullmatch(r"[A-Z][A-Z &/()'-]{5,}", line))
            if len(line) < 85 and (numbered_heading or caps_heading):
                heading = line
            paragraphs.append(line)
        joined = "\n".join(paragraphs)
        start = 0
        while start < len(joined):
            end = min(start + 1800, len(joined))
            if end < len(joined):
                split = joined.rfind("\n", start + 1000, end)
                if split > start:
                    end = split
            excerpt = joined[start:end].strip()
            if len(excerpt) > 70:
                chunks.append({"id": len(chunks), "page": p["page"], "section": heading, "source": PDF.name, "text": excerpt})
            if end >= len(joined):
                break
            start = max(end - 220, start + 1)
    return chunks

def init_db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB) as con:
        con.execute("CREATE TABLE IF NOT EXISTS conversations (id TEXT PRIMARY KEY, question TEXT, answer TEXT, citations TEXT, mode TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        con.execute("CREATE TABLE IF NOT EXISTS feedback (id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT, helpful INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")

def ensure_index(force=False):
    global _index, _chunks
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    meta_path, index_path = INDEX_DIR / "chunks.json", INDEX_DIR / "index.faiss"
    if not force and meta_path.exists() and index_path.exists():
        _chunks = json.loads(meta_path.read_text(encoding="utf-8"))
        _index = faiss.read_index(str(index_path))
        return
    _chunks = extract_chunks()
    vectors = model().encode([c["text"] for c in _chunks], normalize_embeddings=True, show_progress_bar=False).astype("float32")
    _index = faiss.IndexFlatIP(vectors.shape[1])
    _index.add(vectors)
    faiss.write_index(_index, str(index_path))
    meta_path.write_text(json.dumps(_chunks, ensure_ascii=False, indent=2), encoding="utf-8")

@app.on_event("startup")
def startup():
    init_db()
    try:
        ensure_index()
    except Exception as exc:
        print(f"RuleWise index unavailable: {exc}")

@app.get("/api/health")
def health():
    ready = _index is not None and bool(_chunks)
    return {"status": "ok", "indexed": ready, "pages": len(pymupdf.open(PDF)) if PDF.exists() else 0, "chunks": len(_chunks), "gemini_configured": bool(os.getenv("GEMINI_API_KEY")), "pdf": PDF.name}

@app.post("/api/reindex")
def reindex():
    try:
        ensure_index(force=True)
        return {"indexed": True, "chunks": len(_chunks)}
    except Exception as exc:
        raise HTTPException(500, f"Indexing failed: {exc}")

def retrieve(question: str):
    if _index is None:
        raise HTTPException(503, "The regulation index is not ready. Check PDF path and backend logs.")
    query = model().encode([question], normalize_embeddings=True).astype("float32")
    scores, ids = _index.search(query, min(6, len(_chunks)))
    return [(float(score), _chunks[int(idx)]) for score, idx in zip(scores[0], ids[0]) if idx >= 0 and float(score) >= 0.28]

def out_of_scope(question: str) -> bool:
    terms = "attendance exam examination semester grade grading credit register registration branch transfer betterment supplementary distinction degree minor major malpractice regulation academic promotion course pass fail honors honor".split()
    q = question.lower()
    return not any(t in q for t in terms)

@app.post("/api/ask")
def ask(req: AskRequest):
    found = retrieve(req.question)
    citations = [{"section": c["section"], "page": c["page"], "excerpt": c["text"][:700], "score": round(score, 3), "source": c["source"]} for score, c in found]
    if not found or found[0][0] < 0.34 or out_of_scope(req.question):
        answer = UNAVAILABLE
    elif not os.getenv("GEMINI_API_KEY"):
        answer = "The regulations search found potentially relevant passages, but answer generation is unavailable until GEMINI_API_KEY is configured. Review the source passages below or add the key in backend/.env."
    else:
        try:
            from google import genai
            client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
            mode = {"quick": "Give a concise answer.", "detailed": "Explain in student-friendly detail.", "structured": "Use headings: Direct answer, Applicable regulation, Eligibility conditions, Exceptions, Required actions."}[req.mode]
            evidence = "\n\n".join(f"[{i+1}] Section: {c['section']} | PDF page {c['page']}\n{c['text']}" for i, (_, c) in enumerate(found))
            prompt = f"You are RuleWise AI. Answer only using the evidence. Never infer missing rules. Cite evidence inline as [section, PDF p. N]. If evidence is insufficient, return exactly: {UNAVAILABLE}\n{mode}\nQuestion: {req.question}\nEvidence:\n{evidence}"
            response = client.models.generate_content(model=os.getenv("GEMINI_MODEL", "gemini-2.0-flash"), contents=prompt)
            answer = (response.text or "").strip() or UNAVAILABLE
        except Exception as exc:
            raise HTTPException(502, f"Gemini request failed: {exc}")
    cid = req.conversation_id or os.urandom(12).hex()
    with sqlite3.connect(DB) as con:
        con.execute("INSERT OR REPLACE INTO conversations (id, question, answer, citations, mode) VALUES (?, ?, ?, ?, ?)", (cid, req.question, answer, json.dumps(citations), req.mode))
    return {"conversation_id": cid, "answer": answer, "citations": citations, "mode": req.mode}

@app.get("/api/history")
def history():
    with sqlite3.connect(DB) as con:
        con.row_factory = sqlite3.Row
        return [dict(r) | {"citations": json.loads(r["citations"])} for r in con.execute("SELECT * FROM conversations ORDER BY created_at DESC LIMIT 50")]

@app.post("/api/feedback")
def feedback(req: FeedbackRequest):
    with sqlite3.connect(DB) as con:
        con.execute("INSERT INTO feedback (conversation_id, helpful) VALUES (?, ?)", (req.conversation_id, int(req.helpful)))
    return {"saved": True}

@app.get("/api/categories/{category}")
def category(category: str):
    found = retrieve(category + " academic regulation")
    return [{"section": c["section"], "page": c["page"], "text": c["text"], "score": round(score, 3)} for score, c in found]
