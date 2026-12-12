"""
STEP 5: Measure how well search works on your test set.

test_set.csv has one row per test case:
  description        what an officer might write
  correct_sections   the right subsection(s), separated by ;   (e.g. 302.5;309.1)
                     or NONE if Chapter 67 does not cover it (the tool should say "I don't know")

For every row this script checks:
  - Is a correct section the #1 result?        (recall at 1)
  - Is a correct section in the top 5?         (recall at 5)   <- the main measure in your proposal
  - How long did the search take?
  - For NONE rows: did the best score fall below MIN_SCORE, so the app says "I don't know"?

It compares two searches side by side, as Vanessa suggested:
  embedding search (MiniLM + cosine similarity) vs. simple keyword search (BM25).

Run it with:   python evaluate.py
Results are also saved to evaluation_results.csv.
It does not call Gemini, so it uses none of your free-tier limit.
"""

import csv
import os
import re
import time

from dotenv import load_dotenv
from rank_bm25 import BM25Okapi

from search import CHUNKS, search

load_dotenv()
MIN_SCORE = float(os.getenv("MIN_SCORE", "0.30"))


# ---------- Keyword search (BM25), only used here for the comparison ----------
def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


BM25 = BM25Okapi([words(c["text"]) for c in CHUNKS])


def keyword_search(description, top_k=5):
    scores = BM25.get_scores(words(description))
    best = {}
    for chunk, score in zip(CHUNKS, scores):
        sid = chunk["section_id"]
        best[sid] = max(best.get(sid, 0.0), float(score))
    ranked = sorted(best.items(), key=lambda item: item[1], reverse=True)
    return [sid for sid, _ in ranked[:top_k]]


# ---------- Run the test set ----------
def main():
    with open("test_set.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    results = []
    emb = {"r1": 0, "r5": 0, "time": 0.0, "answerable": 0, "none_ok": 0, "none": 0}
    kw = {"r1": 0, "r5": 0, "time": 0.0}
    none_scores, answer_scores = [], []

    for row in rows:
        description = row["description"]
        correct = [c.strip() for c in row["correct_sections"].split(";") if c.strip()]
        is_none = correct == ["NONE"]

        start = time.time()
        found = search(description, top_k=5)
        emb_time = time.time() - start
        emb_ids = [r["section"]["id"] for r in found]
        best_score = found[0]["score"] if found else 0.0

        start = time.time()
        kw_ids = keyword_search(description)
        kw_time = time.time() - start

        emb["time"] += emb_time
        kw["time"] += kw_time

        if is_none:
            emb["none"] += 1
            said_dont_know = best_score < MIN_SCORE
            emb["none_ok"] += said_dont_know
            none_scores.append(best_score)
            verdict = "correctly says I don't know" if said_dont_know else "WRONG: would show sections"
        else:
            emb["answerable"] += 1
            answer_scores.append(best_score)
            e1, e5 = emb_ids[0] in correct, any(i in correct for i in emb_ids)
            k1, k5 = kw_ids[0] in correct, any(i in correct for i in kw_ids)
            emb["r1"] += e1; emb["r5"] += e5; kw["r1"] += k1; kw["r5"] += k5
            if best_score < MIN_SCORE:
                verdict = "WRONG: would say I don't know"
            else:
                verdict = "top 5 OK" if e5 else "MISSED"

        results.append({
            "description": description,
            "correct": ";".join(correct),
            "embedding_top5": " ".join(emb_ids),
            "best_score": round(best_score, 3),
            "keyword_top5": " ".join(kw_ids),
            "embedding_result": verdict,
            "embedding_seconds": round(emb_time, 3),
        })
        print(f"{verdict:32} {best_score:.2f}  {description[:55]}")

    n = max(emb["answerable"], 1)
    print("\n================ RESULTS ================")
    print(f"Test cases with an answer: {emb['answerable']}    'I don't know' cases: {emb['none']}")
    print(f"{'':28}{'Embedding (MiniLM)':>20}{'Keyword (BM25)':>18}")
    print(f"{'Correct section #1':28}{emb['r1'] / n:>19.0%}{kw['r1'] / n:>18.0%}")
    print(f"{'Correct section in top 5':28}{emb['r5'] / n:>19.0%}{kw['r5'] / n:>18.0%}")
    print(f"{'Average search time (sec)':28}{emb['time'] / len(rows):>19.3f}{kw['time'] / len(rows):>18.3f}")
    if emb["none"]:
        print(f"\n'I don't know' handled correctly: {emb['none_ok']} of {emb['none']} (MIN_SCORE = {MIN_SCORE})")
    if none_scores and answer_scores:
        print(f"Best scores of answerable cases: lowest {min(answer_scores):.2f}, average {sum(answer_scores)/len(answer_scores):.2f}")
        print(f"Best scores of 'I don't know' cases: highest {max(none_scores):.2f}")
        print("Tip: set MIN_SCORE in .env between those two numbers, if there is a gap.")

    with open("evaluation_results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)
    print("\nDetails saved to evaluation_results.csv")


if __name__ == "__main__":
    main()
