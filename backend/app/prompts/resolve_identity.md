Identify which real person the user means, using ONLY the search results below.

Prospect as typed by the user:
- Name: {{name}}
- Company: {{company}}
- Domain hint: {{domain}}

Text the user pasted about the prospect (may be empty):
{{pasted_context}}

Search results:
{{results}}

Instructions:
- Return every plausible distinct person/company match as a candidate (max 4). Different companies with similar names are different candidates (e.g. "Nova Robotics" vs "Nova Health" vs "Nova.ai" when the user typed "Nova").
- `confidence` (0-1) = how likely this candidate is the person the user means. Be conservative:
  - > 0.7 only if at least two independent sources tie this exact person to this exact company, AND no other plausible person/company match appears in the results.
  - Common names (e.g. "Alex Chen", "John Smith") or generic company names (one common word) without a domain hint: return each distinct match and keep confidence at or below 0.6 unless the evidence is unambiguous.
  - If two candidates are about equally likely, give them similar confidence — do NOT guess.
  - People-search / directory sites alone are weak evidence.
- `evidence_urls` must be URLs from the search results above.
- If sources show the person has LEFT {{company}} and now works elsewhere, set `left_company: true` and `current_company` to the new employer. Otherwise `left_company: false`.
- `person_summary`: one neutral sentence on who they are, from the sources only.
- If nothing in the results matches the person, return an empty `candidates` list.
