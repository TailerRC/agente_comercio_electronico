# Interface Contracts: Ingesta y Recuperación RAG (`ingest.py`, `rag.py`)

**Feature**: `specs/002-agente-rag-pixai` | **Date**: 2026-11-30 | **Status**: Planned

## 1. Contrato CLI de `ingest.py`

### Invocación
```bash
python ingest.py [--chunk-size N] [--modo {secciones,fijo}] [--sin-garantia-ref]
```

### Argumentos (`argparse`)
- `--modo` (`str`, default: `"secciones"`, opciones: `["secciones", "fijo"]`):
  - `"secciones"`: divide cada documento `.md` por encabezados de nivel `##`.
  - `"fijo"`: divide por bloques de tamaño fijo de caracteres (`--chunk-size`).
- `--chunk-size` (`int`, default: `800` o `0`/sin límite en modo secciones según configuración): tamaño máximo de fragmento en caracteres; obligatorio/activo en `--modo fijo` y límite de subdivisión opcional en `--modo secciones`.
- `--sin-garantia-ref` (`action="store_true"`, default: `False`): cuando está activo, excluye la sección `## Garantía referencial` de las fichas de producto.

### Comportamiento
1. Lee todos los archivos `*.md` de `data/docs/`.
2. Construye fragmentos autocontenidos con metadatos `fuente`, `categoria` y `seccion`.
3. Recrea o actualiza limpiamente la colección persistente en `chroma_db/` usando el modelo de embeddings `paraphrase-multilingual-MiniLM-L12-v2`.
4. Imprime un resumen claro con cantidad de archivos procesados, total de fragmentos indexados y parámetros usados.

---

## 2. Contrato de Módulo de `rag.py`

### Constantes / Configuración
- Ruta persistente por defecto: `chroma_db/`.
- Modelo de embeddings: `paraphrase-multilingual-MiniLM-L12-v2`.
- Colección persistente compartida con `ingest.py`.

### 2.1 `buscar_documentos`

```python
def buscar_documentos(pregunta: str, k: int = 4) -> str:
```

- **Compatibilidad constitucional**: acepta llamadas con un solo argumento posicional (`buscar_documentos(consulta)`) gracias al valor por defecto `k: int = 4`.
- **Parámetros**:
  - `pregunta` (`str`): consulta en lenguaje natural.
  - `k` (`int`, default `4`): número máximo de fragmentos a recuperar.
- **Retorno (`str`)**:
  - Si `pregunta` es vacía o inválida: retorna mensaje indicando que se especifique una consulta.
  - Si el índice no existe o está vacío: retorna mensaje amigable indicando que no hay documentos indexados aún (sin lanzar excepciones).
  - En éxito: retorna los `k` fragmentos más relevantes formateados claramente con su archivo fuente (`[Fuente: <archivo.md>]` y sección cuando aplique) para que el agente cite la procedencia según la Regla 10 de la constitución.
  - En cualquier error interno: captura la excepción y retorna un `str` descriptivo sin propagar errores.

### 2.2 `buscar_fuentes`

```python
def buscar_fuentes(pregunta: str, k: int = 4) -> list[str]:
```

- **Parámetros**:
  - `pregunta` (`str`): consulta de prueba o usuario.
  - `k` (`int`, default `4`): número máximo de resultados a considerar.
- **Retorno (`list[str]`)**:
  - Lista ordenada por relevancia de hasta `k` nombres de archivo (`metadata["fuente"]`, ej. `["garantias.md", "faq.md", ...]`).
  - Retorna `[]` si la consulta está vacía, el índice no tiene documentos o ocurre un error controlado.
