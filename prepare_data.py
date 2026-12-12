"""
STEP 1: Turn the Chapter 67 PDF into data.

What this does (following Vanessa's instructions):
  - Reads data/chapter67.pdf page by page.
  - Splits it into numbered subsections, e.g. "302.5 Rodent harborage".
  - Keeps each subsection's identifier, title, full text and page number.
  - Splits long subsections into smaller chunks that keep the same identifier.
  - Saves everything to data/sections.json and data/chunks.json.

Run it with:   python prepare_data.py
"""

import json
import re
from pypdf import PdfReader

PDF_FILE = "data/chapter67.pdf"
SECTIONS_FILE = "data/sections.json"
CHUNKS_FILE = "data/chunks.json"

# A chunk longer than this many words gets split into smaller pieces.
MAX_WORDS_PER_CHUNK = 150

# A subsection heading looks like:  "302.5 Rodent harborage."  or  "[A] 104.1 General."
# or "**302.10 Firewood."  The title must start with a capital letter, so body
# sentences such as "106.3 and as prescribed by..." are not mistaken for headings.
HEADING = re.compile(
    r"^\s*(?:\*\*)?\s*(?:\[[A-Z]+\]\s*)?(\d{3}(?:\.\d+)+)\s*(?:\*\*)?\s*"   # number, e.g. 302.5
    r"([A-Z][^.]{0,90}?)\s*(?:\*\*)?\s*(?:\.|$)"                             # title, e.g. Rodent harborage
    r"\s*(.*)$"                                                               # any text after the title
)
CHAPTER_LINE = re.compile(r"^\s*CHAPTER\s+(\d+)\s*$")
PART_LINE = re.compile(r"^\s*PART\s+\d+")
SECTION_LINE = re.compile(r"^\s*SECTION\s+(\d{3})\s*$")


SMALL_WORDS = {"and", "or", "of", "the", "for", "to", "in", "on", "a", "an", "by", "with"}


# A few words the PDF reader joins together by mistake.
WORD_FIXES = {"Codeofficial": "Code Official", "Workorder": "Work Order", "Protectionsystems": "Protection Systems"}


def nice_title(text):
    """Turn "EXTERIOR PROPERTY AREAS" into "Exterior Property Areas"."""
    words = clean(text).lower().split()
    title = " ".join(w if (i > 0 and w in SMALL_WORDS) else w.capitalize() for i, w in enumerate(words))
    for wrong, right in WORD_FIXES.items():
        title = title.replace(wrong, right)
    return title


def clean(text):
    """Remove the ** markers (they show Town revisions) and extra spaces."""
    text = text.replace("**", "")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def join_lines(lines):
    """Join PDF lines into paragraphs. Blank lines start a new paragraph."""
    paragraphs, current = [], []
    for line in lines:
        if line.strip() == "":
            if current:
                paragraphs.append(" ".join(current))
                current = []
        else:
            current.append(line.strip())
    if current:
        paragraphs.append(" ".join(current))
    return "\n\n".join(clean(p) for p in paragraphs if clean(p))


def read_pdf_lines():
    """Return a list of (page_number, line) for every line in the body of the code."""
    reader = PdfReader(PDF_FILE)
    all_lines = []
    started = False
    for page_index, page in enumerate(reader.pages):
        page_number = page_index + 1  # page 1 = first page of the PDF file
        text = page.extract_text() or ""
        for line in text.split("\n"):
            # Skip table-of-contents lines (they have dot leaders) and bare page numbers.
            if "....." in line or "……" in line or "Error! Bookmark" in line:
                continue
            if re.fullmatch(r"\s*\d{1,3}\s*", line):
                continue
            # Chapter 8 (a list of referenced standards) and Appendix A are not
            # enforcement rules, so we stop reading there.
            if started and re.match(r"^\s*CHAPTER\s+8\s*$", line):
                return all_lines
            # The body of the code starts at the first "CHAPTER 1" heading on its own line.
            if not started:
                if CHAPTER_LINE.match(line):
                    started = True
                else:
                    continue
            all_lines.append((page_number, line))
    return all_lines


def split_into_chunks(text):
    """Split long text into chunks of about MAX_WORDS_PER_CHUNK words, by paragraph."""
    chunks, current = [], []
    for paragraph in text.split("\n\n"):
        words = paragraph.split()
        # A single very long paragraph is cut into pieces of MAX_WORDS_PER_CHUNK words.
        while len(words) > MAX_WORDS_PER_CHUNK:
            if current:
                chunks.append(" ".join(current))
                current = []
            chunks.append(" ".join(words[:MAX_WORDS_PER_CHUNK]))
            words = words[MAX_WORDS_PER_CHUNK:]
        if len(current) + len(words) > MAX_WORDS_PER_CHUNK and current:
            chunks.append(" ".join(current))
            current = []
        current.extend(words)
    if current:
        chunks.append(" ".join(current))
    return chunks


