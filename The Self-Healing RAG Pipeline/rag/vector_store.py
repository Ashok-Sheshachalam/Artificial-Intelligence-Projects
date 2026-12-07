"""Small in-memory dense vector index; replace with Qdrant/pgvector at scale."""
import hashlib
import math
import re
from pathlib import Path
from typing import Protocol
from .schemas import Chunk

class Embeddings(Protocol):
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...

class HashEmbeddings:
    """Deterministic lexical demo embeddings, not semantic production embeddings."""
    def __init__(self, dimensions=512):
        self.dimensions = dimensions

    def embed_query(self, text):
        vector = [0.0] * self.dimensions
        for token in re.findall(r'\w+', text.lower()):
            index = int.from_bytes(hashlib.sha256(token.encode()).digest()[:4], 'big') % self.dimensions
            vector[index] += 1.0
        return vector

    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]


def load_chunks(directory: Path, size=90, overlap=15) -> list[Chunk]:
    if not 0 <= overlap < size:
        raise ValueError('Require 0 <= overlap < size')
    chunks = []
    for path in sorted(directory.rglob('*.md')):
        source = path.relative_to(directory).as_posix()
        words = path.read_text(encoding='utf-8').split()
        for i, start in enumerate(range(0, len(words), size-overlap)):
            text = ' '.join(words[start:start+size])
            chunks.append({'id': f'{source}#{i+1}', 'source': source, 'text': text})
            if start+size >= len(words):
                break
    if not chunks:
        raise ValueError(f'No nonempty Markdown documents in {directory}')
    return chunks


def unit(vector):
    norm = math.sqrt(sum(x*x for x in vector))
    return [x/norm for x in vector] if norm else vector

class VectorStore:
    def __init__(self, chunks: list[Chunk], embeddings: Embeddings):
        self.chunks = chunks
        self.embeddings = embeddings
        self.vectors = [unit(v) for v in embeddings.embed_documents([c['text'] for c in chunks])]
        if len(self.vectors) != len(chunks):
            raise ValueError('Embedding count mismatch')

    def search(self, query: str, k: int) -> list[Chunk]:
        q = unit(self.embeddings.embed_query(query))
        if not any(q):
            return []
        scores = []
        for i, v in enumerate(self.vectors):
            if len(v) != len(q):
                raise ValueError('Embedding dimension mismatch')
            scores.append((sum(a*b for a,b in zip(q,v)), i))
        scores.sort(key=lambda pair: (-pair[0], pair[1]))
        return [self.chunks[i] for _, i in scores[:k]]
