"""Ingesta del corpus Markdown: chunking, embeddings e indexación en ChromaDB."""

import argparse
import re
import unicodedata
from pathlib import Path

import rag

BASE_DIR = Path(__file__).resolve().parent
RUTA_DOCS = BASE_DIR / "data" / "docs"
DEFAULT_CHUNK_SIZE = 800
SOLAPAMIENTO_FIJO = 120
TAMANO_LOTE = 64

_PATRON_SECCION = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
_PATRON_TITULO = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)
_PATRON_CATEGORIA = re.compile(r"^Categor[ií]a:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)


def _normalizar_clave(texto: str) -> str:
    """Convierte a minúsculas sin tildes para comparar títulos de sección."""
    descompuesto = unicodedata.normalize("NFD", texto.strip().lower())
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


def _extraer_titulo_y_categoria(texto: str, nombre_archivo: str) -> tuple[str, str]:
    """Extrae el título principal (#) y la categoría del documento Markdown."""
    coinc_titulo = _PATRON_TITULO.search(texto)
    titulo = coinc_titulo.group(1).strip() if coinc_titulo else Path(nombre_archivo).stem

    coinc_cat = _PATRON_CATEGORIA.search(texto)
    if coinc_cat:
        categoria = coinc_cat.group(1).strip().lower()
    elif nombre_archivo.startswith("ficha_"):
        categoria = "productos"
    else:
        categoria = "politicas"
    return titulo, categoria


def _dividir_texto_largo(
    texto: str,
    chunk_size: int,
    solapamiento: int = SOLAPAMIENTO_FIJO,
) -> list[str]:
    """Divide un texto en fragmentos acotados respetando límites de palabra/línea."""
    contenido = texto.strip()
    if not contenido:
        return []
    if chunk_size <= 0 or len(contenido) <= chunk_size:
        return [contenido]

    solape = max(0, min(solapamiento, chunk_size // 4))
    fragmentos: list[str] = []
    inicio = 0
    total = len(contenido)

    while inicio < total:
        fin = min(total, inicio + chunk_size)
        if fin < total:
            corte = contenido.rfind("\n", inicio, fin)
            if corte <= inicio + chunk_size // 3:
                corte = contenido.rfind(" ", inicio, fin)
            if corte > inicio + chunk_size // 3:
                fin = corte

        trozo = contenido[inicio:fin].strip()
        if trozo:
            fragmentos.append(trozo)

        if fin >= total:
            break
        siguiente = fin - solape
        inicio = siguiente if siguiente > inicio else fin

    return fragmentos


def _extraer_secciones_h2(texto: str) -> list[tuple[str, str]]:
    """Separa un documento Markdown en pares (titulo_seccion, contenido)."""
    coincidencias = list(_PATRON_SECCION.finditer(texto))
    if not coincidencias:
        cuerpo = texto.strip()
        return [("General", cuerpo)] if cuerpo else []

    secciones: list[tuple[str, str]] = []
    for idx, match in enumerate(coincidencias):
        titulo_sec = match.group(1).strip()
        inicio_cuerpo = match.end()
        fin_cuerpo = coincidencias[idx + 1].start() if idx + 1 < len(coincidencias) else len(texto)
        cuerpo = texto[inicio_cuerpo:fin_cuerpo].strip()
        if cuerpo:
            secciones.append((titulo_sec, cuerpo))
    return secciones


def _es_garantia_referencial(titulo_seccion: str, nombre_archivo: str) -> bool:
    """Detecta la sección de garantía referencial en fichas de productos."""
    return nombre_archivo.startswith("ficha_") and _normalizar_clave(titulo_seccion) == "garantia referencial"


def fragmentar_markdown(
    texto: str,
    nombre_archivo: str,
    modo: str = "secciones",
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    sin_garantia_ref: bool = False,
) -> list[dict]:
    """Convierte un documento Markdown en fragmentos autocontenidos con metadatos."""
    if not texto or not texto.strip():
        return []

    titulo, categoria = _extraer_titulo_y_categoria(texto, nombre_archivo)
    secciones = _extraer_secciones_h2(texto)
    resultados: list[dict] = []

    if modo == "fijo":
        if sin_garantia_ref and secciones:
            partes_filtradas = [
                f"## {sec}\n{cuerpo}"
                for sec, cuerpo in secciones
                if not _es_garantia_referencial(sec, nombre_archivo)
            ]
            texto_base = f"# {titulo}\nCategoría: {categoria}\n\n" + "\n\n".join(partes_filtradas)
        else:
            texto_base = texto.strip()

        tamano = chunk_size if chunk_size > 0 else DEFAULT_CHUNK_SIZE
        bloques = _dividir_texto_largo(texto_base, chunk_size=tamano)
        for idx, bloque in enumerate(bloques, start=1):
            prefijo = f"{titulo} ({categoria})\n"
            contenido = bloque if idx == 1 or bloque.startswith(f"# {titulo}") else f"{prefijo}{bloque}"
            resultados.append(
                {
                    "id": f"{nombre_archivo}::{len(resultados)}",
                    "texto": contenido.strip(),
                    "metadata": {
                        "fuente": nombre_archivo,
                        "categoria": categoria,
                        "seccion": f"Fragmento {idx}",
                    },
                }
            )
        return resultados

    # Modo por defecto: segmentación semántica por encabezados ##
    for seccion, cuerpo in secciones:
        if sin_garantia_ref and _es_garantia_referencial(seccion, nombre_archivo):
            continue

        encabezado_ctx = f"{titulo} | Categoría: {categoria} | Sección: {seccion}"
        texto_completo = f"{encabezado_ctx}\n{cuerpo}"
        if chunk_size > 0 and len(texto_completo) > chunk_size:
            capacidad_cuerpo = max(150, chunk_size - len(encabezado_ctx) - 1)
            sub_bloques = _dividir_texto_largo(cuerpo, chunk_size=capacidad_cuerpo)
        else:
            sub_bloques = [cuerpo]

        for sub in sub_bloques:
            resultados.append(
                {
                    "id": f"{nombre_archivo}::{len(resultados)}",
                    "texto": f"{encabezado_ctx}\n{sub}".strip(),
                    "metadata": {
                        "fuente": nombre_archivo,
                        "categoria": categoria,
                        "seccion": seccion,
                    },
                }
            )

    return resultados


def ingestar_documentos(
    ruta_docs: Path | str = RUTA_DOCS,
    ruta_chroma: Path | str | None = None,
    modo: str = "secciones",
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    sin_garantia_ref: bool = False,
) -> dict:
    """Lee archivos .md de data/docs/, los fragmenta e indexa en ChromaDB persistente."""
    directorio_docs = Path(ruta_docs)
    if not directorio_docs.exists():
        raise FileNotFoundError(f"No existe el directorio de documentos: {directorio_docs}")

    archivos_md = sorted(directorio_docs.glob("*.md"))
    todos_fragmentos: list[dict] = []

    for archivo in archivos_md:
        contenido = archivo.read_text(encoding="utf-8")
        fragmentos = fragmentar_markdown(
            texto=contenido,
            nombre_archivo=archivo.name,
            modo=modo,
            chunk_size=chunk_size,
            sin_garantia_ref=sin_garantia_ref,
        )
        todos_fragmentos.extend(fragmentos)

    ruta_destino = Path(ruta_chroma) if ruta_chroma is not None else rag.RUTA_CHROMA
    ruta_destino.mkdir(parents=True, exist_ok=True)
    cliente = rag.obtener_cliente_chroma(ruta_destino)

    try:
        cliente.delete_collection(name=rag.NOMBRE_COLECCION)
    except Exception:
        pass

    coleccion = cliente.get_or_create_collection(
        name=rag.NOMBRE_COLECCION,
        metadata={"hnsw:space": "cosine"},
    )

    for inicio in range(0, len(todos_fragmentos), TAMANO_LOTE):
        lote = todos_fragmentos[inicio : inicio + TAMANO_LOTE]
        textos = [item["texto"] for item in lote]
        vectores = rag.generar_embeddings(textos)
        coleccion.add(
            ids=[item["id"] for item in lote],
            documents=textos,
            metadatas=[item["metadata"] for item in lote],
            embeddings=vectores,
        )

    return {
        "archivos": len(archivos_md),
        "fragmentos": len(todos_fragmentos),
        "modo": modo,
        "chunk_size": chunk_size,
        "sin_garantia_ref": sin_garantia_ref,
        "ruta_chroma": str(ruta_destino),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Configura y parsea los argumentos CLI para pruebas en local y Google Colab."""
    parser = argparse.ArgumentParser(
        description="Ingesta de documentos Markdown de PixelOrbe hacia ChromaDB."
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=DEFAULT_CHUNK_SIZE,
        help=f"Tamaño máximo de fragmento en caracteres (por defecto: {DEFAULT_CHUNK_SIZE}).",
    )
    parser.add_argument(
        "--modo",
        choices=["secciones", "fijo"],
        default="secciones",
        help="Estrategia de segmentación: 'secciones' (por encabezados ##) o 'fijo'.",
    )
    parser.add_argument(
        "--sin-garantia-ref",
        action="store_true",
        default=False,
        help="Omite la sección 'Garantía referencial' de las fichas de productos.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    """Punto de entrada CLI de ingesta documental."""
    args = parse_args(argv)
    resumen = ingestar_documentos(
        modo=args.modo,
        chunk_size=args.chunk_size,
        sin_garantia_ref=args.sin_garantia_ref,
    )
    print(
        f"Ingesta completada: {resumen['archivos']} archivos, "
        f"{resumen['fragmentos']} fragmentos indexados en '{resumen['ruta_chroma']}' "
        f"(modo={resumen['modo']}, chunk_size={resumen['chunk_size']}, "
        f"sin_garantia_ref={resumen['sin_garantia_ref']})."
    )


if __name__ == "__main__":
    main()
