# Nepal Constitution Explorer

Read the Constitution of Nepal in Nepali and English side by side, search it in either language or a mix, and ask questions that are answered only from its text, with a citation for every sentence.

![The home page, with a cover drawn for this site](docs/screenshots/home.jpg)

> The Nepali text is the legal reference. This is not a government website, and nothing in it is legal advice or an official interpretation.

## The problem

The official Constitution is published as two separate PDFs. The Nepali one cannot be searched or copied correctly because its text layer is broken. There is no way to see a clause beside its translation, to search “maulik hak” and find “मौलिक हक”, or to know whether an AI answer about it is true.

## What it does

- **Light and dark**: light by default; the reader's choice of dark is remembered.
- **Read**: all 35 Parts, 308 Articles and 9 Schedules, paired clause by clause; both languages or one; a sidebar that follows the clause being read and lists the rest of the Part; expand, bookmark, copy, link to a clause, open the official PDF page.
- **Shows its doubts**: clauses whose translation could not be matched with confidence say so.
- **Search**: Nepali, English, romanised Nepali and article numbers in either script; filter by Part; exact words; suggestions while typing; key figures of the best match.
- **Ask**: in Nepali, English or a mix; the answer is the exact sentence of the Constitution, highlighted inside its article, with the official page. Follow-up questions, and the closest provisions when nothing answers directly.
- **Prepare for exams** (Lok Sewa, law, Bar Council): practice that brings back missed questions and spaces out known ones, timed mock tests with optional negative marking, 210 key figures with a self-test mode, flashcards, progress by Part and a list of the articles to read again.
- **Study**: glossary, plain-language notes, related articles.
- **Accounts, optional**: register with an email address and a one-time code, sign in, reset a forgotten password by email; progress and bookmarks then follow the reader to every device. Everything works without one.
- **Administer**: upload versions, process and publish them, correct alignments with history, review AI-written content, run evaluations, inspect failed questions, audit log.

Reading, searching by exact words, the glossary and quizzes work without any AI model.

## How it works

```mermaid
flowchart LR
  pdf[Official PDFs] --> dec[Glyph decoder and parser] --> al[Alignment checks] --> db[(PostgreSQL)]
  al -. flagged .-> admin[Admin review]
  admin --> db
  db --> idx[BM25 index and Qdrant vectors]
  q[Question] --> an[Language, numbers, glossary terms] --> idx
  idx --> rr[Reranker] --> ev{Enough evidence?}
  ev -- no --> ref[Refusal and nearest provisions]
  ev -- yes --> llm[Language model] --> ver[Check each sentence] --> ans[Summary beside original text]
  db --> web[Next.js website]
  ans --> web
```

| Part | Technology |
| --- | --- |
| Website | Next.js 16, TypeScript, Tailwind CSS 4, shadcn/ui conventions on Radix |
| API | FastAPI, SQLAlchemy, Alembic, PostgreSQL |
| Search | BM25, BGE-M3 embeddings in Qdrant, BGE-reranker-v2-m3 |
| Answers | Ollama, Anthropic or any OpenAI-compatible server, or none; mDeBERTa-v3 entailment model for checking |
| Documents | PyMuPDF, fontTools, HarfBuzz |

Folders: `ingestion/` (PDF to provisions), `backend/app/` (`rag/`, `evaluation/`, `api/`), `frontend/`, `data/`, `tests/`, `scripts/`, `docs/`.

Details: [alignment](docs/ALIGNMENT.md), [retrieval and grounding](docs/RETRIEVAL.md), [evaluation method](docs/EVALUATION.md), [results](docs/RESULTS.md), [open work](TODO.md).

## Install

You need Python 3.12 or newer, Node 22 or newer and PostgreSQL 16 or newer. An NVIDIA GPU with 8 GB is recommended for asking questions. The models take about 10 GB of disk space.

```bash
python -m venv .venv && .venv/Scripts/activate      # Linux and macOS: source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cu126   # or .../whl/cpu
pip install -r requirements.txt
cp .env.example .env                                # then set DATABASE_URL
python scripts/setup_admin.py                       # administrator password and signing key
```

Load the Constitution:

```bash
python scripts/fetch_sources.py                     # official PDFs, checked by SHA-256
alembic upgrade head
python -m ingestion.pipelines.ingest run --publish
python -m backend.app.services.content              # glossary, quizzes, notes
```

Run it:

