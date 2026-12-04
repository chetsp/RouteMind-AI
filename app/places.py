"""Place nicknames, regions and places that are not hubs.

A nickname that can only mean one hub ("Vegas", "DFW", "Salt Lake") is rewritten to
that hub's name before parsing. A region ("Texas", "SoCal", "the Pacific Northwest")
or a real place that is not a hub ("SF", "Toronto") is never guessed: it becomes a
question that names the candidate or nearest hubs, and its words are masked so a hub
name inside it ("New York state") is not picked up as a hub.
"""
import json
import re

# Unambiguous nicknames and abbreviations for a single hub.
NICKNAMES = [
    (r"(?<!las )\bvegas\b|\bsin city\b", "LAS"),
    (r"\bsalt lake\b(?! city)", "SLC"),
    (r"\bdallas\s*[-/]?\s*(?:fort|ft\.?)\s+worth\b|\bdfw\b|\bmetroplex\b", "DAL"),
    (r"\bh-?town\b", "HOU"),
    (r"\bchi-?town\b|\bchi-?city\b|\bthe windy city\b", "CHI"),
    (r"\bbeantown\b", "BOS"),
    (r"\bthe big apple\b", "NYC"),
    # "NY" / "N.Y." on its own is the city hub; "NY state" and "upstate NY" stay regions.
    (r"(?<!upstate )(?<![\w.])n\.?y\.?(?!\s*state)(?![\w.])", "NYC"),
    (r"\bmile high city\b", "DEN"),
    (r"\bsatx\b", "SAT"),
    (r"\bhotlanta\b|\bthe atl\b", "ATL"),
    (r"(?<![\w.])l\.a\.?(?![\w.])", "LAX"),
]

# Regions: label, pattern, hubs inside the region. Always asked, even with one hub.
REGIONS = [
    ("Texas", r"\btexas\b|\btx\b", ["AUS", "DAL", "HOU", "SAT"]),
    ("Southern California", r"\bso-?cal\b|\bsouthern california\b", ["LAX"]),
    ("Northern California", r"\bnor-?cal\b|\bnorthern california\b", ["FRE"]),
    ("California", r"\bcalifornia\b|\bcali\b", ["FRE", "LAX"]),
    ("the Pacific Northwest", r"\b(?:the )?pacific northwest\b|\bpnw\b", ["PDX", "SEA"]),
    ("the West Coast", r"\b(?:the )?west coast\b", ["FRE", "LAX", "PDX", "SEA"]),
    ("the East Coast", r"\b(?:the )?east coast\b", ["ATL", "BOS", "CLT", "MIA", "NYC"]),
    ("the Southwest", r"\b(?:the )?southwest\b", ["LAS", "PHX"]),
    ("the Southeast", r"\b(?:the )?southeast\b", ["ATL", "CLT", "MIA"]),
    ("the Northeast", r"\b(?:the )?northeast\b|\bnew england\b", ["BOS", "NYC"]),
    ("the Midwest", r"\b(?:the )?midwest\b", ["CHI"]),
    ("the Carolinas", r"\b(?:the )?carolinas\b|\bnorth carolina\b", ["CLT"]),
    ("Arizona", r"\barizona\b", ["PHX"]),
    ("Nevada", r"\bnevada\b", ["LAS"]),
    ("Utah", r"\butah\b", ["SLC"]),
    ("Colorado", r"\bcolorado\b", ["DEN"]),
    ("Oregon", r"\boregon\b", ["PDX"]),
    ("Washington", r"\bwashington(?: state)?\b(?!,? ?d\.?c\b)", ["SEA"]),
    ("Illinois", r"\billinois\b", ["CHI"]),
    ("Georgia", r"\bgeorgia\b", ["ATL"]),
    ("Florida", r"\bflorida\b", ["MIA"]),
    ("Massachusetts", r"\bmassachusetts\b", ["BOS"]),
    ("New York State", r"\bnew york state\b|\bupstate new york\b|\bny state\b|\bupstate ny\b", ["NYC"]),
]

