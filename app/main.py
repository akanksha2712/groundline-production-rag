from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import Settings
from .database import Database
from .models import (
    Analytics,
    AnswerResponse,
    AskRequest,
    DocumentInfo,
    FeedbackRequest,
    FeedbackResponse,
    IngestResponse,
)
from .rag import build_rag_service
from .vector_store import VectorStore


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()
    database = Database(config.database_path)
    vector_store = VectorStore(
        collection=f"{config.qdrant_collection}_{config.vector_dimensions}",
        dimensions=config.vector_dimensions,
        path=config.qdrant_path,
        url=config.qdrant_url,
        api_key=config.qdrant_api_key,
    )
    http_client = httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=10.0))
    rag = build_rag_service(config, database, vector_store, http_client)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        database.initialize()
        await vector_store.initialize()
        if config.demo_mode and not database.list_documents():
            demo_dir = Path(__file__).parent / "demo_docs"
            await rag.ingest_paths(sorted(demo_dir.glob("*.md")))
        yield
        await http_client.aclose()
        vector_store.client.close()

    app = FastAPI(
        title="Groundline RAG API",
        version="1.0.0",
        description="Grounded documentation answers with citations, cost, latency, and feedback telemetry.",
        lifespan=lifespan,
    )
    app.state.settings = config
    app.state.database = database
    app.state.rag = rag

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {
            "status": "ok",
            "mode": "demo" if config.demo_mode else "live",
            "model": rag.generator.model,
        }

    @app.get("/api/documents", response_model=list[DocumentInfo])
    async def documents() -> list[DocumentInfo]:
        return database.list_documents()

    @app.post("/api/documents", response_model=IngestResponse, status_code=201)
    async def upload_document(file: UploadFile = File(...)) -> IngestResponse:
        try:
            return await rag.ingest(file.filename or "document.txt", await file.read())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/ask", response_model=AnswerResponse)
    async def ask(request: AskRequest) -> AnswerResponse:
        try:
            return await rag.ask(request.question)
        except httpx.HTTPStatusError as exc:
            raise HTTPException(
                status_code=502,
                detail=f"AI provider returned HTTP {exc.response.status_code}",
            ) from exc

    @app.post("/api/feedback", response_model=FeedbackResponse)
    async def feedback(request: FeedbackRequest) -> FeedbackResponse:
        if not database.save_feedback(request.query_id, request.rating, request.comment):
            raise HTTPException(status_code=404, detail="Query was not found")
        return FeedbackResponse()

    @app.get("/api/analytics", response_model=Analytics)
    async def analytics() -> Analytics:
        return database.analytics()

    static_dir = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(static_dir / "index.html")

    return app


app = create_app()

