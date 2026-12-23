import hashlib
import tempfile
from collections.abc import Callable
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

Embedder = Callable[[list[str]], list[list[float]]]

MODEL = {
    "name": "intfloat/multilingual-e5-small",
    "revision": "614241f622f53c4eeff9890bdc4f31cfecc418b3",
    "files": {
        "onnx/model.onnx": "ca456c06b3a9505ddfd9131408916dd79290368331e7d76bb621f1cba6bc8665",
        "onnx/tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    },
}
BATCH = 16


def cached_model_file(name: str, sha256: str, cache: Path) -> Path:
    path = cache / Path(name).name
    if path.exists():
        with path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() == sha256:
                return path

    url = f"https://huggingface.co/{MODEL['name']}/resolve/{MODEL['revision']}/{name}"
    cache.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=cache, delete=False) as file:
        temporary = Path(file.name)
        try:
            with urlopen(url, timeout=60) as response:
                while chunk := response.read(1024 * 1024):
                    digest.update(chunk)
                    file.write(chunk)
        except (OSError, URLError) as error:
            file.close()
            temporary.unlink()
            raise ValueError(f"Falha ao baixar {url}: {error}") from error
    if digest.hexdigest() != sha256:
        temporary.unlink()
        raise ValueError(f"O conteúdo publicado mudou: {url}")
    temporary.replace(path)
    return path


def load_embedder(cache: Path) -> Embedder:
    """Load the pinned E5 model on CPU. Needs the optional `embeddings` extra."""
    try:
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Padding, Tokenizer, Truncation
    except ImportError as error:
        raise SystemExit("Instale o extra: uv sync --locked --extra embeddings") from error

    model, tokenizer_file = (
        cached_model_file(name, sha256, cache / "e5-small")
        for name, sha256 in MODEL["files"].items()
    )
    spec = Tokenizer.from_file(str(tokenizer_file))
    spec.truncation = Truncation(max_length=512)
    spec.padding = Padding(pad_id=spec.token_to_id("<pad>"), pad_token="<pad>")
    tokenizer = spec.compile()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
    inputs = {entry.name for entry in session.get_inputs()}

    def embed(texts: list[str]) -> list[list[float]]:
        vectors = []
        for start in range(0, len(texts), BATCH):
            batch = tokenizer.encode_batch(texts[start : start + BATCH])
            ids = np.array([item.ids for item in batch], dtype=np.int64)
            mask = np.array([item.attention_mask for item in batch], dtype=np.int64)
            feed = {
                "input_ids": ids,
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(ids),
            }
            hidden = session.run(None, {k: v for k, v in feed.items() if k in inputs})[0]
            pooled = (hidden * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
            vectors.extend((pooled / np.linalg.norm(pooled, axis=1, keepdims=True)).tolist())
        return vectors

    return embed
