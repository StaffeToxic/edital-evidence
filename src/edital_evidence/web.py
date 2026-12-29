from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from .answer import select_excerpt
from .corpus import DOCUMENTS, load_corpus
from .search import SearchIndex

PACKAGE = Path(__file__).parent
DOCUMENT_IDS = {doc.id for doc in DOCUMENTS}
EXAMPLES = (
    ("Qual é o período das inscrições?", "iniciacao-cientifica"),
    ("Qual é o valor de cada parcela de monitoria?", "monitoria"),
    ("Como pedir reembolso de passagem aérea?", ""),
)


class Evidence(BaseModel):
    document: str
    title: str
    page: int
    url: str
    excerpt: str


class Answer(BaseModel):
    mode: str
    answer: str | None
    citations: list[Evidence]


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=280, pattern=r"\S")
    document: str | None = None


def create_app(cache: Path, model: str | None = None, index: SearchIndex | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.index = index if index is not None else SearchIndex(load_corpus(cache))
        yield

    app = FastAPI(title="Edital Evidence", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=PACKAGE / "static"), name="static")
    templates = Jinja2Templates(directory=PACKAGE / "templates")

    def answer_question(question: str, document: str | None) -> Answer:
        hits = app.state.index.search(question, document or None)
        if not hits:
            return Answer(mode="abstencao", answer=None, citations=[])

        selected = select_excerpt(question, hits, model) if model else None
        selected_index, excerpt = selected if selected else (0, hits[0].passage.text)
        chosen = hits[selected_index].passage
        return Answer(
            mode="ollama" if selected else "extrativo",
            answer=excerpt,
            citations=[
                Evidence(
                    document=chosen.document.id,
                    title=chosen.document.title,
                    page=chosen.page,
                    url=chosen.url,
                    excerpt=chosen.text,
                )
            ],
        )

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def home(request: Request, q: str = "", document: str = ""):
        prompt = q.strip()[:280]
        unknown = bool(document) and document not in DOCUMENT_IDS
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "documents": DOCUMENTS,
                "examples": EXAMPLES,
                "question": prompt,
                "document": document,
                "unknown_document": unknown,
                "result": answer_question(prompt, document) if prompt and not unknown else None,
            },
        )

    @app.get("/api/documents")
    def documents() -> list[dict[str, str]]:
        return [{"id": doc.id, "title": doc.title, "url": doc.url} for doc in DOCUMENTS]

    @app.post("/api/answer", responses={404: {"description": "Unknown document ID"}})
    def answer(question: Question) -> Answer:
        if question.document and question.document not in DOCUMENT_IDS:
            raise HTTPException(
                404, "Edital não encontrado. Consulte os IDs válidos em GET /api/documents."
            )
        return answer_question(question.question.strip(), question.document)

    return app
