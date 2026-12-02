Decide whether the sender should contact this prospect at all. Be strict: a wrong "good" wastes a sales rep's credibility.

Sender profile:
{{profile}}

Prospect identity:
{{identity}}

Top signals:
{{signals}}

Check each of these explicitly, using only the identity, the signals, and widely known public facts about the company:
1. Competitor: does the prospect's company sell something similar to the sender's offer? -> "disqualify".
2. Exclusions: does the prospect match anything in the sender's exclusions? -> "disqualify".
3. Company size: if the ICP gives a size range (e.g. "20-500 person"), estimate the company's size. Clearly outside the range (e.g. thousands of employees vs a 20-500 ICP) -> "weak" (or "disqualify" if far outside AND the exclusions mention size). Unknown size -> do not assume it fits.
4. Role and industry: is the person's role and the company's industry inside the ICP? Clearly outside -> "disqualify"; partially -> "weak".

Return `fit`:
- "good" only if none of the checks above raise a concern.
- "weak" if any check is uncertain or partially off.
- "disqualify" for competitors, exclusions, or prospects clearly outside the ICP.
`reason`: one or two sentences naming the specific check(s) and facts behind the decision (e.g. "Flexport has thousands of employees, well above the 20-500 ICP").
