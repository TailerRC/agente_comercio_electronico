# Data Model: Agente Conversacional PixAI y Sistema RAG

**Feature**: `specs/002-agente-rag-pixai` | **Date**: 2026-11-30

## 1. FragmentoDocumental (ChromaDB)

Representa cada fragmento indexado en la colección persistente de ChromaDB ubicada en `chroma_db/`.

| Campo | Tipo | Descripción | Reglas / Valores |
|-------|------|-------------|------------------|
| `id` | `str` | Identificador único determinista del fragmento | Formato sugerido: `{fuente}::{indice}` (permite re-ingesta limpia) |
| `document` | `str` | Texto autocontenido del fragmento | Incluye encabezado del documento (`# Título`) + contenido de la sección para preservar contexto semántico; nunca vacío |
| `embedding` | `list[float]` | Vector denso generado con `paraphrase-multilingual-MiniLM-L12-v2` | Dimensión 384 |
| `metadata.fuente` | `str` | Nombre exacto del archivo fuente `.md` | Ej.: `"garantias.md"`, `"ficha_laptop_lenovo_ideapad_15.md"` |
| `metadata.categoria` | `str` | Categoría del producto o `"politicas"` | Extraída de línea `Categoría: <cat>` en fichas o `"politicas"` en documentos generales |
| `metadata.seccion` | `str` | Título del encabezado `##` correspondiente | Ej.: `"Especificaciones"`, `"Plazos de garantía por categoría de producto"`, o `"Fragmento N"` en `--modo fijo` |

### Reglas de Transformación (`ingest.py`)
- Entrada: todos los archivos `*.md` dentro de `data/docs/` (excluyendo archivos no `.md` como `.gitkeep`).
- Con `--modo secciones` (por defecto): divide por encabezados de nivel 2 (`^##\s+(.+)$`). Si `--chunk-size` es menor que la longitud de una sección, subdivide por párrafos/caracteres conservando el prefijo del documento y los metadatos.
- Con `--modo fijo`: fragmenta el documento en bloques de hasta `--chunk-size` caracteres con solapamiento configurable.
- Con `--sin-garantia-ref`: omite cualquier sección cuyo título normalizado corresponda a `Garantía referencial` en archivos de fichas (`ficha_*.md`).

---

## 2. SesionConversacional (Memoria en `agent.py`)

Estado conversacional almacenado en memoria bajo `HISTORIAL: dict[str, list[dict]]`.

| Campo / Estructura | Tipo | Descripción |
|--------------------|------|-------------|
| Clave (`chat_id`) | `str` | Normalizado mediante `str(chat_id)` para soportar entradas `str` e `int` |
| Valor (`mensajes`) | `list[dict]` | Lista cronológica de mensajes compatibles con OpenAI Chat Completions (`user`, `assistant`, `tool`) |

### Reglas de Ventana Deslizante
- Límite máximo por sesión: **`16` mensajes** recientes (`MAX_HISTORIAL = 16`).
- El mensaje con rol `"system"` se construye dinámicamente (o se antepone siempre fuera del recorte), garantizando que las instrucciones de **PixAI** / **PixelOrbe** nunca sean expulsadas por la ventana deslizante.
- Al truncar a los últimos 16 mensajes, si el primer elemento restante tiene rol `"tool"` (huérfano de su mensaje `"assistant"` con `tool_calls`), se avanza el inicio hasta el primer mensaje `"user"` para mantener validez estructural ante la API OpenAI.
- El comando `/reset` (o una función auxiliar `limpiar_historial(chat_id)`) vacía la entrada correspondiente a ese `chat_id` sin afectar otras sesiones.

---

## 3. RegistroEvaluacion (`data/eval_preguntas.json`)

Dataset estático JSON utilizado para medir objetivamente la recuperación RAG.

```json
[
  {
    "pregunta": "¿Cuántos meses de garantía tienen las laptops en PixelOrbe?",
    "fuente_esperada": "garantias.md"
  }
]
```

### Reglas de Validación
- Arreglo JSON de al menos **20 objetos**.
- Cada objeto DEBE contener exactamente las claves obligatorias:
  - `pregunta` (`str`, no vacía): consulta realista de cliente en español.
  - `fuente_esperada` (`str`): nombre exacto de un archivo `.md` existente en `data/docs/`.
- Cobertura mínima: debe incluir preguntas sobre los 4 documentos de políticas (`garantias.md`, `devoluciones.md`, `envios_pagos.md`, `faq.md`) y una muestra diversa de fichas técnicas de distintas categorías.

---

## 4. ReporteMetricasRAG (`evaluar_rag.py`)

Métricas calculadas sobre el conjunto total $N \ge 20$ de preguntas usando `fuentes = buscar_fuentes(pregunta, k=4)`:

- **$\text{Hit}@k$** ($k \in \{1, 3, 4\}$): Proporción de preguntas donde `fuente_esperada` aparece al menos una vez en `fuentes[:k]`.
  $$\text{Hit}@k = \frac{1}{N} \sum_{i=1}^{N} \mathbb{I}(\text{fuente\_esperada}_i \in \text{fuentes}_i[:k])$$
- **$\text{MRR}$ (Mean Reciprocal Rank)**: Promedio del inverso de la primera posición $r_i \in \{1, 2, 3, 4\}$ donde aparece `fuente_esperada` en `fuentes[:4]` (o $0$ si no aparece).
  $$\text{MRR} = \frac{1}{N} \sum_{i=1}^{N} \text{rr}_i, \quad \text{rr}_i = \begin{cases} \frac{1}{r_i} & \text{si } \text{fuente\_esperada}_i \in \text{fuentes}_i[:4] \\ 0 & \text{en otro caso} \end{cases}$$
