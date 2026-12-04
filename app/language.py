"""Conservative normalization and explicit conversational operations.

These operations never manufacture schedules or silently relax a hard constraint.
The language-model parser emits the same operations as the offline parser.
"""
import re
from datetime import timedelta
from decimal import Decimal
from app.cargo import cargo_mentions
from app.informal import expand_shorthand

ONES = dict(zip("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), range(20)))
TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20,100,10)))
WORDS = "|".join([*ONES,*TENS,"hundred","thousand","and"])
NUMBER = rf"(?:{WORDS})(?:[ -]+(?:{WORDS}))*"


def number(text):
    current, total = 0, 0
    for token in text.replace('-', ' ').split():
        if token in ONES: current += ONES[token]
        elif token in TENS: current += TENS[token]
        elif token == 'hundred': current = (current or 1)*100
        elif token == 'thousand': total += (current or 1)*1000; current = 0
    return total+current


def normalize_language(message):
    text = expand_shorthand(message.lower())
    text = re.sub(r'\bhalf (?:a )?dozen\b','6',text)
    text = re.sub(rf'\b({NUMBER})\s+dozen\b',lambda m:str(number(m[1])*12),text)
    text = re.sub(r'\b(\d+)\s+dozen\b',lambda m:str(int(m[1])*12),text)
    text = re.sub(r'\b(?:a\s+)?dozen\b', '12', text)
    text = re.sub(r'\b(?:a\s+)?couple(?:\s+of)?\b', '2', text)
    # "two and a half grand", "one and a half k".
    text = re.sub(rf'\b({NUMBER})\s+and a half\s+(?:grand|k)\b', lambda m: '$'+str(number(m[1])*1000+500), text)
    text = re.sub(rf'\b({NUMBER})\s+grand\b', lambda m: '$'+str(number(m[1])*1000), text)
    # Spelled-out amounts of 100 or more right after a spending cue ("can spend fifteen hundred",
    # "don't go over twelve hundred") are dollars; a following unit ("under twenty pallets") wins.
    text = re.sub(rf"\b(spend(?:ing)?|over|under|below|budget(?: is| of|'s)?|max(?:imum)?(?: of)?|up to|at most|less than|no more than|cap(?:ped)? (?:of|at))\s+({NUMBER})\b"
                  rf"(?![ -]+(?:{WORDS})\b)(?!\s+(?:pallets?|plts?|skids?|stops?|transfers?|hours?|hrs?|days?|business|percent|%|dollars|bucks|grand|k\b|dozen))",
                  lambda m: m[0] if number(m[2]) < 100 else f'{m[1]} ${number(m[2])}', text)
    # The same for bare digits: "don't go over 1500" is dollars; units, dates and times are left alone.
    text = re.sub(r"\b(spend(?:ing)?|over|under|below|budget(?: is| of|'s)?|max(?:imum)?(?: of)?|up to|at most|less than|no more than|cap(?:ped)? (?:of|at))\s+"
                  r"(\d{3,}(?:,\d{3})*(?:\.\d{1,2})?)(?![\d,.:/-])(?!\s*(?:pallets?|plts?|skids?|stops?|transfers?|hours?|hrs?|days?|business|percent|%|"
                  r"miles?|mi\b|km|lbs?|pounds?|kg|tons?|units?|boxes|cases|cartons|pieces|dollars|bucks|grand|k\b|usd|am\b|pm\b))",
                  lambda m: f'{m[1]} ${m[2]}', text)
    text = re.sub(r'(?<!\w)\$?(\d+(?:\.\d+)?)\s*(?:grand|k)\b', lambda m: '$'+str(int(Decimal(m[1])*1000)), text)
    text = re.sub(rf'\b({NUMBER})\s+(?:dollars|bucks)\b', lambda m: '$'+str(number(m[1])), text)
    text = re.sub(r'\b(\d+(?:\.\d{1,2})?)\s+(?:dollars|bucks)\b',r'$\1',text)
    # "4,000 USD", "USD 4000" and "4000usd" become "$4,000"-style amounts.
    text = re.sub(r'(?<![\w$])(\d[\d,]*(?:\.\d{1,2})?)\s*(?:usd|us dollars)\b',r'$\1',text)
    text = re.sub(r'\busd\s*\$?\s*(\d[\d,]*(?:\.\d{1,2})?)',r'$\1',text)
    text = re.sub(rf'\b({NUMBER})\s+percent\b',lambda m:str(number(m[1]))+'%',text)
    text = re.sub(r'\b(\d+(?:\.\d+)?)\s+percent\b',r'\1%',text)
    text = re.sub(rf'\b({NUMBER})\s+(pallets?|plts?|skids?|stops?|transfers?|hours?|hrs?|days?|business days?)\b', lambda m: str(number(m[1]))+' '+m[2], text)
    return text


