# 002 · Benchmark de recuperação

Comparar BM25, embeddings densos e fusão híbrida nas mesmas passagens, com perguntas que não participaram de nenhum ajuste.

## Critérios

- Calibração: as 30 perguntas e os três editais de 001. Teste: 44 perguntas novas sobre quatro editais que não fazem parte da demo.
- O teste tem 16 perguntas com o vocabulário do edital, 16 parafraseadas e 12 sem resposta no edital.
- Cada pergunta respondível tem página e marcadores verificados contra o texto extraído. O benchmark falha se um marcador deixar de existir.
- Cada método é medido com filtro por edital e buscando nos quatro editais.
- Limiares de abstenção são escolhidos só na calibração.
- A demo continua usando BM25, sem dependências novas. Embeddings são um extra opcional.
- Os testes automatizados não baixam o modelo nem usam rede.
