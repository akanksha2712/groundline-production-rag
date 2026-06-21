# Groundline — Production RAG

Groundline is a production-shaped retrieval-augmented generation application that
answers questions from an indexed document library and shows the evidence behind
every factual claim. It is Project 2 in the FDE portfolio series.

This project directly implements the production requirements from the FDE Academy
video: citations, hallucination detection, query-level cost tracking, response-time
optimization, and a user feedback loop.

## The problem

Basic RAG demos produce fluent answers but hide whether those answers are supported.
They also omit the operational information a customer needs: latency, cost, source
quality, failure state, and whether users found the answer useful.

Groundline treats retrieval confidence and citations as part of the product
contract. It validates references, checks claim support, abstains when retrieval is
weak, records token usage and configured cost, caches repeated questions, and stores
feedback for future evaluation.

## Run in under five minutes

Demo mode runs locally with deterministic embeddings and requires no API key.

```powershell
$project = "C:\Users\hemaa\OneDrive\Documents\Project 1\project-2-production-rag"
$venv = "$env:TEMP\groundline-venv"

& "C:\Users\hemaa\anaconda3\python.exe" -m venv $venv
& "$venv\Scripts\python.exe" -m pip install -r "$project\requirements.txt"

Set-Location $project
$env:DATA_DIR = "$env:TEMP\groundline-data"
& "$venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. API documentation is available at
<http://127.0.0.1:8000/docs>.

The demo automatically indexes three realistic Northstar documents covering
operations, security, and billing.

## Use the live OpenAI API

Copy `.env.example` to `.env`, then configure:

```env
DEMO_MODE=false
OPENAI_API_KEY=your-key
ANSWER_MODEL=gpt-5.5
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_DIMENSIONS=1536
```

Run with:

```powershell
& "$venv\Scripts\python.exe" -m uvicorn app.main:app --env-file "$project\.env" --host 127.0.0.1 --port 8000
```

`gpt-5.5` is the current general-purpose model named by OpenAI's latest-model guide
at implementation time. Both model IDs remain environment-configurable. Embeddings
use the documented `text-embedding-3-small` endpoint and 1536 dimensions by default.

Pricing changes independently of code. Set the three `*_COST_PER_MILLION` variables
from the current provider pricing page to enable estimated USD reporting; leaving
them at zero still records exact token usage without presenting stale pricing.

## Architecture

```mermaid
flowchart LR
    D[Markdown / Text / PDF] --> C[Section-aware chunker]
    C --> E[Embedding provider]
    E --> Q[(Qdrant)]
    U[User question] --> QE[Query embedding]
    QE --> Q
    Q --> R[Top-k retrieval]
    R --> T{Relevance threshold}
    T -->|low| A[Safe abstention]
    T -->|pass| L[Responses API]
    L --> G[Citation + claim validator]
    G --> API[FastAPI response]
    API --> M[(Metrics, cache, feedback)]
```

## Production behaviors

### Grounded citations

Retrieved passages receive stable `S1`, `S2`, and similar keys. The answer model is
required to cite every factual sentence. Unknown citation keys are rejected, and
claim text must have lexical support in its cited passage.

### Hallucination controls

- Source text is explicitly treated as untrusted data, limiting prompt injection.
- Questions below the relevance threshold never reach the answer model.
- Unsupported claims lower the grounding score and create a visible warning.
- Safe abstention is considered a successful grounded outcome.

### Cost and latency

Every query records retrieval time, generation time, total latency, embedding tokens,
input/output tokens, model name, cache state, and estimated cost. The dashboard
aggregates those signals rather than hiding them in logs.

### Response optimization

Responses are cached by normalized question and document-index version. Uploading a
document increments the version and invalidates old answers. Repeated questions skip
embedding, retrieval, and generation.

### Feedback loop

Helpful and unhelpful ratings are linked to query IDs. This creates the foundation
for an evaluation dataset: low-grounding or negatively rated questions can be
reviewed, labeled, and turned into regression tests.

## API

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/api/health` | Runtime mode and active answer model |
| `GET` | `/api/documents` | Indexed document inventory |
| `POST` | `/api/documents` | Upload and index `.md`, `.txt`, or `.pdf` |
| `POST` | `/api/ask` | Retrieve, generate, validate, and measure an answer |
| `POST` | `/api/feedback` | Record helpful/unhelpful feedback |
| `GET` | `/api/analytics` | Product and production telemetry |

## Tests

```powershell
& "$venv\Scripts\python.exe" -m pip install -r "$project\requirements-dev.txt"
Set-Location $project
& "$venv\Scripts\python.exe" -m pytest -q
```

The suite covers document parsing and chunking, citation validation, hallucination
flagging, safe abstention, seeded demo startup, caching, feedback, and file uploads.

## Key decisions and next steps

- **Qdrant instead of an in-memory list:** local mode keeps setup small while Docker
  Compose runs a separate Qdrant service that matches production topology.
- **Provider APIs behind interfaces:** demo and OpenAI implementations exercise the
  same orchestration without requiring credentials in tests.
- **Deterministic validation after generation:** the model cannot mark its own answer
  as grounded; the application computes that signal.
- **SQLite for product telemetry:** appropriate for one instance. PostgreSQL and a
  shared cache are the next step for horizontal scaling.

Before external production use, add authentication and tenant isolation, malware
scanning for uploads, background ingestion jobs, OpenTelemetry, rate limiting, and a
labeled evaluation suite with recall, faithfulness, latency, and cost thresholds.

## Official API references

- [OpenAI latest model guide](https://developers.openai.com/api/docs/guides/latest-model)
- [OpenAI embeddings guide](https://developers.openai.com/api/docs/guides/embeddings)
- [OpenAI Responses API reference](https://developers.openai.com/api/docs/api-reference/responses)

