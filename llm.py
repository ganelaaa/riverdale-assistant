"""
The language model part of the assistant (following Vanessa's instructions):
the officer's description and the five retrieved subsections are passed to an LLM,
which identifies potentially applicable violations, explains its reasoning,
and cites the exact code provisions.

We use Google's Gemini (free tier). To switch to Claude later, only this file changes.
"""

import json
import os
import re
from dotenv import load_dotenv

load_dotenv()  # reads the settings in your .env file

API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()


def ai_available():
    return bool(API_KEY) and not API_KEY.startswith("paste")


def _ask_gemini(prompt):
    """Send a prompt to Gemini and return its answer as a Python dictionary."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=API_KEY)
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",  # ask for JSON back
            temperature=0.1,                         # low = more consistent answers
        ),
    )
    return json.loads(response.text)


def _normalize(text):
    return re.sub(r"\s+", " ", text).strip().lower()


def phrase_is_in(phrase, text):
    """True if the phrase really appears in the code text (ignoring case and spacing).
    This is how we stop the model from inventing a quote."""
    return bool(phrase) and _normalize(phrase) in _normalize(text)


def exact_phrase(phrase, text):
    """Return the phrase exactly as it is written in the code text, or "" if it is not there."""
    if not phrase_is_in(phrase, text):
        return ""
    words = [re.escape(w) for w in phrase.split()]
    match = re.search(r"\s+".join(words), text, flags=re.IGNORECASE)
    return match.group(0) if match else ""


def _sections_for_prompt(sections):
    parts = []
    for s in sections:
        parts.append(f'[{s["id"]}] {s["title"]} (page {s["page"]})\n{s["text"]}')
    return "\n\n".join(parts)


def explain_matches(description, results):
    """Ask the model which of the retrieved subsections may apply, and why.

    Returns a dictionary:
      {"issues": [{"label": "tall grass", "hit": True}, ...],
       "hits":   [{"id": "302.4", "s": "strong", "why": "...", "user": "...",
                   "code": "...", "hl": "...", "plain": "..."}, ...],
       "notice": ""}
    """
    sections = [r["section"] for r in results]
    by_id = {s["id"]: s for s in sections}

    if not ai_available():
        return _without_ai(description, results, "AI explanations are off (no Gemini API key in .env).")

    prompt = f"""You help code enforcement staff in the Town of Riverdale Park find sections of the
Town's Property Maintenance Code (Town Code Chapter 67) that MAY apply to a situation.

Rules:
- Use ONLY the code sections listed below. Never mention any other section or law.
- Never say a violation has occurred. Say a section "may apply". Staff make the decision.
- For "code", copy a short phrase (3 to 15 words) WORD FOR WORD from that section's text.
- For "user", copy the words from the officer's description that match that phrase.
- "strong" = the code's wording directly covers what was described.
  "possible" = it may apply but depends on facts the officer must check.
- Leave out sections that do not fit the description at all.
- If no section fits, return an empty "hits" list.

Officer's description:
\"\"\"{description}\"\"\"

Code sections:
{_sections_for_prompt(sections)}

Return JSON in exactly this shape:
{{
  "issues": [{{"label": "2 to 4 word name of a condition described", "hit": true or false}}],
  "hits": [{{
    "id": "section number from the list",
    "s": "strong" or "possible",
    "why": "one or two sentences: why it may apply, and what the officer should check on site",
    "user": "words from the description",
    "code": "phrase copied word for word from the section",
    "plain": "one or two sentences explaining the section in plain language"
  }}]
}}"""

    try:
        data = _ask_gemini(prompt)
    except Exception as error:
        return _without_ai(description, results, f"AI explanations unavailable right now ({short_error(error)}).")

    hits = []
    for h in data.get("hits", []):
        section = by_id.get(str(h.get("id", "")).strip())
        if section is None:
            continue  # the model named a section we did not give it: ignore it
        # Safety check: keep the highlighted phrase only if it really is in the code text.
        code_phrase = exact_phrase(h.get("code", ""), section["text"])
        hits.append({
            "id": section["id"],
            "s": "strong" if h.get("s") == "strong" else "possible",
            "why": str(h.get("why", "")).strip(),
            "user": str(h.get("user", "")).strip()[:60],
            "code": code_phrase,
            "hl": code_phrase,
            "plain": str(h.get("plain", "")).strip(),
        })
    issues = [{"label": str(i.get("label", ""))[:40], "hit": bool(i.get("hit"))}
              for i in data.get("issues", []) if i.get("label")]
    # Strong results first.
    hits.sort(key=lambda h: 0 if h["s"] == "strong" else 1)
    return {"issues": issues, "hits": hits, "notice": ""}


def _without_ai(description, results, notice):
    """Fallback: show the retrieved sections without AI explanations."""
    hits = [{
        "id": r["section"]["id"], "s": "possible",
        "why": f"Found by meaning search (similarity {r['score']:.2f}). Read the section to check whether it fits.",
        "user": "", "code": "", "hl": "", "plain": "",
    } for r in results]
    return {"issues": [{"label": "your description", "hit": True}], "hits": hits, "notice": notice}


def answer_question(question, sections):
    """Answer a follow-up question (penalty, notice period, who is responsible...)
    using only the given sections. Returns {"lead": "...", "cites": [...], "notice": ""}."""
    if not sections:
        return {"lead": "There's no section in this chat to answer from yet. Describe what you saw first.", "cites": [], "notice": ""}
    if not ai_available():
        return {"lead": "Follow-up answers need the Gemini API key in your .env file.", "cites": [], "notice": ""}

    by_id = {s["id"]: s for s in sections}
    prompt = f"""You help code enforcement staff in Riverdale Park read their Property Maintenance Code
(Town Code Chapter 67). Answer the question using ONLY the code sections below.
- If the sections do not answer it, say so plainly and suggest checking with a code official.
- Never say a violation has occurred.
- For each section you rely on, copy a short phrase (3 to 20 words) WORD FOR WORD from its text.

Question: \"\"\"{question}\"\"\"

Code sections:
{_sections_for_prompt(sections)}

Return JSON in exactly this shape:
{{
  "lead": "one or two sentence answer",
  "cites": [{{"id": "section number", "say": "what this section says about the question", "quote": "phrase copied word for word"}}]
}}"""
    try:
        data = _ask_gemini(prompt)
    except Exception as error:
        return {"lead": "I couldn't get an answer right now.", "cites": [],
                "notice": f"AI unavailable ({short_error(error)})."}

    cites = []
    for c in data.get("cites", []):
        section = by_id.get(str(c.get("id", "")).strip())
        if section is None:
            continue
        cites.append({"id": section["id"], "say": str(c.get("say", "")).strip(),
                      "hl": exact_phrase(c.get("quote", ""), section["text"])})
    return {"lead": str(data.get("lead", "")).strip(), "cites": cites, "notice": ""}


def short_error(error):
    text = str(error)
    if "429" in text or "RESOURCE_EXHAUSTED" in text:
        return "free-tier limit reached, try again in a minute"
    if "404" in text or "not found" in text.lower():
        return f"model '{MODEL_NAME}' not found, check GEMINI_MODEL in .env"
    if "API key" in text or "401" in text or "403" in text:
        return "the API key was refused, check GEMINI_API_KEY in .env"
    return text[:120]
