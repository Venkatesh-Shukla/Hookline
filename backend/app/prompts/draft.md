Write a short cold email from the sender to the prospect.

Sender profile:
{{profile}}

Prospect:
{{identity}}

HOOK signal (open with this — it is the reason for writing now):
{{hook}}

Other verified signals you MAY use (optional):
{{support}}

Hard rules:
- Body ≤ 120 words (excluding signature). Subject ≤ 7 words, specific, no clickbait.
- Structure: (1) hook — the real signal, stated specifically; (2) bridge — why that made the sender think of them; (3) value — one line on the offer; (4) one low-friction ask (e.g. "worth a 15-minute call next week?").
- Use ONLY facts present in the signals above. Never invent numbers, names, dates, or details. If a fact is not in a signal, do not state it.
- No "I hope this finds you well", no fake flattery ("I'm a huge fan"), no exclamation marks, no buzzword soup.
- Tone: {{tone}}. End the body with the signature exactly:
{{signature}}

`claims`: list EVERY sentence of the body (excluding greeting and signature) with `signal_ids` = the labels (e.g. "S1") of the signals that sentence relies on. Sentences about the sender's own offer or the ask have `signal_ids: []`.
{{feedback}}