```bash
ollama pull gemma3:4b                               # optional
uvicorn backend.app.main:app --port 8765 --proxy-headers
cd frontend && npm ci && npm run build && npm start
```

Open http://localhost:3000. API documentation is at http://localhost:8765/docs, administration at http://localhost:3000/admin.

### Docker

Set `POSTGRES_PASSWORD` in `.env` as well, then:

```bash
python scripts/fetch_sources.py
docker compose up --build -d
docker compose exec api python -m ingestion.pipelines.ingest run --publish
docker compose exec api python -m backend.app.services.content
docker compose restart api
```

The image runs the models on the CPU, which is slow. The Compose file has been validated but **not yet built or run**, because Docker was not working on the development machine.

## Screenshots

| Reading | Asking, in dark mode | Mock test |
| --- | --- | --- |
| ![Article 17 in both languages](docs/screenshots/article.jpg) | ![An answer led by the original text](docs/screenshots/ask.jpg) | ![A timed mock test](docs/screenshots/mock.jpg) |

## Settings

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL address |
| `ADMIN_PASSWORD_HASH`, `ADMIN_TOKEN_SECRET` | Written by `scripts/setup_admin.py`. Sign-in is off until set |
| `QDRANT_URL` | Qdrant server. Empty: embedded, for one API process |
| `EMBEDDING_MODEL`, `RERANKER_MODEL`, `VERIFIER_MODEL`, `DEVICE` | Models and `cuda` or `cpu` |
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_API_KEY` | `none`, `ollama`, `anthropic` or `openai`. A hosted provider receives readers' questions |
| `LLM_FALLBACK_MODEL` | Local Ollama model that takes over when the hosted one fails |
| `CORS_ORIGINS`, `RATE_LIMIT_PER_MINUTE`, `CHAT_RATE_LIMIT_PER_MINUTE`, `MAX_UPLOAD_MB` | Limits |
| `API_URL` (website) | API address as seen by the website's server, set when building |

### Only the official text reaches readers

By default (`SHOW_UNREVIEWED_AI=false`) no AI-written sentence is shown until an administrator approves it: no summaries, notes or definitions. AI works behind the scenes only:

- it rewrites a question into the words a constitution would use, when the first search finds little;
- it chooses which of the found provisions answer the question, and points at the sentence.

The sentence is shown only if it stands word for word in the published text, and what appears on screen is cut from that text, not from the model's reply (`backend/app/rag/select.py`). `tests/api/test_official_only.py` checks that nothing unapproved leaves the server.

`scripts/compare_with_pdf.py` compares every word the site serves with the two official PDFs. On 30 December 2026: 0 words on the site that are not in the PDFs, in either language; the 66 Nepali and 86 English words found only in the PDFs are title-page dates, repeated headings, table labels and amendment notes.

### A free hosted writer

One free Google Gemini API key gives access to several models, tried in order. Create a key at https://aistudio.google.com/apikey and set in `.env`:

```
LLM_PROVIDER=openai
LLM_MODEL=gemini-3.1-flash-lite,gemma-4-26b-a4b-it,gemini-3.5-flash-lite
LLM_REASONING_EFFORT=minimal
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
LLM_API_KEY=your key
LLM_FALLBACK_MODEL=gemma3:4b
```

A model that is busy or out of quota is passed over for a minute, and the local model comes last. In short tests on 30 December 2026 Gemini 3.1 Flash-Lite answered 5 of 5 calls in about a second; Gemma 4 26B was refused as overloaded in 3 of 5; Gemma 4 31B took 44 seconds once and was then overloaded.

Google does not print the free request limits; AI Studio shows them for your project. On the free plan Google may use readers' questions to improve its products. 

## Reader accounts

Nobody needs an account. One keeps progress and bookmarks on every device, and what the browser already saved moves into it.

| Setting | Meaning |
| --- | --- |
| `ACCOUNT_SECRET` | Written by `scripts/setup_admin.py`. Without it accounts are off. Changing it signs everyone out |
| `EMAIL_PROVIDER` | `none`: nobody can register. `test`: codes are written to `data/processed/test-mail.txt`, not sent. `smtp`: sent for real, always over an encrypted connection |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM` | The mail service. For Gmail, `python scripts/setup_email.py` asks for the address and an app password, sends you a trial message and fills these in |
| `EMAIL_DAILY_LIMIT` | Most messages a day for the whole site (100). Reports on what a personal Gmail account may send this way range from 100 to 500 a day |
| `COOKIE_SECURE` | Set to `true` once the site runs on https |

