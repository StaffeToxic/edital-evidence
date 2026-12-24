import argparse
import json
from pathlib import Path

import uvicorn

from .benchmark import CONTEXT_MIN_WORDS, compare_context, run_benchmark
from .corpus import DOCUMENTS, TEST_DOCUMENTS, VALIDATION_DOCUMENTS, cached_pdf, load_corpus
from .evaluate import evaluate
from .search import SearchIndex
from .web import create_app


def read_questions(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_report(path: Path, report: dict) -> None:
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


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
    comparison = subcommands.add_parser(
        "benchmark", help="Compara BM25, embeddings e busca híbrida (extra embeddings)"
    )
    comparison.add_argument(
        "--calibration", type=Path, default=Path("evaluation/questions.json"), metavar="JSON"
    )
    comparison.add_argument(
        "--test", type=Path, default=Path("evaluation/questions-test.json"), metavar="JSON"
    )
    comparison.add_argument("--out", type=Path)
    validation = subcommands.add_parser(
        "validate", help="Mede as passagens com contexto em perguntas novas (extra embeddings)"
    )
    validation.add_argument("--out", type=Path)
    args = parser.parse_args()

    if args.command == "fetch":
        for doc in DOCUMENTS:
            print(cached_pdf(doc, args.cache))
    elif args.command == "serve":
        uvicorn.run(create_app(args.cache, args.ollama_model), host="127.0.0.1", port=args.port)
    elif args.command == "benchmark":
        from .embeddings import MODEL, load_embedder

        report = run_benchmark(
            (load_corpus(args.cache), read_questions(args.calibration)),
            (load_corpus(args.cache, TEST_DOCUMENTS), read_questions(args.test)),
            load_embedder(args.cache),
        )
        report = {"model": MODEL, **report}
        if args.out:
            write_report(args.out, report)
        print(json.dumps(report["test"]["summary"], ensure_ascii=False, indent=2))
    elif args.command == "validate":
        from .embeddings import MODEL, load_embedder

        embed = load_embedder(args.cache)
        calibration = read_questions(Path("evaluation/questions.json"))
        questions = read_questions(Path("evaluation/questions-validation.json"))
        plain, context = (
            run_benchmark(
                (load_corpus(args.cache, min_words=min_words), calibration),
                (load_corpus(args.cache, VALIDATION_DOCUMENTS, min_words), questions),
                embed,
                titles=titles,
            )
            for min_words, titles in ((0, False), (CONTEXT_MIN_WORDS, True))
        )
        versus = compare_context(plain, context)
        report = {"model": MODEL, "versus_bm25": versus, "plain": plain, "context": context}
        if args.out:
            write_report(args.out, report)
        summaries = {name: report[name]["test"]["summary"] for name in ("plain", "context")}
        print(json.dumps({"versus_bm25": versus, **summaries}, ensure_ascii=False, indent=2))
    else:
        report = evaluate(SearchIndex(load_corpus(args.cache)), args.dataset)
        if args.out:
            write_report(args.out, report)
        print(json.dumps(report["summary"], ensure_ascii=False))
