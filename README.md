# Hookline

**Personalised outreach that never makes things up.** Paste someone's LinkedIn or website link and say what you want. Hookline reads the page, picks a real detail to open with, and writes a short cold email or LinkedIn note. Every claim is checked against its source before you see it. **It never sends anything.**

If there isn't enough real information, Hookline says so and stops. It does not invent personalisation.

## How it works

```mermaid
flowchart LR
  UI[React SPA<br/>Landing · Write · Run view · History] -- REST + SSE --> API[FastAPI]
  API --> R[Runner<br/>background asyncio task]
  R --> S1[1 read_links] --> S2[2 extract_signals] --> S3[3 rank_signals] --> S4[4 draft] --> S5[5 verify]
  S1 --> F[Jina Reader<br/>+ guarded direct fetch]
  S2 & S3 & S4 & S5 --> L[llm.py<br/>gemini · anthropic · openai · mock]
  R -- emit --> E[(run_events)] --> API
  R --> DB[(Postgres / SQLite)]
```

| Step | What happens |
|---|---|
| 1. Read links | LinkedIn must be a `linkedin.com/in/…` URL. Website, GitHub and blog links must be public `http(s)` URLs. Each page is read once. **A page is used only if it mentions the person's name**, so a wrong link can't bring in someone else's facts. LinkedIn usually blocks logged-out reading; when it does, the user is asked to paste the About text instead (the block is never worked around). |
| 2. Extract facts | The LLM extracts facts, each with a quote. **Quotes that aren't word for word in the page are dropped in code.** |
| 3. Pick a hook | Facts are scored for relevance, specificity and recency. Layoffs, lawsuits, deaths, scandals, health, politics and personal life are **never** used as a hook (the LLM's judgement plus a keyword backstop). Below the 0.35 score threshold, the run ends as `insufficient_signal`. |
| 4. Draft | A cold email (≤120 words, subject ≤7 words) or a LinkedIn note (≤300 characters), aimed at the user's goal. |
| 5. Verify | Every factual sentence is checked against the facts it cites, **and every number must appear in the cited quote**. Also checked: length limits, spam phrases, exclamation marks. On failure the draft is rewritten once with the failures fed back; anything still unsupported is underlined in red. |

Every LLM JSON reply is validated with Pydantic and retried once if invalid. Every step reports `ok | warn | fail` live over Server-Sent Events, so a run never hangs silently.

## Public demo: safe to share

- **Built-in examples** (3 fictional people on `.example` domains) run offline in about 3 seconds for free. Canned model replies stand in for the LLM; every code-side check runs for real.
- **Real links** run live on the configured LLM, with daily caps: per visitor (`DAILY_LIVE_RUNS_PER_IP`, default 5), across all visitors (`DAILY_LIVE_RUN_LIMIT`, default 40), and regenerations per run (`MAX_DRAFTS_PER_RUN`).
- **History** shows each visitor only their own runs and the built-in examples.
- **Link safety:** URL validation, plus a direct-fetch fallback that only connects to public IP addresses and re-checks every redirect, so it can't be pointed at internal services. Input size limits, security headers, a non-root Docker user, and an IP read from the right end of `X-Forwarded-For` so it can't be spoofed.
- **Owner key (hidden):** if `ACCESS_CODE` is set, opening the site once as `https://<your-site>/?key=<ACCESS_CODE>` stores it in that browser. It skips the daily caps, shows all runs in History, and allows deleting runs. It never appears in the UI.

| Built-in example | Shows | Expected |
|---|---|---|
| Maya Okafor (founder, email) | LinkedIn blocked → pasted text used; a made-up fact quote is dropped; the first draft invents "50 new hires" → caught → rewritten | `drafted` |
| Daniel Brooks (hiring manager, LinkedIn note) | Layoffs and a lawsuit on his site are excluded; the note uses his product post | `drafted` |
| Priya Raman (wrong link) | The website doesn't mention her and LinkedIn is blocked → refuses to write | `insufficient_signal` |

## Run locally

Requires Python 3.11+ and Node 20+.

```bash
cp .env.example .env              # LLM_PROVIDER=mock runs the built-in examples offline

cd frontend && npm install && npm run build && cd ..
cd backend && pip install -r requirements.txt
python -m uvicorn app.main:app --port 8000
# open http://localhost:8000
```

For frontend hot reload, run `npm run dev` in `frontend/` (it proxies `/api` to port 8000).

```bash
cd backend
python -m pytest tests                 # unit tests for the code-side checks (no network, no LLM)
python -m app.cli --fixture            # runs every built-in example, prints PASS/FAIL against expected outcome
python -m app.cli "Jane Doe" --website https://janedoe.dev --me "Your Name" \
    --about "CS student who built X" --goal "Ask about an internship" [--linkedin-note]
```

## Environment variables

| Var | Purpose |
|---|---|
| `LLM_PROVIDER` | `gemini` \| `anthropic` \| `openai` \| `mock` (offline, examples only) |
| `LLM_API_KEY` | Key for the chosen provider. Gemini's free AI Studio key works: a run makes about 4–6 calls. |
| `LLM_MODEL_FAST` / `LLM_MODEL_DRAFT` | Models for extraction/checks and for writing |
| `LLM_MAX_RPM` | Spaces out calls to stay under free-tier per-minute limits (Gemini default 10) |
| `JINA_API_KEY` | Optional. Higher rate limits for Jina Reader; the direct fetch covers outages. |
| `DATABASE_URL` | Postgres URL. Leave empty for local SQLite. |
| `ACCESS_CODE` | Optional hidden owner key (see above) |
| `DAILY_RUN_LIMIT_PER_IP` / `DAILY_LIVE_RUNS_PER_IP` / `DAILY_LIVE_RUN_LIMIT` / `MAX_DRAFTS_PER_RUN` | Daily caps (defaults 30 / 5 / 40 / 6) |
| `TRUSTED_PROXY_HOPS` | Reverse proxies in front of the app (Render = 1) |

## Deploy (Render)

`Dockerfile` is a multi-stage build: Node builds the SPA, and a Python image serves it plus the API on `$PORT`. `render.yaml` creates the web service and a Postgres database; set `LLM_API_KEY` (and optionally `ACCESS_CODE`) when prompted. Tables are created and migrated on startup (additive only, so databases from older versions keep working).

## API

```
POST  /api/runs                  {prospect_name, prospect_company?, linkedin_url?, website_url?, pasted_context?,
                                  sender_name, sender_context, goal, message_type: email|linkedin}
GET   /api/runs?status=&q=       your runs + built-in examples
GET   /api/runs/{id}             run + events + facts + drafts
GET   /api/runs/{id}/stream      SSE (replays stored events, then streams live ones; ends with "done")
POST  /api/runs/{id}/regenerate  {signal_id}   → rewrites with a different hook
PATCH /api/runs/{id}/draft       {edited_body}
POST  /api/runs/{id}/approve     marks approved (never sends)
GET   /api/config   GET /api/stats   GET /api/health
```

## Known limitations

- LinkedIn profiles usually can't be read without signing in; pasting the About text is the reliable path.
- Pipeline tasks run in-process: a server restart mid-run leaves that run as `running`.
- Edited drafts are not re-verified (the UI says so).
