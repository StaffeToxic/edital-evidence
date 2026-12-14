from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from .answer import select_excerpt
from .corpus import DOCUMENTS, load_corpus
from .search import SearchIndex

PACKAGE = Path(__file__).parent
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
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "documents": DOCUMENTS,
                "examples": EXAMPLES,
                "question": prompt,
                "document": document,
                "result": answer_question(prompt, document) if prompt else None,
            },
        )

    @app.get("/api/documents")
    def documents() -> list[dict[str, str]]:
        return [{"id": doc.id, "title": doc.title, "url": doc.url} for doc in DOCUMENTS]

    @app.post("/api/answer")
    def answer(question: Question) -> Answer:
        return answer_question(question.question.strip(), question.document)

    return app
