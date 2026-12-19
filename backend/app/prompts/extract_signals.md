Extract concrete, public facts about this person from the pages below. They will be used to personalise an outreach message.

Person: {{name}} (company: {{company}}).

Sources (each starts with [SOURCE n]):
{{sources}}

Rules (follow exactly):
1. `evidence_snippet` MUST be copied VERBATIM from the source text (exact characters, max 300 chars). Never paraphrase inside the snippet. Facts whose snippet is not an exact substring are discarded automatically.
2. `claim` is one plain sentence stating the fact, supported entirely by the snippet. No speculation.
3. `about` = "person" if the fact is about {{name}} personally (their post, project, talk, quote, role), else "company".
4. `type` is one of: funding, hiring, product_launch, press, person_content, role_change, company_news, pasted_context, interest, other. Use pasted_context for facts from the source marked "pasted by user" that fit no other type.
   - `interest` (about = "person"): a professional topic {{name}} repeatedly writes, posts, speaks or builds things about. Phrase it as what they write/talk/build about; never guess personal traits.
   - `person_content`: a specific post, quote, project, talk or interview by {{name}}.
5. `published_at` = YYYY-MM-DD only if the source states a date for this fact, else null. Do not invent dates.
6. Include sensitive facts too (layoffs, lawsuits, health, politics, personal life): they are filtered later, but must stay visible to the user.
7. Ignore facts about other people. Max 15 facts. `source_index` = n of the source.
