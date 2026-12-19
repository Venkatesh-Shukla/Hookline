Judge each fact about the prospect as the opening "hook" of an outreach message.

Sender and their goal:
{{sender}}

Prospect: {{prospect}}

Facts:
{{signals}}

For every fact return:
- `label` (as given)
- `specificity` 0-1: 1 = concrete (number, named product, named project, named role, named event); 0 = generic/vague.
- `relevance` 0-1: how naturally this fact connects to who the sender is and what they want. 1 = an obvious reason to reach out now.
- `sensitive`: true if it concerns layoffs, lawsuits, deaths, scandals, health, politics, religion, or personal/family life. Such topics must never be used as a hook.
- `sensitive_reason`: short reason when sensitive, else null.
