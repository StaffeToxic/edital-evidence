# Decisões

## Resultado

- **Decisão:** manter BM25 na demo e registrar o ganho de ordenação.
- **Motivo:** o top 3 subiu de 13/30 para 23/30 (12 ganhas, 2 perdidas, p = 0,013), mas as abstenções corretas caíram de 8/9 para 4/9. O protocolo exigia as duas condições.
- **Contexto e modelo importam juntos:** sozinhos, os embeddings ficaram em 9/30 e as passagens unidas com BM25, em 14/30. O efeito do título e o da união não foram separados na validação.

## Alternativas

- **Fusão com BM25 (RRF):** 18/30 nas passagens com contexto, abaixo dos embeddings sozinhos.
- **Centralizar os vetores por edital:** não superou a configuração escolhida nas perguntas de 002.

## Em aberto

A similaridade não separa bem as perguntas sem resposta. O próximo passo é uma verificação da resposta sobre as passagens recuperadas. Testá-la exige perguntas novas, porque estas já foram vistas.
