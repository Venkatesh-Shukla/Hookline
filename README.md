# Hookline

**Research-backed cold outreach drafts.** Name a prospect. Hookline researches them on the public web, finds the most relevant *real* hook, drafts a short email grounded in cited sources, verifies every claim, and hands the draft to you for review. **It never sends anything.**

If there isn't enough real signal, Hookline says so and stops. It does not invent personalisation.

## Who it's for

Anyone doing cold outreach, set up through a **sender profile** (who you are, what you offer, who you want to reach, who to never contact, tone):

- SDRs / AEs selling a SaaS product
- founders doing their own outbound
- students cold-emailing startups for internships

Two profiles are seeded: a SaaS seller ("Fieldnote") and a student looking for internships.

## Architecture

```mermaid
flowchart LR
  UI[React SPA<br/>New Run · Run View · Dashboard · Profiles] -- REST + SSE --> API[FastAPI]
  API --> R[Runner<br/>background asyncio task]
  R --> S1[1 resolve_identity] --> S2[2 gather_signals] --> S3[3 extract_signals] --> S4[4 rank_signals] --> S5[5 fit_check] --> S6[6 draft] --> S7[7 verify]
  S1 & S2 --> T[Tavily search<br/>24h cache]
  S2 --> J[Jina Reader]
  S1 & S3 & S4 & S5 & S6 & S7 --> L[llm.py<br/>anthropic · openai · gemini · mock]
  R -- emit --> E[(run_events)] --> API
  R --> DB[(Postgres / SQLite)]
```

**Prospect research.** Besides news, funding, hiring, launches, interviews and talks, stage 2 looks for the person's public profiles: LinkedIn, X, GitHub, Substack, Medium, YouTube and their website. A profile link is kept only when the person's name matches the result. **LinkedIn is never fetched or scraped.** Only the search engine's own snippet is used, and only when the name matches. Stage 3 extracts **interests** (professional topics the person repeatedly writes, posts or builds things about), each backed by a word-for-word quote. Interests go through the same sensitive-topic filter. Run View shows the result as a **Prospect brief**: profiles, what they talk about, and recent activity.

Each stage emits `running` and then `ok | warn | fail | needs_input | skipped`. Events are written to the DB and pushed to live SSE subscribers. `GET /api/runs/{id}/stream` first replays stored events, then streams live ones, and ends with `event: done`.

**Guarantees enforced in code, not just in prompts:**

| Guarantee | Where |
|---|---|
| Evidence snippets must be **verbatim** in the fetched page; any that aren't are dropped (and the count is shown) | `extract_signals.py` |
| Layoffs, lawsuits, deaths, scandals, health, politics and personal life are **never** used as hooks. Uses the LLM's judgement plus a keyword backstop. Excluded signals stay visible with a reason. | `rank_signals.py` |
| Below the 0.35 score threshold with no concrete company-level fallback, the run ends as `insufficient_signal`. No draft is written. | `rank_signals.py` |
| Competitors, excluded companies and prospects outside the ICP end as `disqualified` | `fit_check.py` |
| Every factual sentence is checked against the signals it cites. Every number must appear in the cited evidence. Also checked: word count ≤ 120, subject ≤ 7 words, spam phrases, exclamation marks, unknown or excluded signal IDs. On failure the draft is **regenerated once** with the failures fed back. If it still fails, the unsupported sentences are underlined in red. | `verify.py` |
| Every LLM JSON reply is validated with Pydantic. If parsing fails, the call is retried once with the error appended. | `llm.py` |
| Every stage catches its own exceptions and reports `fail`, so a run never hangs silently. Timeouts: search 15 s, fetch 15 s, LLM 60 s, each with one retry. | `runner.py`, wrappers |

## Run locally

Requires Python 3.11+ and Node 20+.

```bash
cp .env.example .env              # defaults to LLM_PROVIDER=mock (offline demo)

cd frontend && npm install && npm run build && cd ..
cd backend && pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000
# open http://localhost:8000
```

For frontend development with hot reload, run `npm run dev` in `frontend/` (it proxies `/api` to port 8000).

### CLI

```bash
cd backend
python -m app.cli "Maya Okafor" "Lumen Freight" [--domain x.com] [--profile "Fieldnote (SaaS)"] [--paste "..."]
python -m app.cli --fixture        # runs all 5 demo scenarios and prints PASS/FAIL against expected statuses
python -m pytest tests             # unit tests for the code-side checks
```

### Demo mode vs live mode

- **Demo mode** (`LLM_PROVIDER=mock`, the default): runs offline against `backend/tests/fixtures/demo_prospects.json`. The 5 prospects are **fictional**: invented people and companies on `.example` domains. Canned replies stand in for the model. Everything else runs for real: the verbatim-snippet check, scoring, the sensitive-topic filter, fit gating, claim and number verification, and the regenerate-once loop. The fixtures deliberately include a fabricated snippet (dropped) and an unsupported "50 new hires" claim (caught, then regenerated).
- **Live mode**: set `LLM_PROVIDER=anthropic|openai|gemini`, `LLM_API_KEY` and `TAVILY_API_KEY` to research real people.

