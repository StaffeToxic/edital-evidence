# 001 · Busca em editais acadêmicos

Um estudante pesquisa prazos, requisitos e valores nos PDFs oficiais da UFPR usando perguntas em português.

## Histórias

- **P1 · Consultar.** Perguntar, opcionalmente selecionar um edital e receber um trecho relevante com título, página e link.
- **P1 · Reconhecer lacunas.** Receber uma abstenção quando a recuperação não reúne evidência suficiente.
- **P2 · Reproduzir.** Executar uma avaliação com 30 perguntas curadas e inspecionar o resultado de cada consulta.

## Critérios

- A primeira execução baixa três PDFs oficiais vinculados a SHA-256 e mantém cópias locais para reuso.
- A interface e a API exibem evidência extraída, página física começando em 1 e link para a mesma página.
- A avaliação cobre consultas respondíveis e irrespondíveis, inclusive negativas que compartilham vocabulário com o corpus.
- O modo opcional com modelo local aceita somente citações literais verificadas no trecho recuperado.
