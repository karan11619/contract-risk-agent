"""
document.py - turn a contract file into clean text, then into numbered sections.

Splitting into sections matters: the agent searches and quotes sections
("C5 - TERMINATION") instead of reading the whole contract at once.
"""
import io
import re

MAX_SECTION_CHARS = 1500


def load_text(file_bytes: bytes, filename: str) -> str:
    """Read a .pdf, .txt or .md file and return its text."""
    name = filename.lower()
    if name.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(file_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n".join(pages)
        if len(text.strip()) < 50:
            raise ValueError(
                "Could not read text from this PDF. It may be a scanned image. "
                "Try a text-based PDF or a .txt file."
            )
        return text
    if name.endswith((".txt", ".md")):
        return file_bytes.decode("utf-8", errors="replace")
    raise ValueError("Please upload a .pdf or .txt file.")


# A top-level heading looks like "5. TERMINATION" or "ARTICLE 5" or "Section 5".
# Sub-clauses like "5.1 ..." stay inside their parent section.
HEADING = re.compile(r"^\s*(?:(?:ARTICLE|Article|SECTION|Section)\s+\d+|\d{1,2}\.(?!\d))\s*\S")


def split_into_sections(text: str):
    """Return a list of {"id", "title", "text"} dictionaries."""
    lines = [ln.rstrip() for ln in text.replace("\r", "").split("\n")]
    sections, current_title, current_lines = [], "Preamble", []

    def flush():
        body = "\n".join(l for l in current_lines if l.strip()).strip()
        if body:
            sections.append({"title": current_title, "text": body})

    for line in lines:
        if HEADING.match(line) and len(line) < 120:
            flush()
            current_title, current_lines = line.strip(), [line]
        else:
            current_lines.append(line)
    flush()

    # Fallback: no headings found -> group paragraphs into chunks of ~800 characters
    if len(sections) < 3:
        sections = []
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        buf = ""
        for p in paragraphs:
            if len(buf) + len(p) > 800 and buf:
                sections.append({"title": buf[:60].split("\n")[0], "text": buf})
                buf = ""
            buf = (buf + "\n\n" + p).strip()
        if buf:
            sections.append({"title": buf[:60].split("\n")[0], "text": buf})

    # Very long sections are split into parts so search results stay short
    final = []
    for s in sections:
        t = s["text"]
        if len(t) <= MAX_SECTION_CHARS:
            final.append(s)
            continue
        part, n = "", 1
        for sentence in re.split(r"(?<=[.;])\s+", t):
            if len(part) + len(sentence) > MAX_SECTION_CHARS and part:
                final.append({"title": f"{s['title']} (part {n})", "text": part})
                part, n = "", n + 1
            part = (part + " " + sentence).strip()
        if part:
            final.append({"title": f"{s['title']} (part {n})" if n > 1 else s["title"], "text": part})

    for i, s in enumerate(final, start=1):
        s["id"] = f"C{i}"
    return final