# Real places that are not hubs, with the nearest hub to suggest (None: outside the network).
NON_HUBS = [
    ("San Francisco", r"\bsan francisco\b|(?<![\d,.]\s)(?<![\d,.])\bsf\b|\bfrisco\b", "FRE"),
    ("Oakland", r"\boakland\b", "FRE"), ("San Jose", r"\bsan jose\b", "FRE"),
    ("Silicon Valley", r"\bsilicon valley\b", "FRE"), ("Sacramento", r"\bsacramento\b", "FRE"),
    ("San Diego", r"\bsan diego\b", "LAX"), ("Orange County", r"\borange county\b", "LAX"),
    ("Long Beach", r"\blong beach\b", "LAX"), ("Tucson", r"\btucson\b", "PHX"),
    ("Scottsdale", r"\bscottsdale\b", "PHX"), ("Fort Worth", r"\b(?:fort|ft\.?) worth\b", "DAL"),
    ("Galveston", r"\bgalveston\b", "HOU"), ("Boulder", r"\bboulder\b", "DEN"),
    ("Tacoma", r"\btacoma\b", "SEA"), ("Newark", r"\bnewark\b", "NYC"), ("Brooklyn", r"\bbrooklyn\b", "NYC"),
    ("New Jersey", r"\bnew jersey\b", "NYC"), ("Orlando", r"\borlando\b", "MIA"), ("Tampa", r"\btampa\b", "MIA"),
    ("Raleigh", r"\braleigh\b", "CLT"), ("Reno", r"\breno\b", None),
    ("Washington, DC", r"\bwashington,? ?d\.?c\.?(?!\w)|(?<!\w)d\.c\.(?!\w)", None),
    ("Philadelphia", r"\bphiladelphia\b|\bphilly\b", None), ("Detroit", r"\bdetroit\b", None),
    ("Minneapolis", r"\bminneapolis\b", None), ("St. Louis", r"\b(?:st\.?|saint) louis\b", None),
    ("Kansas City", r"\bkansas city\b", None), ("Nashville", r"\bnashville\b", None),
    ("New Orleans", r"\bnew orleans\b|\bnola\b", None), ("Albuquerque", r"\balbuquerque\b", None),
    ("Toronto", r"\btoronto\b", None), ("Vancouver", r"\bvancouver\b", None), ("Montreal", r"\bmontreal\b", None),
    ("Mexico", r"(?<!new )\bmexico(?: city)?\b", None), ("Canada", r"\bcanada\b", None),
]

# Capitalized words after "from"/"to" that are not places.
NOT_PLACES = set("""i me us you we it them there here the a an our my your their this that next
monday tuesday wednesday thursday friday saturday sunday today tomorrow tonight
january february march april may june july august september october november december
jan feb mar apr jun jul aug sep sept oct nov dec asap eod eow usd cheapest fastest
direct fragile secure refrigerated hazmat budget deadline pallets pallet ship send move
cobalt mesa glacier atlas copper prairie harbor orion juniper summit express freight ground
cold chain value industrial pallet regulated protected general care secure""".split())

FROM = r"(?:from|out of|leaving|departing)"
TO = r"(?:to|into|towards?|bound for|headed for|heading to)"


def _names(idents, hubs):
    names = [hubs[i]["name"] for i in idents]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]


def _role(before):
    before = before[-30:]
    if re.search(r"\b" + FROM + r"\s+(?:the\s+)?(?:our\s+)?$", before): return "origin"
    if re.search(r"(?:\b" + TO + r"\s+(?:the\s+)?(?:our\s+)?|->\s*|→\s*)$", before): return "destination"
    return None


def apply_nicknames(text, hubs):
    """Rewrite single-hub nicknames to the hub's own name."""
    for pattern, ident in NICKNAMES:
        if ident in hubs:
            text = re.sub(pattern, hubs[ident]["name"].lower(), text)
    return text


