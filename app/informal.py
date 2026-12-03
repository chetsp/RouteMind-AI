"""Casual and chat-style phrasing.

Requests typed in a hurry ("need 8 plts frm chi 2 atl asap, 3k tops, w/o reefer")
are rewritten into the plain wording the parser already understands, and fuzzy
quantities ("about 10 pallets", "10-12 pallets", "a truckload", "~$4k") become
questions instead of guesses. Everything here is a fixed, reviewable table: a
shorthand that could mean two things is left alone.
"""
import re

# (pattern, replacement) applied in order to lowercased text.
SHORTHAND = [
    # Contractions typed without the apostrophe ("dont need reefer", "isnt fragile").
    (r"\b(don|doesn|isn|aren|won|can|didn|shouldn|wouldn|haven|hasn|wasn|weren|ain)t\b", r"\1't"),
    (r"\bim\b", "i'm"),
    # "w/o" must become "without" before "w/" becomes "with", or the negation is lost.
    (r"(?<!\w)w/o(?!\w)", "without"),
    (r"(?<!\w)w/(?=\s|\w)", "with "),
    (r"\bb4\b", "before"),
    (r"\bthru\b", "through"),
    (r"\boutta\b", "out of"),
    (r"\bfrm\b", "from"),
    (r"\babt\b", "about"),
    (r"\bapprox\b\.?", "approximately"),
    (r"\bu\b(?!-)", "you"),
    (r"\bur\b", "your"),
    (r"\b(?:pls|plz|plse|pleez)\b", "please"),
    (r"\s&\s", " and "),
    (r"(?<=[a-z]) n (?=[a-z])", " and "),
    # Dates and times, so vague ones are asked about rather than silently ignored.
    (r"\b(?:tmrw|tmrow|tmr|tmw|tmrrw|tomoz|tomorow|tommorow|tommorrow|2moro|2morrow|2mrw)\b", "tomorrow"),
    (r"\b2day\b", "today"),
    (r"\b(?:2nite|2night|tonite)\b", "tonight"),
    (r"\bnxt\b", "next"),
    (r"\bwk\b", "week"),
    (r"\b(?:cob|eob|close of business|end of business)\b", "end of day"),
    (r"\b(by|on|this|next|until|till|til|before)\s+(mon|tues?|wed|thu|thur|thurs|fri|sat|sun)\b\.?",
     lambda m: m[1] + " " + {"mon": "monday", "tue": "tuesday", "tues": "tuesday", "wed": "wednesday",
                             "thu": "thursday", "thur": "thursday", "thurs": "thursday", "fri": "friday",
                             "sat": "saturday", "sun": "sunday"}[m[2]]),
    (r"\b(?:tues|thurs)\b", lambda m: {"tues": "tuesday", "thurs": "thursday"}[m[0]]),
    (r"\bfri\b", "friday"),
    # Misspelled units ("palets", "palettes", "pallettes"): the unit word, never a place or cargo term.
    (r"\b(?:pall?ett?e?s|pall?et|pall?ette|paletts|pallts|pallest|palltes)\b", lambda m: "pallets" if m[0].endswith("s") else "pallet"),
    # "a pallet", "one skid": a single unit.
    (r"\b(?:a single|a|one single|single)\s+(pallet|skid|plt)\b(?!\s*jack)", r"1 \1"),
    # "pallets: 7", "pallets x 7", "qty 7 pallets", "7x pallets".
    (r"\b(pallets?|skids?|plts?)\s*(?:[:=]|x|×|qty|count(?: of)?)\s*(\d+)\b", r"\2 \1"),
    (r"\b(\d+)\s*[x×]\s+(pallets?|skids?|plts?)\b", r"\1 \2"),
    (r"\bqty\s*:?\s*(\d+)\s+(pallets?|skids?|plts?)\b", r"\1 \2"),
]
_SHORTHAND = [(re.compile(p), r) for p, r in SHORTHAND]


def expand_shorthand(text):
    """Rewrite chat shorthand in lowercased text into plain words."""
    for pattern, replacement in _SHORTHAND:
        text = pattern.sub(replacement, text)
    return text


