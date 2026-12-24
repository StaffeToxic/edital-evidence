# Edital Evidence

[![Checks](https://github.com/StaffeToxic/edital-evidence/actions/workflows/checks.yml/badge.svg)](https://github.com/StaffeToxic/edital-evidence/actions/workflows/checks.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Busca em editais acadêmicos da UFPR. Faça uma pergunta em português, leia o trecho encontrado e abra o PDF oficial na página citada. Quando a busca não reúne evidência suficiente, a aplicação informa a abstenção.

![Busca por período de inscrição com um trecho citado e link para a página 1 do PDF](evaluation/demo.png)

## Demonstração local

Com [uv](https://docs.astral.sh/uv/) e Python 3.11 ou superior:

```sh
uv sync --locked
uv run --locked edital serve
```

Abra [a interface local](http://127.0.0.1:8000/) ou [explore a API](http://127.0.0.1:8000/docs). A primeira execução baixa três PDFs oficiais e verifica o SHA-256. As próximas usam `.cache/`. Para baixar o corpus sem iniciar o servidor, use `uv run --locked edital fetch`.

Na interface, experimente **Qual é o valor de cada parcela de monitoria?**. A evidência aponta para o valor de R$ 600,00 na [página 2 do edital de Monitoria](https://prograp.ufpr.br/coafe/wp-content/uploads/sites/15/2025/12/EDITAL_10.2025.PROGRAP.COAPPE.pdf#page=2).

```sh
curl -X POST http://127.0.0.1:8000/api/answer \
  -H 'Content-Type: application/json' \
  -d '{"question":"Qual é o valor de cada parcela de monitoria?","document":"monitoria"}'
```

`POST /api/answer` aceita `question` e o filtro opcional `document`. Devolve `mode`, `answer` e uma lista `citations` com título, página, URL e trecho. `GET /api/documents` lista os IDs do catálogo.

## Como a evidência é selecionada

1. **Extração.** PyPDF extrai o texto. A aplicação divide o conteúdo em passagens sobrepostas, sem cruzar páginas.
2. **Recuperação.** A busca normaliza acentos e flexões do português, ordena as passagens por BM25 e exige cobertura lexical mínima. Se uma pergunta indica um ano em quatro dígitos, a passagem precisa conter esse ano.
3. **Resposta.** O modo padrão usa o próprio trecho mais bem classificado. O título, a página física e o link saem do índice de documentos. Sem um candidato elegível, a API se abstém.

Se tiver [Ollama](https://ollama.com/) instalado, rode `ollama pull qwen2.5:3b` e depois `uv run --locked edital serve --ollama-model qwen2.5:3b`. Nesse modo, o aplicativo pede ao modelo local para selecionar uma frase que responda à pergunta e exige que ela apareça literalmente em uma das passagens recuperadas. Se o servidor Ollama estiver indisponível ou a seleção for inválida, volta ao resultado extrativo. A integração foi testada com respostas simuladas.

## Avaliação

```sh
uv run --locked edital evaluate --out evaluation/results.json
```

A avaliação usa [30 perguntas em português](evaluation/questions.json), todas com o filtro do edital indicado. Para contar como acerto, um trecho recuperado precisa vir do documento de referência, estar em uma página esperada e incluir todos os marcadores de resposta. Os [resultados por pergunta](evaluation/results.json) foram produzidos no modo extrativo.

| Métrica | Resultado |
|---|---:|
| Evidência esperada no primeiro trecho | 17/21 (81,0%) |
| Evidência esperada entre os três primeiros | 18/21 (85,7%) |
| Abstenção em perguntas irrespondíveis | 9/9 (100%) |
| Abstenção em perguntas respondíveis | 1/21 (4,8%) |

**Falhas observadas.** Em `ic-07`, a busca se absteve quando perguntada sobre o início da vigência, embora o texto conste na página 1. Em `mo-03`, foi recuperada a carga horária de participação na SIEPE, na página 6, em vez das horas semanais da monitoria, na página 5. Em `ex-01`, a evidência esperada ficou em segundo lugar porque outra passagem usava os mesmos termos.

A amostra é pequena e concentrada em três editais históricos. Os PDFs dependem de uma camada textual e tabelas complexas podem perder o alinhamento na extração. Consulte a página oficial para verificar a vigência, as retificações e o contexto do trecho.

## Benchmark de recuperação

A avaliação acima usa as perguntas com que os limiares da busca foram ajustados. Para medir a generalização, [44 perguntas novas](evaluation/questions-test.json) cobrem quatro editais fora da demo: 16 com o vocabulário do edital, 16 parafraseadas e 12 sem resposta. Elas foram congeladas antes de qualquer método ser executado sobre elas.

| Escopo | Método | Top 1 | Top 3 | Top 3, lexicais | Top 3, paráfrases | Top 3 com abstenção | Abstenções indevidas | Abstenções corretas |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Com filtro | BM25 (demo) | 8/32 | 16/32 | 14/16 | 2/16 | 12/32 | 18/32 | 11/12 |
| Com filtro | E5-small | 6/32 | 13/32 | 10/16 | 3/16 | 13/32 | 2/32 | 3/12 |
| Com filtro | Híbrido (RRF) | 6/32 | 16/32 | 13/16 | 3/16 | 16/32 | 2/32 | 3/12 |
| Sem filtro | BM25 (demo) | 7/32 | 14/32 | 13/16 | 1/16 | 11/32 | 17/32 | 11/12 |
| Sem filtro | E5-small | 6/32 | 11/32 | 10/16 | 1/16 | 11/32 | 2/32 | 3/12 |
| Sem filtro | Híbrido (RRF) | 9/32 | 13/32 | 13/16 | 0/16 | 13/32 | 2/32 | 3/12 |

As colunas até "paráfrases" medem só a ordenação, sem abstenção. As três últimas aplicam a regra da demo ao BM25 e, aos outros, um limiar de similaridade escolhido na calibração (0,8529).

**Leitura.** Todos os métodos caem nas perguntas novas e quase não recuperam as paráfrases. Os embeddings não superam o BM25 na ordenação, e as diferenças no top 3 não são estatisticamente significativas (teste do sinal). Com abstenção, eles respondem mais, mas o limiar calibrado deixa passar a maioria das perguntas sem resposta. Por isso a demo continua com BM25.

**Limites.** São 32 perguntas respondíveis, um único modelo pequeno e uma única forma de dividir as passagens. As perguntas foram escritas com auxílio de IA, com os editais abertos, e ainda não tiveram revisão humana independente.

```sh
uv sync --locked --extra embeddings
uv run --locked edital benchmark --out evaluation/benchmark.json
```

O extra baixa 487 MB do [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small), com revisão e SHA-256 fixos, e roda na CPU. Veja os [resultados por pergunta](evaluation/benchmark.json) e as [decisões](specs/002-retrieval-benchmark/research.md).

### Passagens com contexto

Muitas passagens são curtas e não dizem de qual edital vieram. Uma variante une as seções curtas até 30 palavras e inclui o título do edital no texto vetorizado. Ela foi escolhida nas 44 perguntas acima e medida em [39 perguntas novas](evaluation/questions-validation.json) sobre três outros editais, congeladas antes da execução. Resultados com filtro por edital:

| Método | Top 1 | Top 3 | Top 3, lexicais | Top 3, paráfrases | Abstenções indevidas | Abstenções corretas |
|---|---:|---:|---:|---:|---:|---:|
| BM25 (demo) | 8/30 | 13/30 | 9/12 | 4/18 | 20/30 | 8/9 |
| E5-small, passagens originais | 7/30 | 9/30 | 7/12 | 2/18 | 0/30 | 3/9 |
| BM25, passagens unidas | 9/30 | 14/30 | 9/12 | 5/18 | 19/30 | 8/9 |
| **E5-small, passagens com contexto** | **16/30** | **23/30** | **10/12** | **13/18** | 1/30 | 4/9 |

**Leitura.** Com contexto, os embeddings superam o BM25 no top 3 (12 perguntas ganhas e 2 perdidas, p = 0,013 no teste do sinal), e o ganho se concentra nas paráfrases. A abstenção continua ruim: eles respondem a 5 das 9 perguntas sem resposta, contra 1 do BM25. Por isso a demo ainda usa BM25.

**Limites.** São 30 perguntas respondíveis, com a mesma origem das anteriores e também sem revisão humana independente. Um dos editais é do LAGEAMB, laboratório que já aparecia no conjunto anterior.

```sh
uv run --locked edital validate --out evaluation/validation.json
```

Veja os [resultados por pergunta](evaluation/validation.json) e o [protocolo](specs/003-contextual-passages/spec.md).

## Testes e fontes

```sh
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ruff format --check .
```

O código usa [três PDFs oficiais](src/edital_evidence/corpus.py), sem incluí-los no repositório. Os testes usam PDFs sintéticos e não exigem rede. Os [artefatos da especificação](specs/001-edital-evidence/spec.md) registram os critérios da demo.

## Como contribuir

O acervo tem só três editais. Sugira outro em uma [issue](https://github.com/StaffeToxic/edital-evidence/issues), com o link oficial do PDF, ou siga o [CONTRIBUTING.md](CONTRIBUTING.md) para adicioná-lo.

## English

**Edital Evidence** answers questions in Portuguese about academic notices from the Federal University of Paraná (UFPR). It returns the matching passage with a link to the page of the official PDF, and abstains when the evidence is insufficient. Retrieval uses BM25 and runs locally; a local Ollama model is optional. On 44 new questions about four notices outside the demo, searching within the right notice, BM25 ranked the expected evidence first for 8 of 32 answerable questions and in the top three for 16. The top three covered 14 of the 16 questions that reuse the notice's wording, but only 2 of the 16 paraphrases. With the demo's abstention rule, it wrongly abstained on 18 of the 32 and correctly abstained on 11 of 12 unanswerable questions. On 39 further questions, embeddings over passages that carry the notice's title put the evidence in the top three for 23 of 30, against 13 for BM25, but they correctly abstained on only 4 of 9 unanswerable questions, so the demo keeps BM25. The higher scores on the original 30 questions (17 of 21 ranked first) come from the set used to tune the search.

## Licença e citação

Código sob a [licença MIT](LICENSE). Os editais pertencem à UFPR e não são redistribuídos aqui. Para citar, use o [CITATION.cff](CITATION.cff).
