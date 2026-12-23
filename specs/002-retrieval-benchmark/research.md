# Decisões

## Conjuntos separados

- **Decisão:** calibrar nas perguntas de 001 e testar em quatro editais novos, com índices separados.
- **Motivo:** os limiares do BM25 foram ajustados com as perguntas de 001. Medir nelas favoreceria o BM25.
- **Alternativa descartada:** um corpus único. "PROEC" ficaria ambíguo entre os editais de 2025 e 2026.

## Origem das perguntas

As 44 perguntas foram escritas com auxílio de IA, com os editais abertos, e congeladas em commit antes de qualquer método ser executado sobre elas. Página e marcadores foram conferidos por script. Ainda não houve revisão humana independente.

As perguntas não citam anos: o filtro de ano da busca exige o ano dentro da passagem e dominaria a comparação.

## Modelo e execução

- **Decisão:** multilingual-e5-small em ONNX fp32, na CPU, como extra opcional.
- **Motivo:** multilíngue, licença MIT e sem PyTorch. A variante int8 publicada é específica para AVX512-VNNI.

## Resultado

- **Decisão:** manter BM25 na demo. Nem E5-small nem a fusão melhoraram a ordenação de forma significativa, e o limiar de similaridade não transferiu da calibração para o teste.
- **Em aberto:** a causa do baixo acerto em paráfrases não foi investigada. As passagens curtas e sem o título do edital são uma hipótese, não uma conclusão. Testá-la exige perguntas novas, porque este conjunto já foi visto.
