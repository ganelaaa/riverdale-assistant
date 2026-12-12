"""
The search part of the assistant. There are two ways to search:

  "embedding" (Vanessa's approach):
     1. Turn the officer's description into an embedding with the MiniLM model.
     2. Compare it with every stored chunk embedding using cosine similarity.
     3. Return the five most relevant subsections.

  "keyword" (our original plan):
     Score every chunk by the words it shares with the description (BM25),
     and return the five highest-scoring subsections.

Choose one with SEARCH_MODE in your .env file.
Try it on its own with:   python search.py "rats near the trash cans"
"""

import json
import os
import re
import sys

import numpy as np
from dotenv import load_dotenv
from rank_bm25 import BM25Okapi

load_dotenv()
SEARCH_MODE = os.getenv("SEARCH_MODE", "embedding").strip().lower()
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

# ---------- Load the Chapter 67 data once ----------
with open("data/sections.json", encoding="utf-8") as f:
    SECTIONS = json.load(f)
with open("data/chunks.json", encoding="utf-8") as f:
    CHUNKS = json.load(f)
SECTIONS_BY_ID = {s["id"]: s for s in SECTIONS}


def best_per_section(scores, top_k):
    """A long subsection has several chunks. Keep each subsection's best chunk,
    then return the top_k subsections, best first."""
    best = {}
    for chunk, score in zip(CHUNKS, scores):
        section_id = chunk["section_id"]
        if section_id not in best or score > best[section_id]["score"]:
            best[section_id] = {"score": float(score), "chunk": chunk["text"]}
    ranked = sorted(best.items(), key=lambda item: item[1]["score"], reverse=True)
    return [
        {"section": SECTIONS_BY_ID[section_id], "score": round(info["score"], 3), "chunk": info["chunk"]}
        for section_id, info in ranked[:top_k]
    ]


# ---------- Option 1: embedding search (MiniLM + cosine similarity) ----------
MODEL = None
EMBEDDINGS = None


def embedding_search(description, top_k=5):
    global MODEL, EMBEDDINGS
    if MODEL is None:  # load the model only the first time it is needed
        from sentence_transformers import SentenceTransformer
        MODEL = SentenceTransformer(MODEL_NAME)
        EMBEDDINGS = np.load("data/embeddings.npy")
    query = MODEL.encode([description], normalize_embeddings=True)[0]
    scores = EMBEDDINGS @ query  # cosine similarity (the embeddings are normalized)
    return best_per_section(scores, top_k)


# ---------- Option 2: keyword search (BM25) ----------
def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


BM25 = BM25Okapi([words(c["text"]) for c in CHUNKS])


def keyword_search(description, top_k=5):
    scores = BM25.get_scores(words(description))
    return best_per_section(scores, top_k)


# ---------- The one the app uses ----------
def search(description, top_k=5, mode=None):
    """Search with the mode set in .env (or the mode given here)."""
    mode = mode or SEARCH_MODE
    if mode == "keyword":
        return keyword_search(description, top_k)
    return embedding_search(description, top_k)


if __name__ == "__main__":
    text = " ".join(sys.argv[1:]) or "rats running near the trash cans"
    for mode in ("embedding", "keyword"):
        print(f'\n{mode.upper()} search, top 5 for: "{text}"')
        for r in search(text, mode=mode):
            s = r["section"]
            print(f"  {r['score']:>7.3f}  {s['id']} {s['title']}  (page {s['page']})")