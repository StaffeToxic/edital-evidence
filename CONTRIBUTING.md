# Contribuindo

## Adicionar um edital

1. Use o PDF publicado no site oficial da UFPR, com camada de texto.
2. Acrescente um `Document` em [`corpus.py`](src/edital_evidence/corpus.py) com ID, título, URL e SHA-256 do arquivo. Não inclua o PDF no repositório.
3. Acrescente perguntas em [`questions.json`](evaluation/questions.json), com a página esperada, e inclua algumas que o edital não responde.
4. Rode a avaliação e envie o novo `results.json`, inclusive se as métricas piorarem.

```sh
uv run --locked edital evaluate --out evaluation/results.json
```

## Verificações

```sh
uv sync --locked
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ruff format --check .
```

Use [Conventional Commits](https://www.conventionalcommits.org/pt-br/) em inglês, com uma mudança lógica por pull request.
