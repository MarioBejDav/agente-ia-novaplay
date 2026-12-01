"""Búsqueda en los documentos de NovaPlay (RAG).

Usa TF-IDF con n-gramas de caracteres: no necesita descargar modelos, funciona
bien con el español (maneja plurales y conjugaciones) y es fácil de explicar.
Si quieres, se puede sustituir por embeddings (Chroma, FAISS...) sin tocar el
resto del proyecto: solo hay que mantener la función `buscar`.
"""
from __future__ import annotations

import re
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

DOCS_DIR = Path(__file__).resolve().parent.parent / "data" / "docs"


def _trocear(texto: str, fuente: str) -> list[dict]:
    """Divide un documento Markdown en fragmentos por secciones '## '."""
    titulo_doc = ""
    fragmentos = []
    for bloque in re.split(r"\n(?=## )", texto):
        bloque = bloque.strip()
        if not bloque:
            continue
        if bloque.startswith("# "):
            primera, _, resto = bloque.partition("\n")
            titulo_doc = primera.lstrip("# ").strip()
            bloque = resto.strip()
            if not bloque:
                continue
        titulo_sec, _, cuerpo = bloque.partition("\n")
        titulo_sec = titulo_sec.lstrip("# ").strip()
        fragmentos.append(
            {
                "fuente": fuente,
                "titulo": f"{titulo_doc} > {titulo_sec}" if titulo_doc else titulo_sec,
                "texto": cuerpo.strip() or titulo_sec,
            }
        )
    return fragmentos


class Buscador:
    def __init__(self, carpeta: Path = DOCS_DIR):
        self.fragmentos: list[dict] = []
        for ruta in sorted(carpeta.glob("*.md")):
            self.fragmentos += _trocear(ruta.read_text(encoding="utf-8"), ruta.name)
        if not self.fragmentos:
            raise RuntimeError(f"No hay documentos .md en {carpeta}")
        self.vectorizador = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), lowercase=True, sublinear_tf=True
        )
        corpus = [f"{f['titulo']}. {f['texto']}" for f in self.fragmentos]
        self.matriz = self.vectorizador.fit_transform(corpus)

    def buscar(self, consulta: str, k: int = 4, umbral: float = 0.08) -> list[dict]:
        vec = self.vectorizador.transform([consulta])
        puntuaciones = cosine_similarity(vec, self.matriz)[0]
        orden = puntuaciones.argsort()[::-1][:k]
        return [
            {**self.fragmentos[i], "puntuacion": round(float(puntuaciones[i]), 3)}
            for i in orden
            if puntuaciones[i] >= umbral
        ]


_buscador: Buscador | None = None


def buscar(consulta: str, k: int = 5) -> list[dict]:
    global _buscador
    if _buscador is None:
        _buscador = Buscador()
    return _buscador.buscar(consulta, k=k)