- A code works once, for 5 minutes and 5 tries; once a reset code is confirmed, the new password may be set up to 10 minutes after it was sent. An address can get one message a minute and 5 a day.
- Passwords are kept as Argon2id hashes, codes and session keys as keyed hashes. None of them, nor the address, is written to the log.
- Eight wrong passwords lock an account for 15 minutes. A reset signs out every other device.
- The reset page gives the same answer whether or not an address is registered. The registration page does say when one is taken.
- Readers can delete their account; name, address, progress and bookmarks go with it, except from backups made earlier.
- **Not tested**: a real message through a real mail service, because that needs the owner's mail account.

**Never leave `EMAIL_PROVIDER=test` on a public site**: codes would never arrive, and anyone who can read that file could register or reset any account.

## Exam questions

All 848 questions in practice and mock tests are made from the published text by a program, not by AI, and each is checked against that text before it is stored: putting the right option into the blank must restore the official sentence in both languages, and no other option may. Figures are used only where the Nepali and English agree. The 24 questions drafted by AI are held back until an administrator approves them. These are not past exam papers. See `backend/app/services/study.py`.

Study notes may only be written by a hosted model. A small local one was tried, and its notes on Articles 63 and 101 passed the automatic check although they were misleading, so they were withdrawn.

## API

Under `/api/v1`: `GET /parts`, `/articles`, `/articles/{n}`, `/articles/{n}/bilingual`, `/articles/{n}/related`, `/articles/{n}/explanation`, `/provisions/{id}`, `/search`, `/themes`, `/references`, `/suggest`, `/facts`, `/glossary`, `/quizzes`, `/progress`, `/sources`, `/sources/{id}/pages/{n}.webp`, `/evaluation/summary`; `POST /chat`, `/explain`, `/quiz/submit`, `/bookmarks`; and `/account/` with `config`, `me`, `code`, `register`, `login`, `check-code`, `reset`, `logout`, `password`, `delete`. Everything under `/admin` needs a signed-in administrator. Health: `/health/live`, `/health/ready`.

## Results

Measured on 124 questions with the real pipeline. **The questions were written by AI, no person has verified them, and the system was adjusted on the same set, so these numbers are optimistic.** Method: [EVALUATION.md](docs/EVALUATION.md). Everything, including failures: [RESULTS.md](docs/RESULTS.md).

Search (articles found):

| System | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | Precision@5 | Exact clause@5 | Median ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A. BM25 only | 0.621 | 0.683 | 0.500 | 0.528 | 0.175 | 0.714 | 0 |
| B. Vector only | 0.828 | 0.878 | 0.760 | 0.775 | 0.225 | 0.964 | 29 |
| C. BM25 + vector (interleaved) | 0.822 | 0.865 | 0.622 | 0.677 | 0.223 | 0.964 | 30 |
| D. BM25 + vector + RRF | 0.779 | 0.856 | 0.687 | 0.712 | 0.213 | 0.821 | 30 |
| E. D + reranker | 0.851 | 0.868 | 0.763 | 0.772 | 0.238 | 0.964 | 190 |
| F. Full: E + heading context + lookup + expansion | 0.950 | 0.961 | 0.937 | 0.921 | 0.265 | 1.000 | 206 |
| G. F without BM25 | 0.948 | 0.969 | 0.934 | 0.921 | 0.258 | 1.000 | 204 |

Fusing BM25 with vectors did not beat vectors alone, and the full system scores the same without BM25. The gains come from reranking, heading context, article lookup and glossary terms.

**What readers get now** (official text only, `scripts/measure_answers.py`, 30 December 2026). The preferred model, Gemini 3.1 Flash-Lite, ran out of its free daily requests around this run, so an unknown share was chosen by the weaker backup models:

| Measure | Result |
| --- | --- |
| Answers showing an expected article | 0.982 of 111 |
| Expected article shown first | 0.982 of 111 |
| Exact sub-article shown, where the question has one | 25 of 28 |
| Share of shown articles that were expected | 0.939 |
| Answers that highlight a sentence | 0.730 of 111 |
| Quotes that are word for word in the official text | 130 of 130 |
| Unanswerable questions with no answer claimed | 12 of 13 |
| Median time | 3.5 s |

Misses: commissions for minorities, and the question that wrongly calls Nepal a Hindu kingdom (Article 4; it is found on some runs and not on others). In the three sub-article misses the whole article was shown. The unanswerable question that got provisions (theft under the Criminal Code) was asked while no model was available; such results now carry the "only distant matches" notice. Headings copied in place of sentences lowered the highlight figure; the prompt was corrected after this run and has not been measured in full. The set is still AI-written and unverified by a person.

