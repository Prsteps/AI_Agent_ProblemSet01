from __future__ import annotations

import ast
import os
import json
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import numpy as np
import litellm

# Optional local fallback
try:
    from sklearn.feature_extraction.text import TfidfVectorizer
except Exception:  # pragma: no cover
    TfidfVectorizer = None  # type: ignore


@dataclass
class CodeChunk:
    path: str
    symbol: str
    start_line: int
    end_line: int
    text: str


def _workspace_root() -> Path:
    return Path(os.getcwd()).resolve()


def _cache_dir() -> Path:
    d = Path(".simplecoder_cache")
    d.mkdir(parents=True, exist_ok=True)
    return d


class CodeRAG:
    """
    AST chunking (functions/classes + file header) + vector retrieval.

    Primary: litellm.embedding (requires provider key)
    Fallback: local TF-IDF vectors (no key required; needs scikit-learn)
    """

    def __init__(self, embedder_model: str, index_pattern: str = "**/*.py", top_k: int = 6):
        self.embedder_model = embedder_model
        self.index_pattern = index_pattern
        self.top_k = top_k

        self.chunks: List[CodeChunk] = []
        self.embeddings: Optional[np.ndarray] = None  # [N, D]

        # TF-IDF fallback state
        self._tfidf = None
        self._tfidf_matrix = None

    def build_or_load(self) -> None:
        cache_path = _cache_dir() / "rag_index.json"
        if cache_path.exists():
            try:
                data = json.loads(cache_path.read_text(encoding="utf-8"))
                if data.get("embedder_model") == self.embedder_model and data.get("index_pattern") == self.index_pattern:
                    self.chunks = [CodeChunk(**c) for c in data["chunks"]]
                    embs = data.get("embeddings", None)
                    self.embeddings = np.array(embs, dtype=np.float32) if embs is not None else None
                    return
            except Exception:
                pass

        self._build_fresh()
        self._save_cache()

    def _save_cache(self) -> None:
        cache_path = _cache_dir() / "rag_index.json"
        data = {
            "embedder_model": self.embedder_model,
            "index_pattern": self.index_pattern,
            "chunks": [c.__dict__ for c in self.chunks],
            "embeddings": self.embeddings.tolist() if self.embeddings is not None else None,
        }
        cache_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _iter_files(self) -> List[Path]:
        root = _workspace_root()
        return sorted([p for p in root.glob(self.index_pattern) if p.is_file() and p.suffix == ".py"])

    def _extract_chunks(self, path: Path) -> List[CodeChunk]:
        rel = str(path.relative_to(_workspace_root())).replace("\\", "/")
        try:
            src = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return []

        try:
            tree = ast.parse(src)
        except SyntaxError:
            return []

        chunks: List[CodeChunk] = []

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if not hasattr(node, "lineno") or not hasattr(node, "end_lineno"):
                    continue
                start = int(node.lineno)
                end = int(node.end_lineno)
                symbol = getattr(node, "name", "<anon>")

                lines = src.splitlines()
                text = "\n".join(lines[start - 1 : end])
                if len(text) > 9000:
                    text = text[:9000]
                chunks.append(CodeChunk(rel, symbol, start, end, text))

        # file header chunk: imports/constants
        lines = src.splitlines()
        header_n = min(80, len(lines))
        header = "\n".join(lines[:header_n])
        chunks.append(CodeChunk(rel, "__file_header__", 1, header_n, header))
        return chunks

    def _embed_texts_remote(self, texts: List[str]) -> np.ndarray:
        resp = litellm.embedding(model=self.embedder_model, input=texts)
        vecs = [d["embedding"] for d in resp["data"]]
        arr = np.array(vecs, dtype=np.float32)
        # normalize for cosine
        norm = np.linalg.norm(arr, axis=1, keepdims=True) + 1e-8
        return arr / norm

    def _build_tfidf(self) -> None:
        if TfidfVectorizer is None:
            raise RuntimeError(
                "scikit-learn not installed; cannot use TF-IDF fallback. "
                "Install with: pip install scikit-learn"
            )
        corpus = [f"{c.path}\n{c.symbol}\n{c.text}" for c in self.chunks]
        self._tfidf = TfidfVectorizer(stop_words="english", max_features=50000)
        self._tfidf_matrix = self._tfidf.fit_transform(corpus)

    def _build_fresh(self) -> None:
        files = self._iter_files()
        chunks: List[CodeChunk] = []
        for p in files:
            chunks.extend(self._extract_chunks(p))
        self.chunks = chunks

        if not self.chunks:
            self.embeddings = None
            return

        texts = [f"{c.path}\n{c.symbol}\n{c.text}" for c in self.chunks]
        try:
            self.embeddings = self._embed_texts_remote(texts)
        except Exception:
            # No key / provider not configured => fall back later
            self.embeddings = None

    def query(self, q: str, top_k: Optional[int] = None) -> List[CodeChunk]:
        if not self.chunks:
            self.build_or_load()

        if not self.chunks:
            return []

        k = top_k or self.top_k

        # Path 1: remote embeddings
        if self.embeddings is not None and self.embeddings.shape[0] == len(self.chunks):
            qv = self._embed_texts_remote([q])[0]
            sims = (self.embeddings @ qv).astype(np.float32)
            idx = np.argsort(-sims)[:k]
            return [self.chunks[i] for i in idx]

        # Path 2: local TF-IDF
        if self._tfidf is None or self._tfidf_matrix is None:
            self._build_tfidf()

        qv = self._tfidf.transform([q])
        sims = (self._tfidf_matrix @ qv.T).toarray().reshape(-1)
        idx = np.argsort(-sims)[:k]
        return [self.chunks[i] for i in idx]
