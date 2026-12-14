import argparse
import json
from pathlib import Path

import uvicorn

from .corpus import DOCUMENTS, cached_pdf, load_corpus
from .evaluate import evaluate
from .search import SearchIndex
from .web import create_app


def main() -> None:
    parser = argparse.ArgumentParser(prog="edital")
    parser.add_argument("--cache", type=Path, default=Path(".cache"))
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("fetch", help="Baixa e verifica os PDFs do catálogo")
    demo = subcommands.add_parser("serve", help="Inicia a interface web e a API local")
    demo.add_argument("--port", type=int, default=8000)
    demo.add_argument("--ollama-model", help="Seleciona evidências com um modelo local opcional")
    benchmark = subcommands.add_parser("evaluate", help="Avalia a recuperação do modo extrativo")
    benchmark.add_argument("--dataset", type=Path, default=Path("evaluation/questions.json"))
    benchmark.add_argument("--out", type=Path)
    args = parser.parse_args()

    if args.command == "fetch":
        for doc in DOCUMENTS:
            print(cached_pdf(doc, args.cache))
    elif args.command == "serve":
        uvicorn.run(create_app(args.cache, args.ollama_model), host="127.0.0.1", port=args.port)
    else:
        report = evaluate(SearchIndex(load_corpus(args.cache)), args.dataset)
        data = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        if args.out:
            args.out.write_text(data, encoding="utf-8")
        print(json.dumps(report["summary"], ensure_ascii=False))
