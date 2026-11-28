# Case-linked PDF evidence highlights

The local retrieval review links supplied guideline originals to focused yellow
marks on their original PDF page. Saved model decisions, model inputs, original
retrieval rankings and the source PDF remain unchanged.

## Links in the four review panels

- Evidence-to-patient checks link to the original cited by that exact check.
- Cross-chapter audit links to the supplied passage containing the reference.
  Target links appear only when those originals were actually supplied in this
  review. Missing targets remain labelled as missing, without invented links.
- Exact model input links each supplied original to its PDF page.
- Reproducibility lists PDF links for originals actually cited by the saved
  checks, alongside the existing technical record.

Each live link carries the exact review ID, source slot and, where applicable,
check number or explicit section reference. The server verifies the saved
payload, supplied source text, PDF document hash, page and source rectangle.
The client cannot submit arbitrary quotations or invent a supplied source.

## Highlight selection and rendering

Selection uses the original nurse note and the relevant check commentary to
match source sentences or clauses. It selects at most two focused excerpts,
plus a short governing pathway qualifier when needed, within a 620-character
budget. General headings and unrelated incidental examples are excluded.

This is a deterministic reading aid, not a clinical relevance classifier or a
new model assessment. If a sufficiently specific original span cannot be
selected and located, the reader explicitly shows the original page without
highlights. An unrelated or unconfirmed subtype is not highlighted just because
the model cited its source.

Original character offsets are aligned to words within the source's verified
PDF rectangle. Unicode normalization handles ligatures and whitespace. Repeated
sentences are located by their offsets rather than marking every occurrence.
A literal search fallback remains confined to the original source rectangle.

The PDF copy uses native per-line highlight annotations with soft golden yellow,
38% opacity and Multiply blending. The original PDF bytes are never overwritten.
The reader displays a high-resolution rendering of the actual annotated page,
with zoom controls and access to the complete annotated PDF and unmarked original.
This avoids dependence on a browser's embedded PDF plug-in.

The rendering approach was informed by the first-party
[PyMuPDF annotation example](https://github.com/pymupdf/PyMuPDF/blob/main/docs/samples/new-annots.py)
and the per-line marker layout in
[react-pdf-highlighter](https://github.com/agentcooper/react-pdf-highlighter/blob/main/src/components/Highlight.tsx).
No additional browser PDF library or external model service is required.

## Validation

`tests/test_pdf_evidence.py` checks original-byte preservation, exact source and
page boundaries, unrelated-text exclusion, repeated-sentence positioning,
cross-column isolation, annotation appearance, source/check restrictions and
the PDF/PNG/reader endpoints. JavaScript tests cover links in all four panels,
explicit missing targets and rejection of unsupplied sources.

The screenshot case was checked against the original PDF and in the live browser.
QA artifacts are under `.runtime/pdf-highlights/`; the source PDF hash remains
`5811cfbb29c4db2cec704033ec2ee31506e78445ed8108e72d324cbef780500c`.
