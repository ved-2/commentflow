# CommentFlow

**Production-oriented AI YouTube comment automation & grounded reply platform.**

CommentFlow connects to a creator's YouTube channel via OAuth 2.0, ingests videos, comments, transcripts, and creator-uploaded PDF/TXT/MD documents, and generates **evidence-grounded replies** written in the creator's voice — with semantic caching, prompt-injection guardrails, and confidence-gated human-in-the-loop publishing.

> Built to move beyond *"comment → LLM → post"* wrappers by treating reply automation as a real systems engineering problem: retrieval quality, abstention, safety, latency/cost, idempotency, and multi-tenant isolation.

---

## Architecture

```mermaid
flowchart LR
    YT["YouTube Data API v3\n(OAuth 2.0)"] <--> API["FastAPI Backend\n(Async SQLAlchemy)"]
    WEB["Next.js 16 Dashboard\n(React 19 • Tailwind v4)"] <--> API

    API --> DB[("PostgreSQL 17\n+ pgvector")]
    API --> REDIS[("Redis 7\nSemantic Cache & Settings")]

    API --> ORCH["AI Orchestrator\n(Intent Router + Guardrails)"]
    ORCH --> CACHE{"Semantic Cache\nHit?"}
    CACHE -- Yes --> OUT["Output Guardrails"]
    CACHE -- No --> RAG["Hybrid RAG\n(Vector + Keyword + Rerank)"]
    RAG --> LLM["Evidence Assessment &\nGrounded Generation (Gemini)"]
    LLM --> OUT

    OUT --> GATE{"Confidence &\nPolicy Gate"}
    GATE -- High confidence --> PUB["Auto-Publish to YouTube"]
    GATE -- Low confidence / Sensitive --> HITL["Human Review Queue\n(Edit • Approve • Publish)"]
    HITL --> PUB
```

---

## Engineering Highlights

### 1. Multi-Source Hybrid RAG with Strict Grounding
- Combines **YouTube video transcripts** (`youtube-transcript-api` 1.x with graceful handling for disabled/unavailable captions) and **creator-uploaded documents** (`.pdf`, `.txt`, `.md` parsed with `pypdf`, chunked with token overlap and page metadata).
- Runs **hybrid retrieval** (pgvector cosine similarity + PostgreSQL keyword search) scoped to all ready knowledge sources for the specific video.
- Includes **evidence assessment & citation validation**: the generator validates returned citations strictly against retrieved chunk IDs and **abstains** instead of hallucinating when source material is insufficient.
- Document uploads are **stateless** — extracted, chunked, and embedded directly into PostgreSQL/`pgvector`, with no local disk or external object storage required.

### 2. AI Orchestration & Guardrails
- **Input guardrails:** validates length, filters spam, and detects prompt-injection attempts before comments ever reach the LLM.
- **Intent routing:** classifies comments into processing routes (`rule_based`, `lightweight_reply`, `rag`, `rag_cache`, `moderation`) so simple comments don't waste expensive retrieval/generation calls.
- **Output guardrails:** blocks leaked secrets and flags PII, internal meta-jargon, unauthorized promises, or excessive length for mandatory human review.
- **Sensitive-category escalation:** complaints, disagreements, and business inquiries are forced into human approval regardless of model confidence.

### 3. Per-Video Semantic Caching (Redis)
- Stores embeddings and verified answers in Redis keyed by `(workspace_id, video_id)`.
- Uses cosine similarity thresholding and configurable TTL expiration so repeated questions on the same video avoid redundant LLM calls.
- **Fail-open design** (if Redis is unavailable, replies continue cleanly) and **automatic cache invalidation** whenever a creator uploads or deletes a knowledge document for that video.

### 4. Confidence-Gated Auto-Reply & Human-in-the-Loop
- Background polling loop syncs new comments per video with configurable poll interval, max comments per video per poll (quota protection), and confidence threshold.
- High-confidence safe replies publish automatically to YouTube; uncertain or flagged replies stay in the review queue where creators can edit, approve, and publish.
- Handles YouTube API edge cases cleanly (such as `commentsDisabled` videos without breaking the rest of the cycle, and idempotent reply tracking via database unique constraints).

### 5. Multi-Tenant Workspace Security
- Google OAuth 2.0 authentication for app sign-in and YouTube channel access.
- Encrypted OAuth credentials at rest.
- Strict `workspace_id` scoping across database queries, API routes, vector searches, and Redis cache keys.
- Live **YouTube thread replies** view with AI draft generation and publishing directly inside comment threads.

