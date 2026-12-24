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

# Held-out notices for the retrieval benchmark, kept apart from the demo catalogue.
TEST_DOCUMENTS = (
    Document(
        "extensao-2026",
        "Bolsa Extensão 2026 · PROEC 06/2026",
        "http://www.proec.ufpr.br/download/extensao/2026/"
        "SEI_8817628_PROEC__Edital%2006.2026%20-%20assinado.pdf",
        "52692a13d067758968e3409557492bde33899b9758bc0a3b9ff9ace0aba8885b",
    ),
    Document(
        "biblioteca-saude",
        "Bolsa Biblioteca SB · SiBi 1/2026",
        "https://bibliotecas.ufpr.br/wp-content/uploads/2026/03/Edital-SB-Bolsa_extensao-2026.pdf",
        "a84a1085a989c40e6f55be4e8e79b730250ceed75bc295a568d9d9b558ce396d",
    ),
    Document(
        "lageamb-pibic",
        "Bolsas de Iniciação Científica · LAGEAMB 12/2026",
        "https://lageamb.ufpr.br/wp-content/uploads/2019/05/LAGEAMB_12_2026_PIBIC_assinado.pdf",
        "7279672a4a37363ec6a50e8c353f18702be1defe81819ac5dc7049d154e9b315",
    ),
    Document(
        "labmater-hidrogenio",
        "Bolsa de Graduação · LABMATER 17/2026",
        "https://palotina.ufpr.br/labmater/wp-content/uploads/sites/7/2026/06/"
        "Edital-01-2026-Edital-selecao-Graduacao-SANEPAR-FUNPAR-UFPR-assinatura.pdf",
        "254f9505ad1d61f834445fc0f38ed33e4a21913541fcf270470fb8ebc8315411",
    ),
)

# Notices used once, to confirm a change chosen on TEST_DOCUMENTS.
VALIDATION_DOCUMENTS = (
    Document(
        "picce-pibex",
        "Bolsa de Extensão PIBEX · Rede Paraná Faz Ciência 74/2026",
        "https://picce.ufpr.br/wp-content/uploads/2026/02/EDITAL-74_2026_PIBEX.pdf",
        "ecf31358a0bbfe5c4c54bf2e5490ff86c3de451ba291e901a931e2e1420e7efc",
    ),
    Document(
        "lageamb-extensao",
        "Bolsa de Extensão · LAGEAMB 17/2026",
        "https://lageamb.ufpr.br/wp-content/uploads/2019/05/LAGEAMB_17_2026_PIBEX_P7_assinado.pdf",
        "62f6218385e1274f3fbaefec61021dfe73cca2c80e57ed329c15ad985f01ddaa",
    ),
    Document(
        "bioquimica-ic",
        "Bolsa de Iniciação Científica · Bioquímica 2026",
        "https://bio.ufpr.br/bioquimica/wp-content/uploads/sites/31/2026/08/"
        "Edital-IC_Prof.-Silvia-Cadena.pdf",
        "5280f95e0f241ed516f68870af93423bce49d84f686d8e68716fb1709a6bfb61",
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


def merge_short(blocks: list[list[str]], min_words: int) -> list[list[str]]:
    """Join consecutive sections until each has at least `min_words` words."""
    merged: list[list[str]] = []
    for words in blocks:
        if merged and len(merged[-1]) < min_words:
            merged[-1] = merged[-1] + words
        else:
            merged.append(words)
    return merged


def pdf_passages(document: Document, path: Path, min_words: int = 0) -> list[Passage]:
    passages = []
    seen = set()
    for number, page in enumerate(PdfReader(path).pages, start=1):
        raw_text = page.extract_text() or ""
        blocks = [block.split() for block in SECTION.split(raw_text)]
        for words in merge_short(blocks, min_words):
            for start in range(0, len(words), 45):
                excerpt = " ".join(words[start : start + 65])
                if len(excerpt) >= 24 and (number, excerpt) not in seen:
                    seen.add((number, excerpt))
                    passages.append(Passage(document, number, excerpt))
                if start + 65 >= len(words):
                    break
    return passages


def load_corpus(
    cache: Path, documents: tuple[Document, ...] = DOCUMENTS, min_words: int = 0
) -> list[Passage]:
    return [
        passage
        for document in documents
        for passage in pdf_passages(document, cached_pdf(document, cache), min_words)
    ]
