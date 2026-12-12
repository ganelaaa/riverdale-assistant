"""
The web app. Run it with:   python app.py
Then open http://127.0.0.1:5000 in your browser.

It connects your prototype page (templates/index.html) to the real assistant:
  /api/search   description -> top 5 subsections (search.py) -> Gemini explanations (llm.py)
  /api/ask      follow-up question about the sections in a chat
  /api/chats    saves and loads chats (data/chats.json)
  /api/feedback saves every Applies / Doesn't apply / Not sure check (feedback.csv)
"""

import csv
import json
import os
import re
import time
from datetime import datetime

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_file

import llm
from search import SECTIONS, SECTIONS_BY_ID, search

load_dotenv()

# If even the best match scores below this, the app says "I don't know" without asking
# Gemini. Tune it with evaluate.py once you have a test set.
from search import SEARCH_MODE

# If even the best match scores below the cutoff, the app says "I don't know" without
# asking Gemini. Each search type needs its own cutoff. Tune both with evaluate.py.
if SEARCH_MODE == "keyword":
    MIN_SCORE = float(os.getenv("MIN_KEYWORD_SCORE", "3.0"))
else:
    MIN_SCORE = float(os.getenv("MIN_SCORE", "0.30"))
TOP_K = 5

CHATS_FILE = "data/chats.json"
FEEDBACK_FILE = "feedback.csv"
SEARCH_LOG_FILE = "search_log.csv"

app = Flask(__name__, template_folder="templates")


# ---------- Related sections ("Section 106.3" mentioned in the text, plus neighbours) ----------
def related_sections(section):
    mentioned = re.findall(r"(?:Section|§)s?\s+(\d{3}(?:\.\d+)*)", section["text"])
    refs = [m for m in mentioned if m in SECTIONS_BY_ID and m != section["id"]]
    siblings = [s["id"] for s in SECTIONS if s["section"] == section["section"] and s["id"] != section["id"]]
    out = []
    for r in refs + siblings:
        if r not in out:
            out.append(r)
    return out[:5]


SECTIONS_FOR_PAGE = [{**s, "refs": related_sections(s)} for s in SECTIONS]


def append_csv(path, row):
    new_file = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(row.keys()))
        if new_file:
            writer.writeheader()
        writer.writerow(row)


# ---------- Pages ----------
@app.route("/")
def home():
    return send_file("templates/index.html")


@app.route("/pdf")
def pdf():
    return send_file("data/chapter67.pdf", mimetype="application/pdf")


# ---------- Data for the page ----------
@app.route("/api/info")
def info():
    return jsonify({
        "count": len(SECTIONS),
        "ai": llm.ai_available(),
        "model": llm.MODEL_NAME,
    })


@app.route("/api/sections")
def sections():
    return jsonify(SECTIONS_FOR_PAGE)


# ---------- Search: Vanessa's pipeline ----------
@app.route("/api/search", methods=["POST"])
def api_search():
    description = (request.get_json() or {}).get("text", "").strip()
    started = time.time()

    results = search(description, top_k=TOP_K)          # embeddings + cosine similarity
    best = results[0]["score"] if results else 0.0

    if best < MIN_SCORE:
        # Nothing is close enough: say "I don't know" instead of guessing.
        answer = {"issues": [], "hits": [], "notice": ""}
    else:
        answer = llm.explain_matches(description, results)  # Gemini explains and cites

    # Closest sections, shown collapsed on the "I don't know" screen.
    answer["closest"] = [{"id": r["section"]["id"], "score": r["score"]} for r in results[:2]]
    answer["top5"] = [{"id": r["section"]["id"], "score": r["score"]} for r in results]
    seconds = round(time.time() - started, 2)
    answer["seconds"] = seconds

    append_csv(SEARCH_LOG_FILE, {
        "time": datetime.now().isoformat(timespec="seconds"),
        "description": description,
        "top5": " ".join(f'{r["section"]["id"]}({r["score"]})' for r in results),
        "shown": " ".join(h["id"] for h in answer["hits"]) or "I don't know",
        "seconds": seconds,
    })
    return jsonify(answer)


@app.route("/api/ask", methods=["POST"])
def api_ask():
    body = request.get_json() or {}
    question = body.get("question", "")
    ids = [i for i in body.get("ids", []) if i in SECTIONS_BY_ID]
    # Questions like "What's the penalty?" are answered by other parts of the code
    # (e.g. 106.3 Violations and penalties), so also search for the question itself.
    for r in search(question, top_k=3):
        if r["section"]["id"] not in ids:
            ids.append(r["section"]["id"])
    return jsonify(llm.answer_question(question, [SECTIONS_BY_ID[i] for i in ids]))


# ---------- Saving chats and checks ----------
@app.route("/api/chats", methods=["GET"])
def load_chats():
    if not os.path.exists(CHATS_FILE):
        return jsonify([])
    with open(CHATS_FILE, encoding="utf-8") as f:
        return jsonify(json.load(f))


@app.route("/api/chats", methods=["POST"])
def save_chats():
    with open(CHATS_FILE, "w", encoding="utf-8") as f:
        json.dump(request.get_json() or [], f, indent=1, ensure_ascii=False)
    return jsonify({"ok": True})


@app.route("/api/feedback", methods=["POST"])
def feedback():
    body = request.get_json() or {}
    append_csv(FEEDBACK_FILE, {
        "time": datetime.now().isoformat(timespec="seconds"),
        "chat_id": body.get("chat_id", ""),
        "description": body.get("description", ""),
        "section": body.get("section", ""),
        "check": body.get("check", ""),
        "note": body.get("note", ""),
        "flagged": body.get("flagged", False),
    })
    return jsonify({"ok": True})


if __name__ == "__main__":
    print("\nRiverdale Park Code Assistant")
    print(f"  {len(SECTIONS)} subsections of Chapter 67 loaded")
    print(f"  Search: {SEARCH_MODE} (cutoff for I don't know: {MIN_SCORE})")
    print(f"  Gemini: {'ON, model ' + llm.MODEL_NAME if llm.ai_available() else 'OFF (add GEMINI_API_KEY to .env)'}")
    print("  Open http://127.0.0.1:5000 in your browser. Press Ctrl+C here to stop.\n")
    app.run(debug=False, port=5000)