### Free setup (Gemini via Google AI Studio)

```
LLM_PROVIDER=gemini
LLM_API_KEY=<AI Studio key>
TAVILY_API_KEY=<Tavily key>
LLM_MAX_RPM=10
```

- `LLM_MAX_RPM` spaces out Gemini calls so a run stays under the free-tier per-minute limit. A run makes about 7–9 model calls, so it takes about a minute.
- If Gemini still returns 429, Hookline waits for the `retryDelay` Gemini asks for and retries, up to 5 times. Each wait shows up in the timeline.
- If Gemini asks for a wait longer than 60 s (the daily quota is used up), the run fails right away with a clear message instead of hanging.
- Gemini safety blocks and invalid model names produce readable errors.
- Cost figures use Gemini's paid-tier list prices; the free tier actually costs $0.
- Nothing else needs to be paid for. Tavily's free tier is about 1,000 searches a month (a run uses about 11). Jina works without a key. SQLite or Neon's free tier covers the database. Render's free tier covers hosting (it sleeps when idle).

| # | Demo scenario | Expected |
|---|---|---|
| H | Maya Okafor · Lumen Freight: recently funded founder | `drafted`, person-level hook, all claims supported (after one regeneration) |
| 1 | Alex Chen · Nova: ambiguous | `needs_input`, then `drafted` once you pick a candidate |
| 2 | Priya Raman · Tidewell Studio: almost no footprint | `insufficient_signal` |
| 3 | Daniel Brooks · Harborline Logistics: layoffs and a lawsuit in the news, and he changed jobs | layoffs and lawsuit excluded, role change detected, `drafted` |
| 4 | Sam Ortega · Echoline AI: competitor of the sender | `disqualified` |

## Environment variables

| Var | Purpose |
|---|---|
| `DATABASE_URL` | Postgres URL (Neon / Supabase). Leave empty to use local SQLite. |
| `TAVILY_API_KEY` | Search |
| `JINA_API_KEY` | Optional. Higher rate limits for `r.jina.ai`. |
| `LLM_PROVIDER` | `anthropic` \| `openai` \| `gemini` \| `mock` |
| `LLM_API_KEY` | Key for the chosen provider |
| `LLM_MODEL_FAST` | Extraction, scoring, checks (default `claude-haiku-5-5`) |
| `LLM_MODEL_DRAFT` | Writing (default `claude-opus-5-5`; uses Anthropic's server-side refusal fallback) |
| `ACCESS_CODE` | Required to start runs when set. Use it on public deploys. |
| `DAILY_RUN_LIMIT_PER_IP` | Per-IP daily cap (default 20). Over the cap returns a friendly 429. |

## Deploy (Render)

`Dockerfile` is a multi-stage build: Node builds the SPA, and the Python image serves it plus the API with uvicorn on `$PORT`. `render.yaml` is included. Create a Postgres database on Neon or Supabase, then set `DATABASE_URL`, `TAVILY_API_KEY`, `LLM_API_KEY` and `ACCESS_CODE` in Render. Tables and seed profiles are created on startup.

## API

```
POST   /api/runs                 {prospect_name, prospect_company, prospect_domain?, pasted_context?, sender_profile_id, access_code}
GET    /api/runs?status=&q=&limit=
GET    /api/runs/{id}            run + events + signals + drafts
GET    /api/runs/{id}/stream     SSE (replay, then live; ends with "done")
POST   /api/runs/{id}/resolve    {candidate_index}   → resumes from stage 2
POST   /api/runs/{id}/regenerate {signal_id}         → re-runs stages 6–7 with that hook
PATCH  /api/runs/{id}/draft      {edited_body}
POST   /api/runs/{id}/approve    marks approved (never sends)
GET/POST /api/profiles   PUT /api/profiles/{id}
GET    /api/stats    GET /api/health
```

## Assumptions

- No LinkedIn scraping (it violates their ToS). Users paste LinkedIn text instead, and it is treated as a source (`pasted by user`).
- "Recent" means the last 6 months for news-type searches. Recency scores 1.0 at ≤ 30 days and decays to 0 at 12 months; undated facts score 0.3.
- A company-level fallback hook must still be concrete (specificity ≥ 0.5) and relevant (relevance ≥ 0.4). Baseline scores alone don't count.
- Cost figures are estimates: list token prices plus about $0.008 per Tavily search.

## Known limitations

- Pipeline tasks run in-process. A server restart mid-run leaves that run as `running`. A job queue would fix this.
- The per-IP rate limit trusts `X-Forwarded-For` (fine behind Render's proxy).
- Edited drafts are not re-verified. The UI says so.
- Demo mode only knows the 5 fixture prospects.
- No user accounts or billing (planned for v2). Public deploys are protected by an access code and a rate limit.

## What's next

Re-verify edited text on save · per-user accounts · batch runs from CSV · CRM export · a job queue (Redis/RQ) for durability · recorded live-search fixtures for regression tests.
