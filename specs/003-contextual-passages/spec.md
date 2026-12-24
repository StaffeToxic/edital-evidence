# 003 · Passagens com contexto

Verificar se dar contexto às passagens melhora a busca por perguntas parafraseadas, em perguntas que não participaram da escolha.

## Protocolo, fixado antes da execução

- **Escolha:** entre 18 combinações testadas nas 44 perguntas de 002, já vistas, a configuração com mais acertos no top 3 foi E5-small sem fusão, com seções curtas unidas até 30 palavras e o título do edital no texto vetorizado (21/32, contra 16/32 do BM25).
- **Validação:** 39 perguntas novas sobre três editais novos: 12 com o vocabulário do edital, 18 parafraseadas e 9 sem resposta. São congeladas em commit antes de qualquer método ser executado sobre elas, e a configuração não muda depois.
- **Comparação principal:** acerto no top 3, com filtro por edital, contra o BM25 nas passagens da demo, com teste do sinal bilateral.
- **Limiar de abstenção:** escolhido só nas 30 perguntas de 001.
- A demo só muda se o ganho se confirmar e as abstenções corretas não piorarem.
