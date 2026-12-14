import hashlib
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from pypdf import PdfReader


@dataclass(frozen=True)
class Document:
    id: str
    title: str
    url: str
    sha256: str


@dataclass(frozen=True)
class Passage:
    document: Document
    page: int
    text: str

    @property
    def url(self) -> str:
        return f"{self.document.url}#page={self.page}"


DOCUMENTS = (
    Document(
        "iniciacao-cientifica",
        "Iniciação Científica e Tecnológica · PROPG 01/2025",
        "https://ufpr.br/propg/wp-content/uploads/2025/07/edital_2025_propg_ict_06-02-25-1.pdf",
        "67fe6868359dcd7da59d59bd765349c0db53cfc2b92aae516b52450c56061a35",
    ),
    Document(
        "bolsa-extensao",
        "Bolsa Extensão · Chamada interna PROEC 03/2025",
        "https://educacao.ufpr.br/wp-content/uploads/2025/04/"
        "chamada_interna_01_2025_proec_bolsa_extensao_2025.pdf",
        "ca62e7f496d0668c68b744579e199dcf93f33177e2cfbea7674e322702cc6874",
    ),
    Document(
        "monitoria",
        "Programa Institucional de Monitoria · PROGRAP 10/2025",
        "https://prograp.ufpr.br/coafe/wp-content/uploads/sites/15/2025/12/"
        "EDITAL_10.2025.PROGRAP.COAPPE.pdf",
        "643ba387a2a31f1f910cf7e7f07a3592f273eda28ba7acd318e62dcdc56e61cb",
    ),
)


def cached_pdf(document: Document, cache: Path) -> Path:
    path = cache / f"{document.id}.pdf"
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == document.sha256:
        return path

    try:
        with urlopen(document.url, timeout=30) as response:
            data = response.read(10 * 1024 * 1024 + 1)
    except (OSError, URLError) as error:
        raise ValueError(f"Falha ao baixar {document.title}: {error}") from error
    if not data.startswith(b"%PDF-") or hashlib.sha256(data).hexdigest() != document.sha256:
        raise ValueError(f"O conteúdo publicado mudou ou não é um PDF válido: {document.url}")

    cache.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as file:
            temporary = Path(file.name)
            file.write(data)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return path


SECTION = re.compile(r"\n\s*(?=(?:\d+\.(?:\d+\.?)*|[IVX]+\s*[-–]|[a-z]\))\s+|\d{1,2}\s+[A-Z]{2})")


def pdf_passages(document: Document, path: Path) -> list[Passage]:
    passages = []
    seen = set()
    for number, page in enumerate(PdfReader(path).pages, start=1):
        raw_text = page.extract_text() or ""
        for block in SECTION.split(raw_text):
            words = block.split()
            for start in range(0, len(words), 45):
                excerpt = " ".join(words[start : start + 65])
                if len(excerpt) >= 24 and (number, excerpt) not in seen:
                    seen.add((number, excerpt))
                    passages.append(Passage(document, number, excerpt))
                if start + 65 >= len(words):
                    break
    return passages


def load_corpus(cache: Path) -> list[Passage]:
    return [
        passage
        for document in DOCUMENTS
        for passage in pdf_passages(document, cached_pdf(document, cache))
    ]
