"""Conservative typo correction for hub names and cargo terms.

Only words of five or more letters are corrected, one edit away (adjacent swaps
count as one edit), and never when the word is ordinary English that happens to sit
near a hub or cargo term ("settle" vs "Seattle"). A hub name two edits away, or a
typo equally close to two hubs, becomes a question instead of a guess.
"""
import json
import re

# Ordinary words within one or two edits of a hub or cargo term. Never corrected.
COMMON = set("""settle settled setter denser dense boston's dallas's austin's miami's
refer referred variables austen bolton portman chicano boson denier seabed seared sealer hazrat freeze freezes seated scaled dedicated dedicate decimate secured securely secures secret
lithe class grass child chiller hazard hazards
fragility delicacy delicately electric electrical election electron
portal porter charlotte's chicago's houses housing hounds phoenix's denver's
about after again along among around because before being below between could
during every first great large later might never other place point right since
small still their there these thing think those three today under until where
which while would""".split())


def osa(a, b, limit=2):
    """Optimal string alignment distance, cut off early above `limit`."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2, prev = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = a[i-1] != b[j-1]
            cur[j] = min(prev[j] + 1, cur[j-1] + 1, prev[j-1] + cost)
            if i > 1 and j > 1 and a[i-1] == b[j-2] and a[i-2] == b[j-1]:
                cur[j] = min(cur[j], prev2[j-2] + 1)
        if min(cur) > limit:
            return limit + 1
        prev2, prev = prev, cur
    return prev[-1]


def allowed(word):
    """Edits tolerated for a term of this length: none under 5 letters."""
    n = len(word.replace(" ", ""))
    return 0 if n < 5 else 1 if n < 8 else 2


def _close(candidate, term):
    limit = allowed(term)
    if not limit or len(candidate.replace(" ", "")) < 5 or candidate == term or candidate[0] != term[0] or candidate in COMMON:
        return None
    d = osa(candidate, term, limit)
    return d if d <= limit else None


def hub_vocabulary(hubs):
    vocab = {}
    for ident, hub in hubs.items():
        for alias in [hub["name"]] + json.loads(hub["aliases"]):
            vocab.setdefault(alias.lower(), ident)
    return vocab


def correct_hubs(text, hubs):
    """Return (text with hub typos corrected, corrections, questions)."""
    vocab = hub_vocabulary(hubs)
    exact = {a for a in vocab if re.search(r"\b" + re.escape(a) + r"\b", text)}
    words = list(re.finditer(r"[a-z]+", text))
    taken, edits, corrections, questions = set(), [], [], []
    for size in (3, 2, 1):  # longest phrases first: "san antonoi" before "san"
        for i in range(len(words) - size + 1):
            span = range(i, i + size)
            if taken & set(span):
                continue
            start, end = words[i].start(), words[i+size-1].end()
            phrase = " ".join(w[0] for w in words[i:i+size])
            if phrase in vocab:
                continue
            scored = {}
            for alias, ident in vocab.items():
                if alias.count(" ") + 1 != size or alias in exact:
                    continue
                d = _close(phrase, alias)
                if d is not None and d < scored.get(ident, (99,))[0]:
                    scored[ident] = (d, alias)
            if not scored:
                continue
            best = min(d for d, _ in scored.values())
            winners = sorted((ident, alias) for ident, (d, alias) in scored.items() if d == best)
            taken |= set(span)
            if len(winners) > 1:
                names = " or ".join(hubs[i]["name"] for i, _ in winners)
                questions.append(f'Which hub did you mean by "{phrase}": {names}? Set the structured fields.')
                continue
            ident, alias = winners[0]
            if best > 1:
                # Two edits away is often a different real place ("Poland", "Austen"): confirm it.
                questions.append(f'Did you mean {hubs[ident]["name"]} by "{phrase}"? Confirm the hub or set the structured fields.')
                continue
            edits.append((start, end, alias))
            corrections.append({"typed": phrase, "hub": ident})
    for start, end, alias in sorted(edits, reverse=True):
        text = text[:start] + alias + text[end:]
    return text, corrections, questions


def cargo_vocabulary():
    """Plain words from the shared cargo table, plus the stems its patterns spell out."""
    from app.cargo import CARGO_TERMS
    words = {t for terms in CARGO_TERMS.values() for t in terms if re.fullmatch(r"[a-z]+", t)}
    return words | {"refrigerated", "refrigeration", "breakable", "breakables", "electronics", "glassware",
                    "ceramics", "valuables", "jewelry", "jewellery", "freezer", "perishable", "perishables",
                    "flammable", "corrosive", "explosive", "explosives", "aerosol"}


CARGO_WORDS = None


def correct_cargo(text):
    """Return (text with cargo-term typos corrected, corrections)."""
    global CARGO_WORDS
    if CARGO_WORDS is None:
        CARGO_WORDS = cargo_vocabulary()
    corrections = []
    def fix(match):
        word = match[0]
        if word in CARGO_WORDS:
            return word
        # Cargo words get at most one edit: longer words have many near neighbours
        # ("duplicate" and "delicate", "exclusive" and "explosive").
        hits = sorted({(d, term) for term in CARGO_WORDS if (d := _close(word, term)) is not None and d <= 1})
        if not hits or (len(hits) > 1 and hits[0][0] == hits[1][0]):
            return word
        corrections.append({"typed": word, "term": hits[0][1]})
        return hits[0][1]
    return re.sub(r"[a-z]+", fix, text), corrections