def context_operations(text):
    """Return only explicitly recognized edits, not inferred user intent."""
    fields = {}
    amount = r'\$\s*([\d,]+(?:\.\d{1,2})?)'
    cents = lambda s: int(Decimal(s.replace(',', ''))*100)
    extra = re.search(r'(?:more than|up to|at most|within|by)\s*'+amount+r'\s*(?:extra|more|additional)', text)
    if extra: fields['max_extra_cost_cents'] = cents(extra[1])
    delta = re.search(r'\b(increase|raise|reduce|lower|decrease)\s+(?:the\s+)?budget\s+by\s*'+amount, text)
    if delta:
        fields['budget_delta_cents'] = cents(delta[2]) * (-1 if delta[1] in {'reduce','lower','decrease'} else 1)
    if re.search(r'\b(?:arrive|deliver|get there)\s+earlier\b', text):
        fields['arrive_earlier'] = True
    for pattern, field in [(r'\b(?:remove|drop|no)\s+(?:the\s+)?budget(?:\s+(?:limit|ceiling|cap))?\b', 'max_budget_cents'),
        (r'\b(?:remove|drop)\s+(?:the\s+)?(?:deadline|delivery deadline)\b', 'delivery_deadline'),
        (r'\b(?:remove|drop)\s+(?:the\s+)?reliability(?:\s+requirement)?\b', 'min_on_time_rate')]:
        if re.search(pattern,text): fields[field] = None
    _, removed = cargo_mentions(text)
    if removed: fields['remove_capabilities']=sorted(removed)
    return fields


def resolve_operations(fields, previous, baseline):
    fields = dict(fields)
    questions, assumptions = [], []
    extra = fields.pop('max_extra_cost_cents', None)
    delta = fields.pop('budget_delta_cents', None)
    earlier = fields.pop('arrive_earlier', False)
    within = fields.pop('deadline_within_hours', None)
    removed = fields.pop('remove_capabilities', [])
    if 'required_capabilities' in fields or removed:
        fields['required_capabilities'] = sorted((set(previous.get('required_capabilities') or []) | set(fields.get('required_capabilities') or []))-set(removed))
    if extra is not None:
        if not baseline:
            questions.append('A verified previous plan is required to interpret an extra-cost limit. Set an absolute budget.')
        else:
            cap = baseline['total_cost_cents'] + extra
            existing = fields.get('max_budget_cents', previous.get('max_budget_cents'))
            if existing is not None: cap = min(cap,existing)
            fields['max_budget_cents'] = cap
            assumptions.append('Extra spending is measured from the previous recommended plan; the existing budget ceiling still applies.')
    if delta is not None:
        budget = previous.get('max_budget_cents')
        if budget is None or budget+delta < 0:
            questions.append('Set an absolute budget; there is no valid existing budget ceiling to adjust.')
        elif extra is not None or 'max_budget_cents' in fields:
            questions.append('Specify one budget change: an absolute ceiling, a budget adjustment, or an extra-cost limit.')
        else: fields['max_budget_cents'] = budget+delta
    if earlier:
        if not baseline:
            questions.append('A verified previous plan is required for earlier arrival. Set an explicit delivery deadline.')
        else:
            from app.optimizer import dt
            limit = dt(baseline['arrival_at'])-timedelta(seconds=1)
            existing = fields.get('delivery_deadline', previous.get('delivery_deadline'))
            if existing: limit = min(limit,dt(existing) if isinstance(existing,str) else existing)
            fields['delivery_deadline'] = limit.isoformat()
            fields['optimization_goal'] = 'fastest'
            assumptions.append('Earlier arrival means strictly before the previous recommended arrival time.')
    if within is not None:
        ready = fields.get('ready_at') or previous.get('ready_at')
        if 'delivery_deadline' in fields:
            questions.append('Which deadline applies: the relative one or the timestamp? Supply one delivery deadline timestamp.')
        elif not ready:
            questions.append(f'A deadline within {within:g} hours needs a start time. Provide the delivery deadline timestamp with date and timezone.')
        else:
            from app.optimizer import dt
            start = dt(ready) if isinstance(ready, str) else ready
            fields['delivery_deadline'] = (start + timedelta(hours=within)).isoformat()
            assumptions.append(f'The relative deadline is measured as {within:g} hours from the ready time.')
    return fields, questions, assumptions