# Objective vocabulary, shared with the parser. A term is ignored when negated
# ("doesn't have to be cheap", "no rush"); see goal_mentions.
FASTEST = (r"\b(?:fastest|earliest|faster|earlier|quickest|soonest|asap|as soon as possible|urgent(?:ly)?|"
           r"rush(?:ed)?|fast|quick(?:ly)?(?! (?:question|q|one|note|check|thing)\b)|speedy|pronto|right away|"
           r"in a hurry|hurry|expedite[ds]?|expediting|hot ?shot|time.(?:sensitive|critical)|"
           r"need(?:ed)? (?:it|this|them|these) yesterday|straight away)\b|"
           # "yesterday lol", "by yesterday": urgency, unless it reports something that already happened.
           r"(?<!since )(?<!from )(?<!shipped )(?<!sent )(?<!left )(?<!arrived )(?<!picked up )(?<!delivered )\byesterday\b")
CHEAPEST = (r"\b(?:cheapest|cheaper|cheap(?:ly|o)?|on the cheap|lowest (?:cost|price|rate)|least expensive|"
            r"inexpensive(?:ly)?|affordable|economical(?:ly)?|low.?cost|best (?:price|rate|deal)|"
            r"minimi[sz]e (?:the )?costs?|keep (?:the )?costs? (?:down|low)|save (?:some )?(?:money|cash)|"
            r"budget.friendly|(?:without|won'?t|not) break(?:ing)? the bank)\b")

# A negator followed only by these words still negates the term after them:
# "not in a rush", "doesn't need to be the cheapest", "don't care about speed".
_FILLER = set("""have has had to be need needs needed the a an really necessarily that too very care
about worried looking for want wanna going gonna in it this matter super all so-called
particularly especially""".split())
_NEGATOR = re.compile(r"(?:\bnot|n't|\bno|\bnever|\bwithout)\s+((?:[\w']+\s+){0,4})$")


def negated(text, start):
    """True when the term starting at `start` is negated by a nearby negator."""
    m = _NEGATOR.search(text[max(0, start-45):start])
    return bool(m) and all(w in _FILLER for w in m[1].split())


def goal_mentions(pattern, text):
    """Mentions of an objective that are not negated ("not the cheapest", "no rush")."""
    return [m for m in re.finditer(pattern, text)
            # "without breaking the bank" carries its own negation and means cheap.
            if m[0].startswith(("without", "won", "not")) or not negated(text, m.start())]


UNIT = r"(?:pallets?|plts?|skids?)"
_APPROX = r"(?:~\s*|\b(?:about|around|roughly|approximately|nearly|almost|close to|at least|up to|or so|maybe)\s+)"
# "like 20 pallets" is chat filler around a stated count, not an estimate; "like 20ish" is still caught by -ish.

# "up to $3,000" is a ceiling, not an estimate.
_APPROX_MONEY = _APPROX.replace("at least|up to|", "")


def quantity_questions(text):
    """Questions for pallet counts that are a range, approximate or a truck size."""
    rng = re.search(r"(?<![\d.])(\d+)\s*(?:-|–|to|or)\s*(\d+)\s*" + UNIT + r"\b", text)
    if rng and rng[1] != rng[2]:
        return [f"You gave a range of {rng[1]} to {rng[2]} pallets. How many pallets exactly?"]
    approx = (re.search(_APPROX + r"(\d+)\s*" + UNIT + r"\b", text)
              or re.search(r"\b(\d+)\s*-?\s*ish\s*" + UNIT + r"\b", text)
              or re.search(r"\b(\d+)\s*" + UNIT + r"\s+or so\b", text))
    if approx:
        return [f"About {approx[1]} pallets is an estimate. How many pallets exactly?"]
    if not re.search(r"\d+\s*" + UNIT + r"\b", text) and re.search(
            r"\b(?:(?:full |half (?:a )?|partial )?truck ?loads?|full truck|half (?:a )?truck|ftl|ltl|container ?load)\b", text):
        return ["A truckload is not a pallet count, and capacity is planned per pallet. How many pallets are being shipped?"]
    return []


def approximate_budget(text):
    """An amount hedged with 'about', 'around' or '~' is asked about, not used as a ceiling."""
    m = re.search(_APPROX_MONEY + r"\$\s*(\d[\d,]*(?:\.\d{1,2})?)(?!\s*(?:extra|more|additional))", text) \
        or re.search(r"\$\s*(\d[\d,]*(?:\.\d{1,2})?)\s*(?:-?ish|or so)\b", text)
    if m:
        amount = m[1].replace(",", "")
        amount = f"{float(amount):,.2f}".removesuffix(".00")
        return f"About ${amount} is an estimate. What is the most the budget can be, in USD?"
    return None
