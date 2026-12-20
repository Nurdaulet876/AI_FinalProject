# SmartDocument AI – Intelligent Document Analysis Assistant

SmartDocument AI helps individuals and businesses understand contracts before they sign them. Upload a rental agreement, a service contract or an invoice (PDF, DOCX or TXT) and get:

- parties, amounts, deadlines and obligations;
- risky clauses (non-refundable payments, hidden fees, unilateral changes, unequal termination, auto-renewal, penalties, vague wording) and contradictions between clauses;
- a clause reference and a quote for every item, with the quote checked against the clause text;
- a chat that answers questions from the document only, citing clauses, or says the document does not contain the answer;
- a comparison of two versions of a contract: changed, added and removed clauses with highlighted words, an explanation with quotes from both versions, and which risks appeared, disappeared or changed. The result is not stored;
- a quality report comparing the pipeline with a single-prompt baseline.

The web interface is in Russian. Contracts in Russian and English are supported. The analysis is a hint, not legal advice. Scanned images are not supported (no OCR).

## How redaction works

Personal data is replaced with placeholders **before** anything is sent to the LLM or saved:

1. The text is extracted locally. The uploaded file is kept in a temporary folder only while the text is being read.
2. Exact rules find e-mail addresses, IBANs, IIN/BIN numbers, phone numbers and ID document numbers; further rules and [Natasha](https://github.com/natasha/natasha) (runs locally) find addresses and names.
3. Each value becomes a placeholder such as `[ФИО_1]` (person name) or `[ИИН_1]`; the same value gets the same placeholder.
4. The table "placeholder → real value" is returned to the browser once, kept in the tab's `sessionStorage` and never stored or logged on the server. Closing the tab discards it.
5. Chat questions are redacted the same way before they reach the LLM.
6. SQLite holds only redacted text and results. Documents are deleted after the retention period or on request. The original file name is not stored.
7. Upload is rejected without explicit consent. Logs contain no contract text or questions.
8. Every document belongs to an account. The server stores the account email and an Argon2 password hash ([FastAPI Users](https://github.com/fastapi-users/fastapi-users)); the session is an httpOnly cookie valid for 24 hours. Signing out clears the placeholder tables in the browser.

Redaction can miss things. Do not upload documents that must not be shown to third parties: with the Claude provider the redacted text goes to Anthropic (and, for chat search, to Google), with the Gemini provider to Google.

## Pages

| Address | What it does |
|---|---|
| `/register`, `/login` | account by email and password (at least 8 characters) |
| `/` | upload a contract, with consent, or try the sample |
| `/documents` | history with search and a filter by risk level |
| `/documents/:id` | analysis: overview, risks, chat |
| `/compare` | two versions of a contract side by side |
| `/quality` | quality of the system on the synthetic test set (not a score of your document) |
| `/privacy` | what is stored and what goes to Anthropic and Google (no sign-in needed) |
| `/settings` | retention period, data export, account deletion |

## Accounts and data

- **Stored per account:** email, Argon2 password hash, the chosen retention period, and for each document the redacted text, analysis, chat and search vectors. Other users get «404 not found» for your documents.
- **Retention:** 1, 7 or 30 days, 1 day by default (`DOC_TTL_HOURS` sets the default for users who have not chosen). The setting also applies to documents already uploaded, so shortening it deletes older ones at once. Expired documents are removed on the next access to the database.
- **Export:** `/settings` downloads a JSON file with everything above except the password hash and the vectors. Personal data from contracts appears as placeholders: the server never had the real values to give back.
- **Deletion:** removes the documents, chats, vectors, settings and the account after the password is entered again. Deleted SQLite rows are overwritten. Only the random ID of the deleted account is kept, so that an upload still in progress cannot save anything.
- There is no password reset.

## Running from a clean machine

Requirements: Git, Python 3.11 or newer, Node.js 20.19+ or 22.12+.

```bash
git clone https://github.com/Nurdaulet876/AI_FinalProject.git
cd AI_FinalProject
python -m venv .venv
```

Activate the environment: `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Linux, macOS). Then start the API:

```bash
pip install -r requirements.txt
uvicorn app.api:app --reload
```

In a second terminal, from the project folder:

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173, create an account, tick the consent box and click «Попробовать на примере» (try the sample).

By default the app uses a **fake LLM**: no key, no network, simple keyword-based results. It is enough to see the whole flow, but not to judge quality.

### Using Claude

Claude does the generation (analysis, chat, comparison and the evaluation judge). Embeddings for chat search stay on Gemini, so chat needs both keys. Create a file named `.env` in the project root (it is ignored by Git):

```
LLM_PROVIDER=claude
ANTHROPIC_API_KEY=your-key
GEMINI_API_KEY=your-key
```

In the chat a failed request is tried at most twice (pause up to 3 seconds); then the user sees a plain message and a «Повторить» (retry) button. Status codes and request IDs go to the server log only.

This is the provider the product runs on: the free Gemini tier often answered 503 (overloaded). See [Evaluation](#evaluation) for both models.

### Using Gemini

Create a file named `.env` in the project root (it is ignored by Git):

```
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key
```

Variables set in the shell take precedence over `.env`.

| Variable | Default | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `fake` | `fake`, `claude` or `gemini` |
| `ANTHROPIC_API_KEY` | – | required for `claude` |
| `CLAUDE_MODEL` | `claude-haiku-5-5` | Claude model for analysis and chat; the chat also sends `effort=low`: Haiku 5.5 [supports it](https://platform.claude.com/docs/en/build-with-claude/effort), but some older models (e.g. Haiku 4.5) do not |
| `GEMINI_API_KEY` | – | required for `gemini`, and for chat with `claude` |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model for analysis and chat |
| `GEMINI_EMBED_MODEL` | `gemini-embedding-2` | embedding model |
| `DOC_TTL_HOURS` | `24` | retention for users who have not chosen one in the settings |
| `RAG_TOP_K` | `4` | clauses passed to the chat model |
| `RAG_MIN_SCORE` | `0.65` with `claude` and `gemini`, `0.15` with `fake` | if the best clause similarity is below this, the chat refuses without calling the model; both real providers use Gemini embeddings, so they share the threshold |
| `DB_PATH` | `data/app.db` | SQLite file |
| `AUTH_SECRET` | random at startup | signs session cookies; if empty, a restart signs everyone out |
| `COOKIE_SECURE` | `false` | set `true` behind HTTPS |
| `LLM_CACHE_DIR` | `.cache/llm` for eval | cache of model responses |

### Command line

```bash
python -m app.analyze data/docs/rent_01.txt
python eval/run_eval.py --limit 2
```

## Tests

```bash
pytest -q
cd frontend
npm run test
npm run build
npx playwright install chromium
npx playwright test
```

Tests never call external APIs. The end-to-end test starts its own servers on ports 8100 and 5273 with a temporary database. `npm run gen:api` regenerates the API types from the OpenAPI schema.

## Evaluation

18 synthetic contracts and 38 questions (30 answerable, 8 not), both runs on 2026-12-20, embeddings `gemini-embedding-2` in both. **Baseline:** the whole document in one prompt, without schema, segmentation or retrieval. Full reports: [Gemini 3.5 Flash Lite](eval/results/gemini-3.5-flash-lite.md), [Claude Haiku 5.5](eval/results/claude-haiku-5-5.md); [`eval/results/latest.md`](eval/results/latest.md) (shown on the quality page) is the Claude run.

**The product runs on Claude** (`LLM_PROVIDER=claude`) for stability: the free Gemini tier often answered 503 (overloaded). The choice was not made on quality metrics. Without configuration the app still uses the fake LLM.

| Metric | Gemini baseline | Gemini pipeline | Claude baseline | Claude pipeline |
|---|---|---|---|---|
| Field extraction | 90% (106/118) | 97% (114/118) | 99% (117/118) | 97% (115/118) |
| – amounts | 92% (36/39) | 100% (39/39) | 100% (39/39) | 100% (39/39) |
| – dates and durations | 84% (36/43) | 91% (39/43) | 98% (42/43) | 93% (40/43) |
| – parties | 94% (34/36) | 100% (36/36) | 100% (36/36) | 100% (36/36) |
| Risk precision | 91% (51/56) | 98% (55/56) | 77% (56/73) | 88% (57/65) |
| Risk recall | 89% (51/57) | 96% (55/57) | 98% (56/57) | 100% (57/57) |
| – correct severity among found | 73% (37/51) | 87% (48/55) | 77% (43/56) | 84% (48/57) |
| Contradiction precision | 100% (6/6) | 86% (6/7) | 40% (6/15) | 75% (6/8) |
| Contradiction recall | 100% (6/6) | 100% (6/6) | 100% (6/6) | 100% (6/6) |
| Grounding (quotes confirmed) | 100% (234/234) | 100% (254/254) | 100% (320/320) | 99.7% (288/289) |
| Chat score (0/1/2 rubric) | 87% (52/60) | 100% (60/60) | 95% (57/60) | 93% (56/60) |
| – fully correct answers | 73% (22/30) | 100% (30/30) | 90% (27/30) | 87% (26/30) |
| Correct clause reference | 100% (30/30) | 100% (30/30) | 100% (30/30) | 100% (30/30) |
| Correct refusal | 100% (8/8) | 100% (8/8) | 100% (8/8) | 100% (8/8) |
| False refusal (lower is better) | 0% (0/30) | 0% (0/30) | 0% (0/30) | 0% (0/30) |

Redaction, done before the LLM and shared by all columns: recall and precision 100% (137/137 values of 8 types).

**Claude finds every labelled risk (57/57 against 55/57) but reports more extra ones** (8 against 1 in the pipeline), and more false contradictions.

Read the comparison with these caveats:

- **Different judges.** Chat answers are graded by an LLM judge of the same model as the answers: Gemini grades Gemini, Claude grades Claude. Chat scores are not directly comparable.
- **Separate manual checks**, manual grades override the judge. Gemini: 22 answers checked, agreement 91% (20/22), grades in [`judge_review_gemini.csv`](eval/results/judge_review_gemini.csv). Claude: 10 answers checked, agreement 90% (9/10), grades in [`judge_review.csv`](eval/results/judge_review.csv). The other answers were graded by the judge only.
- **Tuned on Gemini.** Prompts and the refusal threshold were adjusted to Gemini's errors on this same set, and disputed gold labels were reviewed after Gemini runs. Nothing was tuned for Claude, so the comparison is tilted against it.

### What came from better labels and what from fixes (Gemini)

After the first run we reviewed disputed gold labels against the contract texts (some clauses fall into two risk categories; unequal termination can be shown by either of two paired clauses) and made two fixes: several risk categories per clause, and complete chat answers. To separate the effects, the old pipeline responses were re-scored against the new labels:

| Pipeline metric | Old answers, old labels | Old answers, new labels | New answers, new labels |
|---|---|---|---|
| Risk precision | 87% | 93% | 98% |
| Risk recall | 95% | 96% | 96% |
| Correct severity | 93% | 89% | 87% |
| Fully correct chat answers | 90% | 90% | 100% |

- **Precision:** about 6 points came from the labels (the baseline gained 5 the same way) and about 5 from the fix.
- **Recall:** the gain is entirely from the labels.
- **Chat:** the gain is from the fix; chat reference answers did not change.
- **Severity got worse (93% → 87%).** Mostly newly matched pairs where the label says medium and the model says high; the rest comes from new responses, probably because the model takes the most severe of several categories.

## Version comparison

Both versions are redacted together, so the same person gets the same placeholder. Clauses are matched by text similarity and number without the LLM; the LLM analyses each version and explains the changes in one request.

Measured by `python eval/run_compare.py` on 3 synthetic pairs (`data/compare`), both runs on 2026-12-20. Reports: [Gemini](eval/results/compare-gemini-3.5-flash-lite.md), [Claude](eval/results/compare.md) (the script overwrites `compare.*` with the latest run).

| Metric | Gemini 3.5 Flash Lite | Claude Haiku 5.5 |
|---|---|---|
| Changed clauses, precision / recall (no LLM) | 100% (17/17) / 100% (17/17) | 100% (17/17) / 100% (17/17) |
| Risk changes, precision / recall | 82% (9/11) / 90% (9/10) | 80% (8/10) / 80% (8/10) |
| Explanations with both quotes verified | 100% (17/17) | 94% (16/17) |

Both Claude risk errors are of one kind: a non-refundable payment risk that should be "appeared" was reported as "changed", which counts as one miss and one extra. Gemini made the same error in one of these two clauses.

The set is small and the matching thresholds were tuned on it, so these numbers are optimistic.

## Limitations

- **Synthetic data only.** Redaction was developed and measured on the same synthetic contracts. On real documents (grammatical cases, initials, other formats) it is likely to do worse.
- The fixes and the refusal threshold were tuned on the evaluation set itself, so results on new documents may be lower.
- **Durations and periodic dates** ("6 months", "first day of each month") are sometimes not extracted.
- **Hidden fees** are sometimes missed.
- Silent acceptance clauses may be flagged as vague wording.
- Gemini was evaluated only with `gemini-3.5-flash-lite`, the default, because of free-tier limits (5 requests per minute and 20 per day for `gemini-3.8-flash`).
- Similarity of answerable and unanswerable questions overlaps, so most refusals rely on the model itself.
- Sign-in by email and password, but no password reset and no brute-force protection; not intended for public deployment.

## Libraries

**Backend:** FastAPI, Uvicorn, python-multipart, python-dotenv, pdfplumber, python-docx, Natasha, anthropic, google-genai, NumPy, SQLite (standard library), pytest, httpx, fpdf2.

**Frontend:** React, Vite, TypeScript, Tailwind CSS, shadcn/ui (Radix UI), lucide-react, TanStack Query, openapi-typescript, Vitest, Testing Library, Playwright.

## Project documents

- [PLAN.md](PLAN.md): plan, written before the code
- [DECISIONS.md](DECISIONS.md): decisions and agent mistakes
- [REFLECTION.md](REFLECTION.md): reflection on working with the agent
- [CLAUDE.md](CLAUDE.md): instructions for the agent
- [agent-logs/](agent-logs/): exported agent session logs (not every session)
- [docs/ui-reference.html](docs/ui-reference.html): design reference

The project was built with [Claude Code](https://claude.com/claude-code).
