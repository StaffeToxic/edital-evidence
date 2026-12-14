# Plano de implementação

- Python com uv, PyPDF para extração e FastAPI para demo local e API.
- Recuperação lexical via BM25 sobre passagens, normalização do português e limiar de cobertura ponderada.
- Seleção opcional de um trecho com Ollama local, validando a citação retornada.
- Catálogo oficial com SHA-256, cache de PDFs e avaliação independente do servidor.
- Testes offline para extração de PDF, busca e abstenção, API, seleção do modelo e cálculo das métricas.
- Verificação do fluxo real com PDFs oficiais e registro dos erros observados.
