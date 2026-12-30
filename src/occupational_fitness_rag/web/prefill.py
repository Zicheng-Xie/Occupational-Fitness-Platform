"""Conservative, source-linked extraction of explicit form actions.

Guideline pages are context, not proof that an action applies to a patient.
Only an explicit current action in the note can select a checkbox here.
"""

import re

ACTION_PATTERNS = {
    "corrective_lenses": (r"corrective lenses|glasses|contact lenses", 220),
    "hearing_aid": (r"hearing aids?", 120),
    "other_aid": (r"hand controls|vehicle modifications?|adaptive devices?|other aids?", 33),
    "local_doctor_referral": (r"(?:GP|local doctor|general practitioner)(?: referral)?", 56),
    "specialist_referral": (
        r"specialist|cardiologist|neurologist|ophthalmologist|audiologist|ENT specialist",
        56,
    ),
    "drug_test": (r"drug (?:test(?:ing)?|screen(?:ing)?)|urine toxicology", 201),
    "practical_driver_test": (
        r"practical driv(?:er|ing) (?:test|assessment)|on-road (?:test|assessment)",
        32,
    ),
    "other_management": (r"driver rehabilitation|driving retraining|other management", 34),
}


def explicit_form_actions(text: str) -> dict:
    """Keep unknown, negative, historical and conflicting mentions distinct."""
    # The web input joins the clinical record and the nurse note using this marker.
    note = text.split("Nurse note:", 1)[-1]
    result = {}
    for field, (pattern, page) in ACTION_PATTERNS.items():
        mentions = []
        for match in re.finditer(r"[^\n.!?;]+[.!?;]?", note):
            sentence = match.group().strip()
            target = re.search(r"\b(?:" + pattern + r")\b", sentence, re.I)
            if not target:
                continue
            lower = sentence.lower()
            # Accept a shared explicit requirement only for a complete list of aids.
            # Other mixed clauses retain manual scope review (negation, conditions, etc.).
            aid = r"(?:a |an |the )?(?:corrective lenses|glasses|contact lenses|hearing aids?|hand controls|vehicle modifications?|adaptive devices?|other aids?)(?: for driving)?"
            shared_requirement = re.fullmatch(
                rf"(?:(?:the )?(?:patient|driver) )?(?:requires?|needs?) {aid}(?:(?:,\s*(?:and\s+)?|\s+and\s+){aid})+[.!]?",
                sentence,
                re.I,
            )
            mixed = (
                sum(
                    bool(re.search(r"\b(?:" + p + r")\b", sentence, re.I))
                    for p, _ in ACTION_PATTERNS.values()
                )
                > 1
            )
            if re.search(r"\b(family|father|mother|brother|sister|wife|husband)\b", lower):
                state = "uncertain"
            elif mixed and not shared_requirement:
                state = "uncertain"
            elif re.search(r"\b(no|not|without|declined|refused|cancelled)\b", lower):
                state = "not_recommended"
            elif (
                re.search(r"\b(consider|may|might|if|possible|possibly|discuss|uncertain)\b", lower)
                or "?" in sentence
            ):
                state = "uncertain"
            elif re.search(
                r"\b(previously|previous|history|historical|last year|ago)\b|\b(?:19|20)\d{2}\b",
                lower,
            ):
                state = "historical"
            elif re.search(
                r"\b(recommend\w*|requir\w*|needs?|arrang\w*|order\w*|refer\w*|request\w*|schedul\w*|book\w*|plan\w*)\b",
                lower,
            ):
                state = "recommended"
            elif (
                field in {"corrective_lenses", "hearing_aid", "other_aid"}
                and re.search(r"\b(driving|drive)\b", lower)
                and re.search(r"\b(uses?|wears?)\b", lower)
            ):
                state = "recommended"
            else:
                state = "uncertain"
            mentions.append({"quote": sentence, "status": state})
        states = {m["status"] for m in mentions}
        status = (
            next(iter(states)) if len(states) == 1 else "conflicting" if states else "not_mentioned"
        )
        reasons = {
            "recommended": "The nurse note explicitly records this action or driving aid. Confirm its current applicability.",
            "not_recommended": "The note contains a negative or declined action; left unchecked for review.",
            "uncertain": "A mention is present, but a definite current instruction is not established.",
            "historical": "Historical information does not establish a current requirement.",
            "conflicting": "Conflicting statements require clinician resolution.",
            "not_mentioned": "No explicit supported instruction was identified; left blank for review.",
        }
        result[field] = {
            "status": status,
            "value": True
            if status == "recommended"
            else False
            if status == "not_recommended"
            else None,
            "reasons": [reasons[status]],
            "patient_quotes": [m["quote"] for m in mentions],
            "source_ids": [],
            "guideline_context": {"pdf_page": page, "url": f"/guideline/ap_g56_22.pdf#page={page}"},
        }
    return result
