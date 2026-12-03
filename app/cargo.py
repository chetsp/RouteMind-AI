"""One cargo vocabulary for the parser, retrieval and evidence checks.

Each supported capability lists the everyday phrases that map onto it. The parser,
the BM25/hash tokenizer and the evidence gate all read this table, so a term added
here is understood everywhere. A mapping only requests a capability; SQL carrier
flags still decide eligibility.
"""
import re

CARGO_TERMS = {
    "fragile": [r"fragile", r"delicate", r"breakables?", r"electronics?", r"glass(?:ware)?",
                r"ceramics?", r"porcelain", r"handle with care"],
    "secure": [r"secure", r"security", r"high.value", r"sealed", r"theft", r"valuables?",
               r"jewel(?:le)?ry"],
    "refrigerated": [r"refrigerat(?:ed|ion|or)", r"reefer", r"cold.chain", r"chilled", r"frozen",
                     r"freez(?:er|ing)", r"temperature.controlled", r"temperature.control", r"perishables?",
                     r"fridge", r"(?:keep|kept|keeping|stay|stays|staying)\s+(?:it\s+|them\s+|everything\s+)?(?:cold|cool|frozen|chilled)",
                     r"cold (?:stuff|goods|items|load|freight|storage|food)"],
    "hazmat": [r"hazmat", r"hazardous", r"dangerous.goods", r"lithium(?:.ion)?", r"flammables?",
               r"corrosives?", r"explosives?", r"aerosols?", r"un\s?\d{4}"],
}

PATTERNS = {cap: re.compile(r"\b(?:" + "|".join(terms) + r")\b") for cap, terms in CARGO_TERMS.items()}

# A negation cue directly before the term ("not fragile", "no hazmat", "without
# refrigeration", "non-hazardous") or directly after it ("security not needed").
_BEFORE = re.compile(r"(?:\bnon[- ]?|\b(?:not|no|without|isn'?t|aren'?t|never|don'?t need|doesn'?t need|"
                     r"no need (?:for|to)|don'?t need to|doesn'?t need to|remove|drop)\s+(?:the\s+|any\s+|a\s+|an\s+)?)$")
_AFTER = re.compile(r"^\s*(?:is\s+|are\s+)?(?:not\s+(?:needed|required|necessary)|unnecessary|isn'?t needed|aren'?t needed)\b")


def cargo_mentions(text):
    """Return (required, negated) capability sets found in lowercased text; they may overlap."""
    required, negated = set(), set()
    for cap, pattern in PATTERNS.items():
        for match in pattern.finditer(text):
            before = text[max(0, match.start()-30):match.start()]
            after = text[match.end():match.end()+30]
            if _BEFORE.search(before) or _AFTER.search(after):
                negated.add(cap)
            else:
                required.add(cap)
    # A capability both requested and negated ("electronics, but not fragile") is
    # returned in both sets; the caller asks instead of guessing.
    return required, negated


def canonicalize(text):
    """Replace every cargo phrase with its capability name (retrieval tokenizer)."""
    for cap, pattern in PATTERNS.items():
        text = pattern.sub(cap, text)
    return text