def main():
    lines = read_pdf_lines()

    sections = []
    chapter_number, chapter_title = "", ""
    section_number, section_title = "", ""
    waiting_for_section_title = False
    waiting_for_chapter_title = False
    current = None

    def finish(item):
        if item is None:
            return
        item["text"] = join_lines(item.pop("lines"))
        # A section-level item (e.g. "202") with no text of its own is not needed.
        if item["text"] or "." in item["id"]:
            sections.append(item)

    for page_number, line in lines:
        chapter_match = CHAPTER_LINE.match(line)
        section_match = SECTION_LINE.match(line)
        # Ignore ** marks when looking for headings, e.g. "[A] 111.**3** Stays of enforcement."
        heading_match = HEADING.match(line.replace("**", ""))

        if chapter_match:
            chapter_number = chapter_match.group(1)
            waiting_for_chapter_title = True
            continue
        if waiting_for_chapter_title and line.strip():
            # The line after "CHAPTER 3" is its title, e.g. "GENERAL REQUIREMENTS".
            chapter_title = nice_title(line)
            waiting_for_chapter_title = False
            continue
        if PART_LINE.match(line):
            continue
        if section_match:
            finish(current)
            section_number = section_match.group(1)
            section_title = ""
            waiting_for_section_title = True
            # Text that comes straight after a SECTION heading (like the list of
            # definitions in Section 202) is kept as its own item, e.g. "202".
            current = {
                "id": section_number, "title": "", "chapter": chapter_number,
                "chapter_title": chapter_title, "section": section_number,
                "section_title": "", "page": page_number, "town_revision": False, "lines": [],
            }
            continue
        if waiting_for_section_title and line.strip():
            # The line after "SECTION 302" is its title, e.g. "EXTERIOR PROPERTY AREAS".
            section_title = nice_title(line)
            current["title"] = section_title
            current["section_title"] = section_title
            waiting_for_section_title = False
            continue
        if heading_match:
            finish(current)
            current = {
                "id": heading_match.group(1),
                "title": clean(heading_match.group(2)).rstrip(".").strip(),
                "chapter": chapter_number,
                "chapter_title": chapter_title,
                "section": section_number,
                "section_title": section_title,
                "page": page_number,
                "town_revision": "**" in line,
                "lines": [heading_match.group(3)] if heading_match.group(3).strip() else [],
            }
            continue
        if current is not None:
            if "**" in line:
                current["town_revision"] = True
            current["lines"].append(line)

    finish(current)

    # A few subsections only hold a heading (their text is in the parts below them).
    # Give them a short note so they still make sense on their own.
    for s in sections:
        if not s["text"]:
            s["text"] = "(See the numbered parts of this subsection.)"

    # If the same number appears twice, keep the first and add a letter to the next.
    seen = {}
    for s in sections:
        if s["id"] in seen:
            seen[s["id"]] += 1
            s["id"] = s["id"] + "-" + "abcdefghij"[seen[s["id"]] - 1]
        else:
            seen[s["id"]] = 0

    # Build the chunks that will be embedded. Each chunk keeps its subsection's id.
    chunks = []
    for s in sections:
        for i, piece in enumerate(split_into_chunks(s["text"])):
            chunks.append({
                "chunk_id": f"{s['id']}#{i + 1}",
                "section_id": s["id"],
                # The title goes in front so the meaning of short chunks is clear.
                "text": f"{s['id']} {s['title']}. {piece}",
            })

    with open(SECTIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(sections, f, indent=2, ensure_ascii=False)
    with open(CHUNKS_FILE, "w", encoding="utf-8") as f:
        json.dump(chunks, f, indent=2, ensure_ascii=False)

    print(f"Saved {len(sections)} subsections to {SECTIONS_FILE}")
    print(f"Saved {len(chunks)} chunks to {CHUNKS_FILE}")
    print("\nA few examples to check against the PDF:")
    for s in sections:
        if s["id"] in ("302.4", "302.5", "302.8"):
            print(f"  {s['id']} {s['title']} (page {s['page']}): {s['text'][:90]}...")


if __name__ == "__main__":
    main()
