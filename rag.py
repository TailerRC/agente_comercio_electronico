"""Módulo de recuperación documental (RAG) sobre ChromaDB para PixelOrbe."""

from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer

BASE_DIR = Path(__file__).resolve().parent
RUTA_CHROMA = BASE_DIR / "chroma_db"
NOMBRE_COLECCION = "pixelorbe_docs"
NOMBRE_MODELO_EMBEDDINGS = "paraphrase-multilingual-MiniLM-L12-v2"

_modelo_embeddings: SentenceTransformer | None = None


def obtener_modelo() -> SentenceTransformer:
    """Carga de forma perezosa y reutiliza el modelo local de embeddings."""
    global _modelo_embeddings
    if _modelo_embeddings is None:
        _modelo_embeddings = SentenceTransformer(NOMBRE_MODELO_EMBEDDINGS)
    return _modelo_embeddings


def generar_embeddings(textos: list[str]) -> list[list[float]]:
    """Genera embeddings normalizados para una lista de textos."""
    if not textos:
        return []
    modelo = obtener_modelo()
    vectores = modelo.encode(textos, normalize_embeddings=True)
    return [list(map(float, vector)) for vector in vectores]


def obtener_cliente_chroma(ruta_chroma: Path | str | None = None) -> chromadb.PersistentClient:
    """Crea un cliente persistente de ChromaDB con telemetría deshabilitada."""
    ruta = Path(ruta_chroma) if ruta_chroma is not None else RUTA_CHROMA
    return chromadb.PersistentClient(
        path=str(ruta),
        settings=Settings(anonymized_telemetry=False),
    )


def obtener_coleccion(
    ruta_chroma: Path | str | None = None,
    crear: bool = False,
) -> Any | None:
    """Obtiene la colección persistente de ChromaDB; retorna None si no existe."""
    ruta = Path(ruta_chroma) if ruta_chroma is not None else RUTA_CHROMA
    if not crear and not ruta.exists():
        return None

    cliente = obtener_cliente_chroma(ruta)
    if crear:
        return cliente.get_or_create_collection(
            name=NOMBRE_COLECCION,
            metadata={"hnsw:space": "cosine"},
        )
    try:
        return cliente.get_collection(name=NOMBRE_COLECCION)
    except Exception:
        return None


def _consultar_coleccion(
    pregunta: str,
    k: int = 4,
    ruta_chroma: Path | str | None = None,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Ejecuta una búsqueda semántica compartida y retorna documentos y metadatos."""
    if not isinstance(pregunta, str) or not pregunta.strip():
        return [], []

    limite = max(1, int(k))
    coleccion = obtener_coleccion(ruta_chroma=ruta_chroma, crear=False)
    if coleccion is None:
        return [], []

    total = coleccion.count()
    if total == 0:
        return [], []

    embedding_pregunta = generar_embeddings([pregunta.strip()])
    resultado = coleccion.query(
        query_embeddings=embedding_pregunta,
        n_results=min(limite, total),
        include=["documents", "metadatas"],
    )
    documentos = (resultado.get("documents") or [[]])[0]
    metadatas = (resultado.get("metadatas") or [[]])[0]
    return documentos, metadatas


def buscar_documentos(pregunta: str, k: int = 4) -> str:
    """Retorna los k fragmentos más relevantes formateados con su archivo fuente."""
    if not isinstance(pregunta, str) or not pregunta.strip():
        return "Por favor, indica qué información técnica o política de la tienda deseas consultar."

    try:
        documentos, metadatas = _consultar_coleccion(pregunta, k=k)
        if not documentos:
            return (
                "No encontré información documental disponible sobre esa consulta. "
                "Asegúrate de haber ejecutado la ingesta documental o reformula tu pregunta."
            )

        bloques = []
        for indice, texto in enumerate(documentos):
            meta = metadatas[indice] if indice < len(metadatas) and metadatas[indice] else {}
            fuente = meta.get("fuente", "documento_desconocido.md")
            seccion = meta.get("seccion", "")
            encabezado = f"[Fuente: {fuente}]" if not seccion else f"[Fuente: {fuente} | Sección: {seccion}]"
            bloques.append(f"{encabezado}\n{texto}")
        return "\n\n---\n\n".join(bloques)
    except Exception as exc:
        return (
            "Ocurrió un inconveniente al consultar la base documental de PixelOrbe "
            f"({type(exc).__name__}). Por favor, intenta nuevamente."
        )


def buscar_fuentes(pregunta: str, k: int = 4) -> list[str]:
    """Retorna únicamente los nombres de archivos fuente recuperados para evaluación RAG."""
    if not isinstance(pregunta, str) or not pregunta.strip():
        return []

    try:
        _, metadatas = _consultar_coleccion(pregunta, k=k)
        return [
            str(meta["fuente"])
            for meta in metadatas
            if isinstance(meta, dict) and meta.get("fuente")
        ]
    except Exception:
        return []
