Judge each signal for use as the opening "hook" of a cold email.

Sender profile:
{{profile}}

Prospect: {{identity}}

Signals:
{{signals}}

For every signal return:
- `label` (as given)
- `specificity` 0-1: 1 = concrete fact (number, named product, named role, named event); 0 = generic/vague.
- `relevance` 0-1: how naturally this fact connects to what the sender offers and who they want to reach (offer + ICP). 1 = obvious reason to reach out now.
- `sensitive`: true if it concerns layoffs, lawsuits, deaths, scandals, health, politics, religion, or personal/family life. Such topics must never be used as an outreach hook.
- `sensitive_reason`: short reason when sensitive, else null.
