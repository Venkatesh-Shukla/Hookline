Extract outreach "signals" (concrete, recent, public facts) about this prospect from the sources below.

Prospect: {{name}}, {{title}} at {{company}}.

Sources (each starts with [SOURCE n]):
{{sources}}

Rules — follow exactly:
1. `evidence_snippet` MUST be copied VERBATIM from the source text (exact characters, max 300 chars). Never paraphrase inside the snippet. Signals whose snippet is not an exact substring are discarded automatically.
2. `claim` is one plain sentence stating the fact, supported entirely by the snippet. No speculation.
3. `about` = "person" if the fact is about {{name}} personally (their post, talk, interview, quote, role change), else "company".
4. `type` is one of: funding, hiring, product_launch, press, person_content, role_change, company_news, pasted_context, interest, other. Use pasted_context for facts from the source marked "pasted by user".
   - `interest` (about = "person"): a professional topic {{name}} repeatedly writes, posts, speaks or builds things about (e.g. "writes about dispatcher tooling", "maintains an open-source rate-card parser"). Phrase the claim as what they write/talk/build about — never guess personal traits, and skip personal-life, health, religion or political topics.
   - `person_content`: a specific post, quote, talk or interview by {{name}}.
5. `published_at` = YYYY-MM-DD if the source states a date for this fact, else null. Do not invent dates.
6. Include sensitive facts too (layoffs, lawsuits, health, politics, personal life) — they will be filtered later, but must be visible to the user.
7. Sources marked LinkedIn / social profiles are search-engine snippets; use them only for what the snippet literally says.
8. Ignore facts about other people/companies with similar names. Max 15 signals. `source_index` = n of the source.