def _non_hub_question(label, role, nearest, hubs):
    which = role or "origin or destination"
    if nearest:
        name = hubs[nearest]["name"]
        return (f'{label} is not a hub in this network; the nearest hub is {name}. '
                f'Use {name} as the {which}, or choose another supported hub.')
    return (f'{label} is not a hub in this network. Choose a supported {which} hub: '
            f'{_names(sorted(hubs, key=lambda i: hubs[i]["name"]), hubs)}.')


def place_questions(text, hubs):
    """Find regions and non-hub places in lowercased text.

    Returns (text with those mentions masked, questions, roles the mentions took).
    """
    questions, roles, spans = [], [], []
    def scan(table, make):
        nonlocal text
        for label, pattern, target in table:
            for m in re.finditer(pattern, text):
                if any(s < m.end() and m.start() < e for s, e in spans):
                    continue
                role = _role(text[:m.start()])
                question = make(label, role, target)
                questions.append(question[0].upper() + question[1:])
                roles.append(role)
                spans.append((m.start(), m.end()))
    def region(label, role, idents):
        idents = [i for i in idents if i in hubs]
        which = role or "origin or destination"
        if not idents:
            return _non_hub_question(label, role, None, hubs)
        if len(idents) == 1:
            name = hubs[idents[0]]["name"]
            return f'{label} is a region, not a hub. Did you mean {name} as the {which}? Confirm the hub or choose another.'
        return f'{label} covers several hubs: {_names(idents, hubs)}. Which one is the {which}?'
    scan(REGIONS, region)
    scan(NON_HUBS, lambda label, role, near: _non_hub_question(label, role, near if near in hubs else None, hubs))
    # Mask with a neutral word of the same shape so later cues and positions still line up.
    for s, e in sorted(spans, reverse=True):
        text = text[:s] + "somewhere" + text[e:]
    return text, questions, roles


def unknown_places(message, hubs, known_text):
    """Capitalized names after 'from'/'to' in the original message that are not hubs.

    `known_text` is the parsed text; names already handled there are skipped.
    """
    from app.fuzzy import correct_hubs, hub_vocabulary
    vocab = hub_vocabulary(hubs)
    questions, roles = [], []
    cue = r"(?i:\b(" + FROM + r"|" + TO + r")\s+(?:the\s+)?)"
    for m in re.finditer(cue + r"([A-Z][A-Za-z'.-]+(?:\s+[A-Z][A-Za-z'.-]+){0,2})", message):
        words = m[2].split()
        while words and words[-1].lower().strip(".") in NOT_PLACES:
            words.pop()
        if not words or words[0].lower() in NOT_PLACES:
            continue
        phrase = " ".join(words).lower().strip(".")
        if (phrase in vocab or any(re.search(r"\b" + re.escape(a) + r"\b", phrase) for a in vocab)
                or any(re.search(p, phrase) for _, p, _ in REGIONS + NON_HUBS)
                or any(re.search(p, phrase) for p, _ in NICKNAMES)):
            continue
        _, fixes, typo_questions = correct_hubs(phrase, hubs)
        if fixes or typo_questions:
            continue  # A typo of a hub: corrected or asked about elsewhere.
        role = "origin" if re.fullmatch(FROM, m[1].lower()) else "destination"
        questions.append(_non_hub_question(" ".join(words), role, None, hubs))
        roles.append(role)
    return questions, roles


def describe_unknown(value, role, hubs):
    """A question for a model-extracted place that did not resolve to a hub."""
    text = apply_nicknames(str(value).lower(), hubs)
    _, questions, _ = place_questions(text, hubs)
    if questions:
        return re.sub(r"origin or destination", role, questions[0])
    return _non_hub_question(str(value), role, None, hubs)


def nickname_hub(value, hubs):
    """The hub an unambiguous nickname names, or None."""
    value = value.casefold().strip()
    for pattern, ident in NICKNAMES:
        if ident in hubs and re.fullmatch(pattern, value):
            return ident
    return None
