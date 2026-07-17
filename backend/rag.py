"""
Lightweight RAG engine for IntelliFin.

- Loads bank policy documents, splits them into sections ("chunks").
- Builds a TF-IDF vector index in pure Python (no heavy dependencies, works fully offline).
- Retrieves the most relevant policy sections for a query using cosine similarity.

This is a real retrieval pipeline (embedding -> vector store -> similarity search),
just implemented with a classic TF-IDF representation so the demo runs anywhere.
"""

import math
import re
from pathlib import Path
from collections import Counter

POLICIES_DIR = Path(__file__).parent / "policies"

# Arabic + English stop words we ignore when building vectors.
_STOP = set("""
the a an and or of to in for on is are be with must not may that this it as at by from
من في على إلى عن أن يجب لا أو و مع هو هي التي الذي هذا ذلك يكون تكون قد كل ما
""".split())


def _tokenize(text: str):
    # Keep Arabic letters, latin letters and digits; lowercase everything.
    tokens = re.findall(r"[A-Za-z؀-ۿ0-9]+", text.lower())
    return [t for t in tokens if t not in _STOP and len(t) > 1]


class Chunk:
    def __init__(self, doc_title, section, text):
        self.doc_title = doc_title
        self.section = section
        self.text = text
        self.tokens = _tokenize(text)
        self.tf = Counter(self.tokens)


class RAGEngine:
    def __init__(self):
        self.chunks = []
        self.idf = {}
        self._load()
        self._build_index()

    def _load(self):
        for path in sorted(POLICIES_DIR.glob("*.md")):
            raw = path.read_text(encoding="utf-8")
            # Document title = first "# " heading.
            title_match = re.search(r"^#\s+(.+)$", raw, re.MULTILINE)
            doc_title = title_match.group(1).strip() if title_match else path.stem

            # Split on "## " section headings so each policy section is one chunk.
            parts = re.split(r"\n##\s+", raw)
            for part in parts[1:]:  # skip the title block
                lines = part.strip().split("\n", 1)
                section = lines[0].strip()
                body = lines[1].strip() if len(lines) > 1 else ""
                self.chunks.append(Chunk(doc_title, section, body))

    def _build_index(self):
        n = len(self.chunks)
        df = Counter()
        for c in self.chunks:
            for term in set(c.tokens):
                df[term] += 1
        self.idf = {t: math.log((1 + n) / (1 + d)) + 1 for t, d in df.items()}

    def _vec(self, tokens):
        tf = Counter(tokens)
        return {t: (c / len(tokens)) * self.idf.get(t, math.log(len(self.chunks) + 1))
                for t, c in tf.items()} if tokens else {}

    @staticmethod
    def _cosine(a, b):
        common = set(a) & set(b)
        dot = sum(a[t] * b[t] for t in common)
        na = math.sqrt(sum(v * v for v in a.values()))
        nb = math.sqrt(sum(v * v for v in b.values()))
        return dot / (na * nb) if na and nb else 0.0

    def search(self, query: str, k: int = 3):
        qvec = self._vec(_tokenize(query))
        scored = []
        for c in self.chunks:
            cvec = {t: (c.tf[t] / len(c.tokens)) * self.idf.get(t, 0) for t in c.tf} if c.tokens else {}
            scored.append((self._cosine(qvec, cvec), c))
        scored.sort(key=lambda x: x[0], reverse=True)
        results = []
        for score, c in scored[:k]:
            results.append({
                "doc_title": c.doc_title,
                "section": c.section,
                "text": c.text,
                "score": round(float(score), 3),
            })
        return results


# Singleton used by the app.
engine = RAGEngine()
