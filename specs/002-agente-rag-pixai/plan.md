# Implementation Plan: Agente Conversacional PixAI y Sistema RAG

**Branch**: `jerzy` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-agente-rag-pixai/spec.md`

## Summary

Implementación de la Fase 2 (Agente Conversacional con Function Calling y Sistema RAG - Jerzy) para PixelOrbe (**PixAI**), sobre la base congelada de la Fase 1. Comprende cuatro entregables principales y su suite de pruebas unitarias aisladas:

1. **Ingesta documental (`ingest.py`)**: Parser Markdown por encabezados `##` (y modo alternativo `--modo fijo` por tamaño de caracteres para experimentación en Google Colab), con soporte CLI (`--chunk-size`, `--modo`, `--sin-garantia-ref`), generación de metadatos `{"fuente": nombre_archivo, "categoria": categoria, "seccion": titulo_seccion}` e indexación persistente en ChromaDB (`chroma_db/`) usando embeddings locales multilingües (`paraphrase-multilingual-MiniLM-L12-v2`).
2. **Recuperación RAG (`rag.py`)**: Expone `buscar_documentos(pregunta: str, k: int = 4) -> str` para consumo del agente (retornando texto formateado con trazabilidad `[Fuente: <archivo>]` sin propagar excepciones) y `buscar_fuentes(pregunta: str, k: int = 4) -> list[str]` para evaluación cuantitativa.
3. **Agente conversacional (`agent.py`)**: Cliente compatible con OpenAI (`openai.OpenAI(api_key=..., base_url=...)`) configurado vía `python-dotenv` (`LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `NOMBRE_TIENDA`, `NOMBRE_AGENTE`), bucle de tool-calling de hasta 5 iteraciones por turno con listas centralizadas `TOOLS` y `FUNCS`, integración de las 4 tools de `tools_db.py` + `buscar_documentos`, historial por `chat_id` en `dict[str, list[dict]]` truncado a los últimos 16 mensajes (preservando siempre el system prompt), función pública `responder(chat_id: str | int, mensaje_usuario: str) -> str` y bucle interactivo por consola con `/reset` y `/salir`.
4. **Evaluación RAG y pruebas unitarias (`data/eval_preguntas.json`, `evaluar_rag.py`, `tests/test_rag.py`, `tests/test_agent.py`)**: Dataset de al menos 20 preguntas etiquetadas (políticas y fichas técnicas), cálculo de `Hit@1`, `Hit@3`, `Hit@4` y `MRR`, y pruebas unitarias sin consumo de créditos de API (usando mocks para el LLM y ChromaDB aislado en `tmp_path`) preservando intactos los 42 tests de la Fase 1.

## Technical Context

**Language/Version**: Python 3.10+ (entorno actual Python 3.14 en `venv`).

**Primary Dependencies**: `openai`, `chromadb`, `sentence-transformers` (modelo `paraphrase-multilingual-MiniLM-L12-v2`), `python-dotenv`, `pytest` (todas ya declaradas en [requirements.txt](../../requirements.txt)).

**Storage**:
- Vectorial persistente: ChromaDB con `PersistentClient(path="chroma_db")` para fragmentos de los 52 documentos en `data/docs/`.
- Relacional existente (solo lectura vía tools): SQLite `data/tienda.db` de Fase 1 mediante `tools_db.py`.
- Memoria conversacional en tiempo de ejecución: `dict[str, list[dict]]` en RAM indexado por `chat_id`.

**Testing**: `pytest` con:
- Suite nueva en `tests/test_rag.py` y `tests/test_agent.py` usando colecciones ChromaDB temporales en `tmp_path` y mocks de `OpenAI` (cero consumo de API).
- Suite congelada de Fase 1 (`tests/test_tools_db.py`, 42 tests) ejecutándose sin modificaciones al 100% en verde.

**Target Platform**: Multiplataforma (Windows local y Linux/Google Colab para pruebas de ingesta y evaluación RAG).

**Project Type**: Subsistemas de recuperación documental (RAG), agente conversacional CLI/biblioteca y evaluador de métricas.

**Performance Goals**:
- Indexación completa de los 52 archivos Markdown en pocos segundos tras carga del modelo de embeddings.
- Recuperación semántica (`buscar_documentos` / `buscar_fuentes`) en tiempo sub-segundo una vez inicializado el modelo en memoria.
- Bucle del agente acotado a un máximo de 5 iteraciones de tool-calling por turno para evitar ciclos infinitos y controlar latencia.

**Constraints**:
- Prohibido modificar o romper archivos de Fase 1 (`database.py`, `init_db.py`, `tools_db.py`, `generar_fichas.py`, `tests/test_tools_db.py`, `specs/001-capa-datos-pixelorbe/`).
- Prohibido hardcodear credenciales o exponerlas en logs/prompts; lectura estricta desde `.env`.
- Todas las tools retornan `str` y nunca propagan excepciones hacia el bucle del agente.
- Ventana deslizante de historial limitada a los últimos 16 mensajes por `chat_id`, preservando siempre el `system` prompt y evitando mensajes `tool` huérfanos.
- Estructura centralizada de `TOOLS` y `FUNCS` para permitir que la Fase 3 (`bot.py`, `tools_ext.py`) añada `enviar_correo` y `tipo_de_cambio` sin refactorizar `agent.py`.

**Scale/Scope**: 52 documentos Markdown (48 fichas técnicas + 4 políticas), al menos 20 preguntas etiquetadas en `data/eval_preguntas.json`, 5 herramientas iniciales en `agent.py` (4 de `tools_db.py` + `buscar_documentos`).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio / Regla | Estado | Justificación / Cumplimiento |
|-------------------|--------|------------------------------|
| **I. Seguridad y Gestión de Secretos (Reglas 1-3)** | **PASS** | `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `NOMBRE_TIENDA` y `NOMBRE_AGENTE` se leen exclusivamente desde `.env` vía `python-dotenv`. No se escribe SQL nuevo; todo acceso a BD ocurre por `tools_db.py`. |
| **II. Estabilidad de Contratos (Reglas 4-7)** | **PASS** | `buscar_documentos(pregunta: str, k: int = 4) -> str` es compatible posicionalmente con `buscar_documentos(consulta: str) -> str`; `responder(chat_id: str \| int, mensaje_usuario: str) -> str` cumple la firma constitucional. Todas las funciones públicas capturan errores internos. |
| **III. Comportamiento Fidedigno y Anclaje (Reglas 8-11)** | **PASS** | El system prompt obliga a responder en español cortés como PixAI, consultar SQLite para precios/stock y RAG para políticas/fichas citando `[Fuente: <archivo>]`, y pedir confirmación explícita (cliente, producto, cantidad, precio unitario y total) antes de `registrar_pedido`. |
| **IV. Calidad y Relevos (Reglas 12-17)** | **PASS** | Desarrollo en rama `jerzy` limitado a archivos de Fase 2. `TOOLS` y `FUNCS` quedan limpios para Fase 3. Suite `pytest` nueva + 42 tests existentes en verde. |
| **V. Código Limpio y Documentación (Reglas 18-20)** | **PASS** | Módulos, funciones y pruebas nuevas documentados con docstrings y comentarios claros en español. |
| **Enmienda Fase 2 (Reglas 1-4)** | **PASS** | Identidad `PixAI`/`PixelOrbe` por variables de entorno; prohibición estricta de inventar datos; confirmación explícita previa a `registrar_pedido`; cero modificaciones a archivos de Fase 1. |

*Re-check post-design (Fase 1)*: El modelo de datos y los contratos definidos en [data-model.md](data-model.md) y [contracts/](contracts/) mantienen compatibilidad 100% con todas las reglas anteriores sin desviaciones ni complejidad innecesaria.

## Project Structure

### Documentation (this feature)

```text
specs/002-agente-rag-pixai/
├── plan.md              # Este plan de implementación
├── research.md          # Decisiones técnicas y alternativas (Fase 0)
├── data-model.md        # Esquemas de chunks, historial y evaluación (Fase 1)
├── quickstart.md        # Guía reproducible de ejecución y pruebas (Fase 1)
├── contracts/
│   ├── rag.md           # Contratos de ingest.py y rag.py (Fase 1)
│   └── agent.md         # Contratos de agent.py y evaluar_rag.py (Fase 1)
└── tasks.md             # Lista de tareas (/speckit-tasks, siguiente comando)
```

### Source Code (repository root)

```text
agente_comercio_electronico/
├── ingest.py                  # [Fase 2] Ingesta Markdown, chunking y ChromaDB persistente
├── rag.py                     # [Fase 2] buscar_documentos() y buscar_fuentes()
├── agent.py                   # [Fase 2] PixAI: OpenAI tool-calling, TOOLS/FUNCS, memoria, CLI
├── evaluar_rag.py             # [Fase 2] Evaluación Hit@1, Hit@3, Hit@4 y MRR
├── data/
│   ├── docs/                  # [Fase 1 - solo lectura] 48 fichas + 4 políticas (.md)
│   ├── tienda.db              # [Fase 1 - solo lectura vía tools_db] Base SQLite
│   └── eval_preguntas.json    # [Fase 2] >= 20 preguntas etiquetadas para evaluación RAG
├── chroma_db/                 # [Fase 2 - generado] Colección vectorial persistente
├── tests/
│   ├── test_tools_db.py       # [Fase 1 - INTOCABLE] 42 pruebas existentes de Rodrigo
│   ├── test_rag.py            # [Fase 2] Pruebas unitarias de ingesta y recuperación RAG
│   └── test_agent.py          # [Fase 2] Pruebas unitarias de estructura y flujo de agent.py (mock LLM)
├── init_db.py                 # [Fase 1 - INTOCABLE]
├── tools_db.py                # [Fase 1 - INTOCABLE]
└── generar_fichas.py          # [Fase 1 - INTOCABLE]
```

**Structure Decision**: Se mantiene la arquitectura plana en la raíz del proyecto definida en Fase 1 y alineada con `pytest.ini` (`pythonpath = .`, `testpaths = tests`), implementando directamente sobre los archivos placeholder existentes (`ingest.py`, `rag.py`, `agent.py`, `evaluar_rag.py`) y añadiendo `data/eval_preguntas.json`, `tests/test_rag.py` y `tests/test_agent.py`.

## Complexity Tracking

No existen violaciones a la constitución ni excepciones de complejidad que justificar.
