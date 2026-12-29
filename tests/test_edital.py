import hashlib
import io
import json
import re

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from edital_evidence import answer, corpus
from edital_evidence.corpus import DOCUMENTS, Document, Passage
from edital_evidence.evaluate import evaluate
from edital_evidence.search import SearchIndex
from edital_evidence.web import PACKAGE, create_app


@pytest.fixture
def sample_pdf(tmp_path):
    path = tmp_path / "sample.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.drawString(72, 730, "1.1 O curso inicia outubro e termina em novembro.")
    pdf.showPage()
    pdf.drawString(72, 730, "2.1 As inscrições estarão abertas até 19/06/2027.")
    pdf.save()
    return path


@pytest.fixture
def index(sample_pdf):
    passages = corpus.pdf_passages(DOCUMENTS[0], sample_pdf)
    return SearchIndex(
        passages + [Passage(DOCUMENTS[1], 1, "As inscrições estarão abertas até 22/06/2027.")]
    )


def test_search_cites_pdf_page_and_scopes_by_document(index):
    results = index.search("Ate quando estarão abertas as inscricoes?", DOCUMENTS[0].id)
    assert len(results) == 1
    assert results[0].passage.page == 2
    assert results[0].passage.url.endswith("#page=2")
    assert "19/06/2027" in results[0].passage.text


@pytest.mark.parametrize("question", ["", "Existe?", "Quanto custa o estacionamento?", "test"])
def test_search_abstains_for_missing_evidence(index, question):
    assert index.search(question) == []


def test_explicit_year_must_be_supported_by_the_returned_passage(index):
    query = "Até quando estarão abertas as inscrições em 2027?"
    assert index.search(query, DOCUMENTS[0].id)
    assert index.search(query.replace("2027", "2028"), DOCUMENTS[0].id) == []


def test_download_replaces_bad_cache_and_reuses_valid_pdf(tmp_path, sample_pdf, monkeypatch):
    data = sample_pdf.read_bytes()
    document = Document(
        "test", "Synthetic", "https://example.org/test.pdf", hashlib.sha256(data).hexdigest()
    )
    path = tmp_path / "test.pdf"
    path.write_bytes(b"wrong cached data")
    monkeypatch.setattr(corpus, "urlopen", lambda url, timeout: io.BytesIO(data))
    assert corpus.cached_pdf(document, tmp_path).read_bytes() == data
    monkeypatch.setattr(corpus, "urlopen", lambda *args, **kwargs: pytest.fail("network reused"))
    assert corpus.cached_pdf(document, tmp_path) == path


def test_pdf_pin_detects_changed_source(tmp_path, monkeypatch):
    monkeypatch.setattr(corpus, "urlopen", lambda url, timeout: io.BytesIO(b"%PDF- wrong"))
    with pytest.raises(ValueError, match="conteúdo publicado mudou"):
        corpus.cached_pdf(DOCUMENTS[0], tmp_path)


@pytest.mark.parametrize(
    "generated, mode",
    [
        ("As inscrições estarão abertas até 19/06/2027.", "ollama"),
        ("As inscrições vão até 1 de janeiro de 2070.", "extrativo"),
    ],
)
def test_ollama_only_accepts_literal_evidence(index, tmp_path, monkeypatch, generated, mode):
    def local_response(request, timeout):
        assert request.full_url == "http://127.0.0.1:11434/api/generate"
        body = json.loads(request.data)
        assert "19/06/2027" in body["prompt"]
        output = {"response": json.dumps({"indice": 0, "frase": generated})}
        return io.BytesIO(json.dumps(output).encode())

    monkeypatch.setattr(answer, "urlopen", local_response)
    with TestClient(create_app(tmp_path, model="demo", index=index)) as client:
        response = client.post(
            "/api/answer",
            json={
                "question": "Até quando estarão abertas as inscrições?",
                "document": DOCUMENTS[0].id,
            },
        )
    assert response.status_code == 200
    output = response.json()
    assert output["mode"] == mode
    assert output["answer"] in output["citations"][0]["excerpt"]
    assert output["citations"][0]["page"] == 2
    assert "2070" not in output["answer"]


def test_home_result_and_api_abstention(index, tmp_path):
    with TestClient(create_app(tmp_path, index=index)) as client:
        home = client.get(
            "/",
            params={
                "q": "Até quando estarão abertas as inscrições?",
                "document": DOCUMENTS[0].id,
            },
        )
        assert home.status_code == 200
        assert "Abrir PDF na página 2" in home.text
        assert "19/06/2027" in home.text
        response = client.post("/api/answer", json={"question": "Quanto custa o estacionamento?"})
        assert response.json() == {"mode": "abstencao", "answer": None, "citations": []}
        assert client.post("/api/answer", json={"question": "   "}).status_code == 422


def test_unknown_document_is_not_reported_as_missing_evidence(index, tmp_path):
    question = "Até quando estarão abertas as inscrições?"
    with TestClient(create_app(tmp_path, index=index)) as client:
        response = client.post(
            "/api/answer", json={"question": question, "document": "inexistente"}
        )
        assert response.status_code == 404
        assert "GET /api/documents" in response.json()["detail"]
        for query in (question, ""):
            page = client.get("/", params={"q": query, "document": "inexistente"})
            assert page.status_code == 200
            assert "Edital não encontrado" in page.text
            assert "Sem evidência suficiente" not in page.text


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_text_and_links_have_readable_contrast(theme):
    css = (PACKAGE / "static" / "style.css").read_text(encoding="utf-8")
    light, dark = css.split("@media (prefers-color-scheme: dark)")
    colors = dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6});", light))
    if theme == "dark":
        colors |= dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6});", dark))

    def luminance(color):
        channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    def contrast(a, b):
        high, low = sorted((luminance(a), luminance(b)), reverse=True)
        return (high + 0.05) / (low + 0.05)

    for text in ("ink", "muted", "action"):
        for background in ("paper", "white"):
            assert contrast(colors[text], colors[background]) >= 4.5
    assert contrast("#ffffff", colors["button"]) >= 4.5
    assert contrast("#ffffff", colors["button-hover"]) >= 4.5


def test_evaluation_checks_page_and_exact_fact(index, tmp_path):
    dataset = tmp_path / "questions.json"
    question = {
        "id": "r1",
        "document": DOCUMENTS[0].id,
        "question": "Até quando estarão abertas as inscrições?",
        "evidence": {"document": DOCUMENTS[0].id, "pages": [2], "facts": ["19/06/2027"]},
    }
    wrong_page = {**question, "id": "r2", "evidence": {**question["evidence"], "pages": [1]}}
    unrelated = {"id": "r3", "question": "Quanto custa o estacionamento?", "evidence": None}
    dataset.write_text(json.dumps([question, wrong_page, unrelated]), encoding="utf-8")
    report = evaluate(index, dataset)
    assert report["summary"] == {
        "answerable": 2,
        "hit_at_1": 1,
        "hit_at_3": 1,
        "false_abstentions": 0,
        "unanswerable": 1,
        "correct_abstentions": 1,
    }