**Daily limit:** the free tier allows 500 requests a day to the preferred model. A question uses one or more, and a full measurement well over 100, so measuring takes capacity away from readers.

The older table below measures AI-written summaries, which readers no longer see.

Answers, using the small local model `gemma3:4b`:

| Measure | All | Nepali | English | Mixed |
| --- | --- | --- | --- | --- |
| Answerable questions answered | 0.919 | 0.867 | 0.960 | 0.938 |
| Answerable questions refused | 0.027 | 0.044 | 0.000 | 0.062 |
| Unanswerable questions refused | 0.923 | 0.800 | 1.000 | 1.000 |
| Answers citing an expected provision | 0.961 | 1.000 | 0.938 | 0.933 |
| Citation precision | 0.637 | 0.649 | 0.641 | 0.594 |
| Context precision | 0.544 | 0.574 | 0.523 | 0.528 |
| Context recall | 0.921 | 0.965 | 0.856 | 1.000 |
| Draft faithfulness (sentences supported by the evidence) | 0.855 | 0.854 | 0.887 | 0.759 |
| Draft citation accuracy (before correction) | 0.683 | 0.743 | 0.661 | 0.578 |
| Drafts discarded for a contradiction | 0.082 | 0.133 | 0.041 | 0.062 |
| Answer relevance | 0.752 | 0.836 | 0.678 | 0.771 |
| Expected points covered | 0.562 | 0.664 | 0.479 | 0.576 |

Answer figures move by a few points between runs of the same questions, and expected points covered by more.

## Tests

```bash
python -m pytest tests/unit tests/corpus tests/api   # needs a PostgreSQL database whose name ends in _test
python -m pytest tests/models -m models              # real models and Ollama
cd frontend && npm test && npm run typecheck
```

API tests use stand-in models, so they test behaviour, not answer quality.

## Limits

- The English and Nepali were matched by a program. No person has verified any clause yet.
- The glossary, plain-language notes, subject groupings and some quiz questions were drafted by AI and are unreviewed. They are labelled.
- Automatic checking reduces wrong statements but does not rule them out. Testing found one false sentence that had passed (now fixed). Always read the original text shown beside a summary.
- `gemma3:4b` is small. Its answers are checked but often incomplete, and sometimes off topic. A stronger model is a setting, not a code change.
- Only the Constitution is covered: no Acts, regulations or judgments. The Nepali file is the Bhadra 2081 edition and the English one includes the Second Amendment. Whether a later amendment exists was checked only in secondary sources.
- Built for one server. Redis, a load balancer, job queues and OpenTelemetry are left out until there is a second one: sessions are already in the database, repeated answers are kept in memory, and a language model that fails is passed over for a minute. Administrators see the median and P95 time of each route; a route whose P95 passes 5 seconds is logged as a warning.
- Rate limits are per process and rely on a trusted proxy setting `X-Forwarded-For`.
- Embedded Qdrant allows one process at a time, so command-line evaluation uses its own in-memory index.

## The copy on GitHub Pages

`https://kabu631.github.io/Nepal-Constitution-Online/` is a copy that needs no server. With the API running:

```
python scripts/build_static.py             # writes data/processed/site, then builds the normal site again: restart it
python scripts/build_static.py --publish   # sends the copy to the gh-pages branch
```

It has the whole text in both languages, search, practice, mock tests, the glossary, connected topics, and bookmarks and progress kept in the reader's browser.
It has no Ask, accounts or administration, because those need the server. "See the page" opens the official PDF at the Law Commission instead of a picture of the page.

Search there compares words only. On the 111 answerable test questions the right provision is among the first ten results for 96, against 109 with the full search on the server.
Everyday wording that shares no word with the text ("Can the government force me out of my own house?") is what it misses.

## Backups

Backups now contain names and email addresses: keep them private. `scripts/backup.ps1` saves the database and source PDFs to a dated folder, after restoring the dump into a scratch database and comparing every table. `-Keep 14` keeps only the newest 14. It is not scheduled yet. On Linux use `pg_dump -Fc`. The search index is rebuilt automatically from the database.

## Sources

Nepal Law Commission, [Constitution of Nepal](https://lawcommission.gov.np/content/13437/nepal-s-constitution/). Exact files and hashes: `data/source_documents/manifest.json`.
