"""Case-specific, source-bound PDF highlights for the evidence review reader.

Selection is a presentation aid, never a new clinical judgment. Every excerpt
is copied from supplied evidence and located inside its verified PDF rectangle.
Inspired by PyMuPDF's new-annots.py and react-pdf-highlighter's per-line markers.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from threading import RLock

import pymupdf

PDF_LOCK = RLock()
MAX_EXCERPTS = 3
MAX_CHARACTERS = 620
STOP = set(
    """a an and are as at be been being by can could did do does for from had has
have he her his if in is it its may might not of on or our person patient people
she should so some than that the their them then there these they this those to
until was we were what when where whether which who will with would you your
also any both each following further given only other rather same such through
very without guideline evidence information sufficient insufficient standard
licence license driving driver fit fitness condition assessment review requires
required established meet meets met applicable applicable provide supplied
unconditional conditional guideline documented explicitly suggests therefore
determine needed requirement finding current""".split()
)
# Lexical query expansion only; these terms are not treated as clinical equivalence.
ALIASES = (
    {"blackout", "blackouts", "consciousness", "awareness", "unresponsive", "blank"},
    {"cause", "causes", "mechanism", "mechanisms", "diagnosis", "diagnosed", "ascertained"},
    {"cardiac", "cardiovascular", "rhythm", "arrhythmia", "arrhythmias"},
    {"seizure", "seizures", "epilepsy", "epileptic"},
    {"neurological", "neurology", "neurologist"},
    {"bp", "pressure", "systolic", "diastolic", "hypertension"},
    {"diabetes", "diabetic", "hypoglycaemia", "hypoglycemia", "insulin"},
    {"vision", "visual", "acuity", "eyesight"},
    {"hearing", "audiometry", "deafness", "hearingloss"},
)
STOP = {word.rstrip("s") for word in STOP}


def terms(text):
    words = {w.lower().rstrip("s") for w in re.findall(r"[A-Za-z][A-Za-z'-]*", text)}
    return {w for w in words if len(w) > 2 and w not in STOP}


def expanded(words):
    result = set(words)
    for group in ALIASES:
        stemmed = {w.rstrip("s") for w in group}
        if words & stemmed:
            result |= stemmed
    return result


def excerpts(source_text, note, checks=(), reference=None):
    """Select at most three short original spans; generic commentary adds no match."""
    clinical = terms(note)
    comments = terms(" ".join(c.get("comment", "") for c in checks))
    patient = terms(" ".join(c.get("patient_quote", "") for c in checks))
    context = expanded(clinical | patient)
    focused = expanded(comments & (clinical | patient | terms(source_text)))
    boundaries = (
        [0]
        + [
            m.end()
            for m in re.finditer(
                r"(?<=[.!?])\s+(?=[A-Z‘“(])|\n\s*\n|(?<=:)\s*(?=[•●])|\n(?=[•●])",
                source_text,
            )
        ]
        + [len(source_text)]
    )
    candidates = []
    uncertain = bool(
        terms(note) & {"pending", "uncertain", "unclear", "unconfirmed", "undetermined"}
    )
    unrelated_topics = (
        {"vasovagal", "faint", "fainting", "venepuncture"},
        {"mobile", "distraction", "inattention", "crash", "mishap"},
    )
    for start, end in zip(boundaries, boundaries[1:]):
        raw = source_text[start:end]
        left = len(raw) - len(raw.lstrip())
        quote = raw.strip()
        if len(quote) < 18:
            continue
        if quote.endswith(":"):
            continue
        words = terms(quote)
        direct = words & (clinical | patient)
        hits = words & context
        # Never highlight a paragraph simply because the model mentioned "guideline".
        specific = len(direct) >= 2 or any(len(w) >= 7 for w in direct)
        ref = bool(
            reference and re.search(r"(?<![\d.])" + re.escape(reference) + r"(?!\d|\.\d)", quote)
        )
        if not ref and any(words & topic and not clinical & topic for topic in unrelated_topics):
            continue
        if not (specific or len(hits) >= 2 or ref):
            continue
        if len(quote) > MAX_CHARACTERS:
            continue
        score = len(direct) * 3 + len(hits) + len(words & focused) * 2
        score /= 1 + len(words) / 30
        if uncertain and words & {"mechanism", "ascertained", "investigation", "undetermined"}:
            score += 5
        if ref:
            score += 15
        candidates.append(
            {"start": start + left, "end": start + left + len(quote), "text": quote, "score": score}
        )
    chosen, used = [], 0
    for candidate in sorted(candidates, key=lambda c: (-c["score"], c["start"])):
        if used + len(candidate["text"]) > MAX_CHARACTERS:
            continue
        chosen.append(candidate)
        used += len(candidate["text"])
        if len(chosen) == 2:
            break
    # Preserve the pathway qualifier of a selected table bullet, rather than
    # highlighting a threshold as if it were a complete licensing statement.
    if chosen and source_text.lstrip().startswith("A person") and ":" in source_text:
        end = source_text.index(":") + 1
        if end < 180 and all(c["start"] >= end for c in chosen):
            lead = source_text[:end].strip()
            if used + len(lead) <= MAX_CHARACTERS and len(chosen) < MAX_EXCERPTS:
                chosen.append({"start": 0, "end": end, "text": lead, "score": 0})
    return sorted(chosen, key=lambda c: c["start"])


@lru_cache(maxsize=4)
def _original(path, mtime, size):
    content = Path(path).read_bytes()
    return content, hashlib.sha256(content).hexdigest()


def compact(text):
    return re.sub(r"[\s\u00ad]", "", unicodedata.normalize("NFKC", text)).casefold()


def locate_quads(page, region, text, span):
    """Map source character offsets to PDF words, including repeated sentences."""
    words = page.get_text("words", clip=region, sort=False)
    stream, positions = "", []
    for word in words:
        start = len(stream)
        stream += compact(word[4])
        positions.append((start, len(stream), word))
    original = compact(text)
    offset = stream.find(original)
    if offset >= 0 and stream.find(original, offset + 1) < 0:
        start = offset + len(compact(text[: span["start"]]))
        end = offset + len(compact(text[: span["end"]]))
        selected = [word for left, right, word in positions if left < end and right > start]
        runs = []
        for word in selected:
            key = (word[5], word[6])
            if runs and runs[-1][0] == key:
                runs[-1][1] |= pymupdf.Rect(word[:4])
            else:
                runs.append([key, pymupdf.Rect(word[:4])])
        return [rect.quad for _, rect in runs]
    # PDF layout can change text extraction order. A bounded literal search is
    # safe only when the source itself contains this excerpt exactly once.
    needle = " ".join(span["text"].split())
    if compact(text).count(compact(needle)) != 1:
        return []
    return page.search_for(needle, clip=region, quads=True)


def highlighted_pdf(path, source, unit, note, checks=(), reference=None):
    """Return a full PDF copy and precise highlight metadata; leave source bytes intact."""
    path = Path(path)
    stat = path.stat()
    original, document_hash = _original(str(path), stat.st_mtime_ns, stat.st_size)
    text = source["source_text"]
    if (
        unit["evidence_text"] != text
        or hashlib.sha256(text.encode()).hexdigest() != source["text_sha256"]
        or unit["document_sha256"] != document_hash
        or source["pdf_page"] != unit["pdf_page"]
        or source["section"] != unit["section"]
    ):
        raise ValueError("The cited source does not match the supplied original PDF")
    exact = []
    seen = set()
    for check in checks:
        if "guideline_clause" not in check:
            continue
        span = check["guideline_span"]
        start, end = span["start"], span["end"]
        quote = text[start:end]
        if (
            0 <= start < end <= len(text)
            and (start, end) not in seen
            and quote == check["guideline_quote"]
            and sum(len(item["text"]) for item in exact) + len(quote) <= MAX_CHARACTERS
        ):
            exact.append({**span, "text": quote})
            seen.add((start, end))
        if len(exact) == MAX_EXCERPTS:
            break
    spans = exact if exact and not reference else excerpts(text, note, checks, reference)
    with PDF_LOCK, pymupdf.open(stream=original, filetype="pdf") as document:
        page_number = source["pdf_page"]
        if not 1 <= page_number <= len(document):
            raise ValueError("Cited PDF page is outside the original document")
        page = document[page_number - 1]
        region = pymupdf.Rect(unit.get("bbox", unit.get("bounding_box", ())))
        if region.is_empty or not page.rect.contains(region):
            raise ValueError("The original source has no valid PDF region")
        located = []
        for span in spans:
            quads = locate_quads(page, region, text, span)
            if not quads:
                continue
            annotation = page.add_highlight_annot(quads)
            annotation.set_colors(stroke=(1, 0.84, 0.22))
            annotation.set_opacity(0.38)
            annotation.set_blendmode("Multiply")
            annotation.set_info(title="Case-linked guideline wording", content=span["text"])
            annotation.update()
            located.append(
                {
                    "text": span["text"],
                    "start": span["start"],
                    "end": span["end"],
                    "rectangles": [list(q.rect) for q in quads],
                }
            )
        # Full page numbering and surrounding context are preserved.
        content = (
            document.tobytes(
                garbage=3, deflate=True, deflate_images=True, deflate_fonts=True, use_objstms=1
            )
            if located
            else original
        )
        return content, {
            "source_id": source["source_id"],
            "section": source["section"],
            "pdf_page": page_number,
            "printed_page": source.get("printed_page"),
            "excerpts": located,
            "highlighted": bool(located),
            "document_sha256": document_hash,
        }


def render_evidence_page(content, page_number):
    """A high-resolution fallback for browsers without an embedded PDF plug-in."""
    with PDF_LOCK, pymupdf.open(stream=content, filetype="pdf") as document:
        return (
            document[page_number - 1]
            .get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False, annots=True)
            .tobytes("png")
        )
