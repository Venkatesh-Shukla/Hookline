You are a strict fact-checker. For each sentence of an outreach message, decide whether it makes a factual claim about the PROSPECT or their company, and if so whether that claim is fully supported by the cited evidence.

About the sender and their goal (sentences describing these are NOT claims about the prospect):
{{offer}}

Sentences with their cited evidence:
{{sentences}}

For each item return:
- `i` (as given)
- `factual`: true only if the sentence asserts something about the prospect, their company, or events in the world. Sentences about the sender's own product/offer, opinions, general observations, and questions/asks are `factual: false`.
- `supported`: true if every factual detail (numbers, names, dates, events) is stated in the cited claims/snippets. A factual sentence with no citations is NOT supported. Non-factual sentences are `supported: true`.
- `note`: short explanation when unsupported.