### 6. Clean, Startup-Grade UI
- Minimal, responsive **light & dark mode** dashboard built with Next.js 16, React 19, TypeScript, and Tailwind CSS 4.
- Interactive `/settings` page backed by persistent Redis workspace settings (auto-reply toggle, confidence threshold, poll interval, per-video rate cap, semantic cache controls, and default reply style).

---

## Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, Lucide Icons |
| **Backend** | FastAPI, Python, Async SQLAlchemy 2, Alembic, Pydantic, `httpx` |
| **Database** | PostgreSQL 17, `pgvector`, `asyncpg` |
| **Cache & Settings** | Redis 7 (`appendonly yes`) |
| **AI & Retrieval** | Google Gemini API, embeddings, hybrid vector + keyword search, reranking, `pypdf`, `youtube-transcript-api` |
| **Auth & APIs** | Google OAuth 2.0, YouTube Data API v3, JWT / encrypted tokens |
| **Testing** | `pytest`, TypeScript strict checks (`tsc --noEmit`) |
| **Local Infra** | Docker Compose |

---

## Repository Structure

```text
commentflow/
├── docker-compose.yml          # PostgreSQL 17 (pgvector) + Redis 7
├── apps/
│   ├── api/                    # FastAPI backend
│   │   ├── app/
│   │   │   ├── api/v1/         # Route handlers (auth, workspaces, youtube, comments, knowledge, automations)
│   │   │   ├── core/           # Config, security, token encryption, exceptions
│   │   │   ├── db/             # Async SQLAlchemy session & base models
│   │   │   ├── integrations/   # Google OAuth & YouTube Data API client/services
│   │   │   ├── models/         # SQLAlchemy ORM models
│   │   │   ├── schemas/        # Pydantic request/response schemas
│   │   │   ├── services/       # Orchestrator, guardrails, semantic cache, hybrid RAG, auto-reply
│   │   │   └── ml/             # Comment classification datasets & baseline/fine-tuning experiments
│   │   ├── migrations/         # Alembic schema migrations
│   │   └── tests/              # Unit & end-to-end backend tests
│   └── web/                    # Next.js 16 frontend
│       └── src/
│           ├── app/            # Landing, auth (/login, /signup), dashboard routes
│           ├── components/     # Modular UI components (landing, layout, dashboard, channels, videos, comments, settings, theme)
│           └── lib/            # Typed API clients
└── packages/
    └── contracts/              # Shared contracts directory
```

---

## API Surface (`/api/v1`)

| Domain | Router | Capabilities |
|---|---|---|
| **Auth** | `auth` | Google OAuth login/callback, session refresh, logout |
| **Workspaces** | `workspaces` | List user workspaces, dynamic overview analytics |
| **YouTube** | `youtube` | Channel OAuth connect, channel/video sync, paginated video & comment reads |
| **Comments** | `comments` | AI draft generation, edit/approve, publish reply, live thread replies + thread draft/publish |
| **Knowledge** | `knowledge` | Per-video PDF/TXT/MD upload, source listing, source deletion + cache invalidation |
| **Automations** | `automations` | Auto-reply status, manual poll trigger, per-workspace AI & caching settings |

---

## Local Development Setup

### Prerequisites
- Docker Desktop (for PostgreSQL + `pgvector` and Redis)
- Python 3.11+
- Node.js 20+
- Google Cloud project with YouTube Data API v3 & OAuth 2.0 credentials
- Gemini API key

### 1. Start PostgreSQL (`pgvector`) and Redis

```bash
docker compose up -d
```

### 2. Configure & Run the Backend (`apps/api`)

```bash
cd apps/api
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Create `apps/api/.env` with your database URL, Redis URL, Google/YouTube OAuth keys, Gemini API key, and JWT/encryption secrets, then run migrations and start FastAPI:

```bash
alembic upgrade head
uvicorn app.main:app --reload
```

API runs at `http://localhost:8000` (interactive docs at `http://localhost:8000/docs`).

### 3. Run the Frontend (`apps/web`)

```bash
cd apps/web
npm install
npm run dev
```

App runs at `http://localhost:3000`.

---

## Verification

```bash
# Backend tests
cd apps/api
pytest

# Frontend type check
cd apps/web
npx tsc --noEmit
```

---

## Deployment Architecture

The project is structured for clean split deployment with zero local filesystem state:

- **Frontend (`apps/web`)** → Vercel (`NEXT_PUBLIC_API_BASE_URL` pointing to the API)
- **Backend (`apps/api`)** → Railway or Render (persistent process for the auto-reply poll loop)
- **Database** → Neon, Supabase, or Railway PostgreSQL with `pgvector` enabled
- **Redis** → Upstash Redis or Railway Redis (`appendonly` persistence recommended)

---

## License

Built by [Vedant](https://github.com) as a full-stack AI systems engineering project.
