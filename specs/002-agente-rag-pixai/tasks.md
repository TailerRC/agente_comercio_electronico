---
description: "Task list for feature implementation: Agente Conversacional PixAI y Sistema RAG"
---

# Tasks: Agente Conversacional PixAI y Sistema RAG

**Input**: Design documents from `specs/002-agente-rag-pixai/` (`spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/rag.md`, `contracts/agent.md`, `quickstart.md`)

**Prerequisites**: `plan.md` (required), `spec.md` (required), `research.md`, `data-model.md`, `contracts/rag.md`, `contracts/agent.md`

**Tests**: Se incluyen tareas de pruebas unitarias automatizadas en `tests/test_rag.py` y `tests/test_agent.py` usando ChromaDB temporal en `tmp_path` y mocks para el cliente LLM (cero consumo de créditos API), manteniendo intactos los 42 tests existentes en `tests/test_tools_db.py`.

**Organization**: Tareas organizadas por fase y por historia de usuario (`US1` a `US5`) para permitir implementación incremental ordenada por dependencias y validación independiente.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Puede ejecutarse en paralelo (archivos diferentes, sin dependencias sobre tareas incompletas).
- **[Story]**: Historia de usuario a la que pertenece (`[US1]`, `[US2]`, `[US3]`, `[US4]`, `[US5]`); las fases Setup, Foundational y Polish no llevan etiqueta `[USx]`.
- Cada tarea especifica rutas exactas de archivos y restricciones clave del diseño.

## Path Conventions

- Módulos principales en raíz: `ingest.py`, `rag.py`, `agent.py`, `evaluar_rag.py`
- Datos y corpus: `data/docs/` (solo lectura), `data/tienda.db` (solo lectura vía `tools_db.py`), `data/eval_preguntas.json`, `chroma_db/`
- Pruebas automatizadas: `tests/test_rag.py`, `tests/test_agent.py` (y `tests/test_tools_db.py` congelado)
- Archivos de Fase 1 intocables: `init_db.py`, `tools_db.py`, `generar_fichas.py`, `tests/test_tools_db.py`, `specs/001-capa-datos-pixelorbe/`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Verificar dependencias, variables de entorno y línea base verde de la Fase 1 antes de implementar código de la Fase 2.

- [X] T001 Verificar dependencias instaladas (`openai`, `chromadb`, `sentence-transformers`, `python-dotenv`, `pytest`) respecto a `requirements.txt` y configuración de `pytest.ini`
- [X] T002 [P] Verificar plantilla de variables (`LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `NOMBRE_TIENDA`, `NOMBRE_AGENTE`) en `.env.example` y confirmar que `.gitignore` excluye `.env` y `chroma_db/`
- [X] T003 [P] Ejecutar línea base de los 42 tests congelados de Fase 1 en `tests/test_tools_db.py` y confirmar existencia de los 52 archivos `.md` en `data/docs/`

---

## Phase 2: Foundational (Infraestructura Vectorial y Contratos Base RAG)

**Purpose**: Construir el soporte compartido de embeddings locales, persistencia en ChromaDB y contratos base de recuperación documental que desbloquean tanto al agente (`agent.py`) como al evaluador (`evaluar_rag.py`).

**⚠️ CRITICAL**: Ninguna historia de usuario de `agent.py` o `evaluar_rag.py` debe darse por integrada hasta completar esta fase.

- [X] T004 Implementar configuración de embeddings locales (`paraphrase-multilingual-MiniLM-L12-v2`) con `sentence-transformers` y `chromadb.PersistentClient(path="chroma_db")` en `rag.py` (incluyendo inicialización perezosa para evitar recargas repetidas)
- [X] T005 Implementar parser Markdown por encabezados `##` e indexación base con metadatos `{"fuente": nombre_archivo, "categoria": categoria, "seccion": titulo_seccion}` y IDs deterministas `{fuente}::{indice}` en `ingest.py`
- [X] T006 Implementar `buscar_documentos(pregunta: str, k: int = 4) -> str` (retornando fragmentos formateados con `[Fuente: <archivo>]` y capturando errores sin propagar excepciones) y `buscar_fuentes(pregunta: str, k: int = 4) -> list[str]` en `rag.py`

**Checkpoint**: Base vectorial y funciones públicas de `rag.py` operativas; quedan desbloqueadas las historias `US1`–`US5`.

---

## Phase 3: User Story 1 - Asistencia Comercial Basada en Datos Reales y Catálogo (Priority: P1) 🎯 MVP

**Goal**: Habilitar a PixAI en `agent.py` para responder en español claro y amable sobre stock, precios en USD, historial, especificaciones técnicas y políticas citando fuentes, solicitando aclaración ante ambigüedad y rechazando cortesmente consultas fuera de catálogo sin inventar datos.

**Independent Test**: Ejecutar `tests/test_agent.py` con cliente OpenAI simulado verificando llamadas a `consultar_stock`, `consultar_precio`, `listar_pedidos` y `buscar_documentos`, contenido obligatorio del `system` prompt (identidad PixAI/PixelOrbe, prohibición de inventar datos, desambiguación y rechazo fuera de catálogo) sin consumir créditos de API.

### Tests for User Story 1

- [X] T007 [P] [US1] Crear pruebas unitarias con mocks de OpenAI para validar identidad `NOMBRE_AGENTE`/`NOMBRE_TIENDA`, reglas del system prompt (no inventar datos, citar fuentes, aclarar productos ambiguos, rechazar fuera de catálogo) y despacho hacia `consultar_stock`, `consultar_precio`, `listar_pedidos` y `buscar_documentos` en `tests/test_agent.py`

### Implementation for User Story 1

- [X] T008 [US1] Implementar carga de variables desde `.env` (`LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `NOMBRE_TIENDA`, `NOMBRE_AGENTE`) e inicialización del cliente `OpenAI(api_key=..., base_url=...)` en `agent.py`
- [X] T009 [US1] Redactar función constructora del `system` prompt de PixAI/PixelOrbe (español amable, prohibición de inventar precios/stock/especificaciones/políticas, cita `[Fuente: <archivo>]`, solicitud de aclaración ante múltiples coincidencias y rechazo cortés fuera de catálogo) en `agent.py`
- [X] T010 [US1] Registrar los esquemas JSON de `consultar_stock`, `consultar_precio`, `listar_pedidos` y `buscar_documentos` en `TOOLS` y mapear sus callables en `FUNCS` dentro de `agent.py`

**Checkpoint**: PixAI responde consultas comerciales y documentales con datos reales y mocks validados.

---

## Phase 4: User Story 2 - Flujo de Compra con Confirmación Explícita y Memoria por Sesión (Priority: P1)

**Goal**: Garantizar que el flujo de pedidos verifique stock y solicite confirmación explícita con el resumen completo (cliente, producto, cantidad, precio unitario y total) antes de llamar a `registrar_pedido`, manteniendo historial aislado por `chat_id` con ventana deslizante de hasta 16 mensajes.

**Independent Test**: Probar en `tests/test_agent.py` dos sesiones simultáneas con distinto `chat_id` verificando aislamiento total, truncamiento a los últimos 16 mensajes preservando el `system` prompt y sin mensajes `tool` huérfanos, además del flujo de confirmación explícita previo a `registrar_pedido`.

### Tests for User Story 2

- [X] T011 [P] [US2] Añadir pruebas unitarias en `tests/test_agent.py` para verificar aislamiento de `HISTORIAL` entre `chat_id` distintos (aceptando `str` e `int`), truncamiento de ventana deslizante a 16 mensajes preservando `system` prompt y sin mensajes `tool` huérfanos, y validación de esquema/reglas de `registrar_pedido`

### Implementation for User Story 2

- [X] T012 [US2] Implementar `HISTORIAL: dict[str, list[dict]]`, normalización `str(chat_id)` y helper de ventana deslizante truncada a los últimos 16 mensajes (preservando siempre el `system` prompt y evitando mensajes `tool` huérfanos al inicio) en `agent.py`
- [X] T013 [US2] Registrar el esquema `registrar_pedido(cliente: str, email: str, producto_id: int, cantidad: int)` en `TOOLS` y `FUNCS`, reforzando en el `system` prompt y descripción de tool la verificación previa de stock y confirmación explícita obligatoria con resumen (cliente, producto, cantidad, precio unitario y total) en `agent.py`

**Checkpoint**: Flujo completo de compra segura y memoria independiente por sesión operativo y probado.

---

## Phase 5: User Story 3 - Ingesta Configurable y Recuperación Documental (Priority: P2)

**Goal**: Completar las opciones CLI de `ingest.py` (`--chunk-size`, `--modo`, `--sin-garantia-ref`) para experimentación en Google Colab y entorno local, indexar los 52 documentos reales en `chroma_db/` y cubrir `ingest.py` + `rag.py` con pruebas aisladas.

**Independent Test**: Ejecutar `tests/test_rag.py` sobre un corpus temporal y ChromaDB aislado en `tmp_path` validando los modos `secciones` y `fijo`, el flag `--sin-garantia-ref`, metadatos (`fuente`, `categoria`, `seccion`), `buscar_documentos` y `buscar_fuentes`; además ejecutar `python ingest.py` sobre `data/docs/`.

### Tests for User Story 3

- [X] T014 [P] [US3] Crear suite unitaria en `tests/test_rag.py` cubriendo fragmentación por `##`, `--modo fijo` con `--chunk-size`, exclusión con `--sin-garantia-ref`, metadatos (`fuente`, `categoria`, `seccion`), formato `[Fuente: ...]` de `buscar_documentos`, lista ordenada de `buscar_fuentes` y manejo sin excepciones ante índice vacío/consulta vacía usando `tmp_path`

### Implementation for User Story 3

- [X] T015 [US3] Implementar soporte CLI completo con `argparse` (`--chunk-size`, `--modo` con opciones `secciones`/`fijo`, `--sin-garantia-ref`) y sub-fragmentación cuando aplique en `ingest.py`
- [X] T016 [US3] Ejecutar la ingesta completa de los 52 documentos de `data/docs/` hacia la colección persistente en `chroma_db/` mediante `python ingest.py` y verificar conteo de archivos y fragmentos indexados

**Checkpoint**: `ingest.py` y `rag.py` configurables para Colab/local, colección `chroma_db/` poblada y `tests/test_rag.py` en verde.

---

## Phase 6: User Story 4 - Bucle de Tool-Calling, Resiliencia, Consola Interactiva y Extensibilidad Fase 3 (Priority: P2)

**Goal**: Consolidar `responder(chat_id, mensaje_usuario)` con bucle acotado a 5 iteraciones de tool-calling, manejo robusto de excepciones LLM/JSON/tools, estructura limpia `TOOLS`/`FUNCS` lista para Fase 3, y bucle interactivo por consola con `/reset` y `/salir`.

**Independent Test**: Verificar en `tests/test_agent.py` el encadenamiento multi-tool (hasta 5 iteraciones), recuperación ante error del cliente OpenAI o argumentos JSON inválidos, limpieza con `/reset`, y validar manualmente la sesión interactiva con `python agent.py`.

### Tests for User Story 4

- [X] T017 [P] [US4] Añadir pruebas unitarias en `tests/test_agent.py` para el bucle de hasta 5 iteraciones de tool-calling (encadenando dos o más tools y tope en 5), manejo resiliente ante excepciones del cliente LLM o tool desconocida/JSON inválido, y reinicio de sesión de consola (`/reset`)

### Implementation for User Story 4

- [X] T018 [US4] Implementar la función pública `responder(chat_id: str | int, mensaje_usuario: str) -> str` con bucle `for` de hasta 5 iteraciones de `tool_calls`, parseo seguro de JSON, despacho limpio vía `FUNCS` y captura total de excepciones en `agent.py`
- [X] T019 [US4] Implementar bloque interactivo `if __name__ == "__main__":` con soporte para comandos `/reset` (limpiar historial del chat activo) y `/salir` (salida limpia) en `agent.py`

**Checkpoint**: Agente completamente funcional vía `responder()` y consola interactiva, resiliente a fallos y extensible para Fase 3 (`bot.py`, `tools_ext.py`).

---

## Phase 7: User Story 5 - Dataset y Evaluación Cuantitativa del RAG (Priority: P3)

**Goal**: Crear el dataset de evaluación etiquetado de al menos 20 preguntas (`data/eval_preguntas.json`) y el script `evaluar_rag.py` para medir objetivamente `Hit@1`, `Hit@3`, `Hit@4` y `MRR` sobre el corpus indexado.

**Independent Test**: Validar el esquema JSON de `data/eval_preguntas.json` (>= 20 entradas válidas apuntando a archivos reales en `data/docs/`), probar las fórmulas de métricas con mock en `tests/test_rag.py` y ejecutar `python evaluar_rag.py` contra `chroma_db/` verificando `Hit@4 >= 0.85` y `MRR >= 0.70`.

### Tests for User Story 5

- [X] T020 [P] [US5] Añadir pruebas en `tests/test_rag.py` que validen estructura (`>= 20` preguntas con claves `pregunta` y `fuente_esperada` existentes en `data/docs/`) de `data/eval_preguntas.json` y el cálculo exacto de `Hit@1`, `Hit@3`, `Hit@4` y `MRR` en `evaluar_rag.py`

### Implementation for User Story 5

- [X] T021 [P] [US5] Crear dataset `data/eval_preguntas.json` con al menos 20 preguntas etiquetadas `[{"pregunta": "...", "fuente_esperada": "archivo.md"}]` cubriendo `garantias.md`, `devoluciones.md`, `envios_pagos.md`, `faq.md` y fichas técnicas variadas de `data/docs/`
- [X] T022 [US5] Implementar `evaluar_rag.py` cargando `data/eval_preguntas.json`, invocando `buscar_fuentes(pregunta, k=4)` de `rag.py` y calculando e imprimiendo `Hit@1`, `Hit@3`, `Hit@4` y `MRR` (depende de T006 y T021)
- [X] T023 [US5] Ejecutar `python evaluar_rag.py` contra la colección en `chroma_db/` y verificar cumplimiento de umbrales (`Hit@4 >= 0.85` y `MRR >= 0.70`), ajustando parámetros de ingesta si es necesario

**Checkpoint**: Evaluación cuantitativa reproducible completada con métricas verificadas.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Validación integral final, cumplimiento constitucional, limpieza de documentación y protección estricta de la Fase 1.

- [X] T024 [P] Verificar que todos los módulos nuevos (`ingest.py`, `rag.py`, `agent.py`, `evaluar_rag.py`) tengan docstrings y comentarios explicativos claros en español y cero credenciales en código
- [X] T025 Verificar mediante `git status` y `git diff` que ningún archivo de la Fase 1 (`init_db.py`, `tools_db.py`, `generar_fichas.py`, `tests/test_tools_db.py`, `specs/001-capa-datos-pixelorbe/`) haya sido modificado
- [X] T026 Ejecutar suite completa `venv\Scripts\pytest.exe -v` confirmando 100% en verde (42 tests existentes de Fase 1 + todos los nuevos tests en `tests/test_rag.py` y `tests/test_agent.py`) y validar escenarios de `specs/002-agente-rag-pixai/quickstart.md`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1: T001–T003)**: Sin dependencias; inicia de inmediato.
- **Foundational (Phase 2: T004–T006)**: Depende de Phase 1. **BLOQUEA** el inicio de las historias de usuario (`US1`–`US5`).
  - Orden interno: `T004` (`rag.py` embeddings/ChromaDB) y `T005` (`ingest.py` parser/indexación) pueden avanzar en paralelo tras Setup; `T006` (`buscar_documentos` / `buscar_fuentes`) depende de `T004`.
- **User Story 1 (Phase 3: T007–T010)**: Depende de `T006` (`buscar_documentos` en `rag.py`) y `tools_db.py`.
- **User Story 2 (Phase 4: T011–T013)**: Depende de `US1` (`T008`–`T010` en `agent.py`).
- **User Story 3 (Phase 5: T014–T016)**: Depende de `T004`–`T006`; independiente de `agent.py` (puede desarrollarse en paralelo con `US1`/`US2`).
- **User Story 4 (Phase 6: T017–T019)**: Depende de `US2` (`T012`–`T013` en `agent.py`).
- **User Story 5 (Phase 7: T020–T023)**: `T021` (`data/eval_preguntas.json`) puede escribirse en paralelo tras Setup; `T022` depende de `T006` y `T021`; `T023` depende de `T016` y `T022`.
- **Polish (Phase 8: T024–T026)**: Depende de todas las historias completadas.

### Parallel Opportunities

- **Setup**: `T002` y `T003` en paralelo tras/junto a `T001`.
- **Foundational**: `T004` (`rag.py`) y `T005` (`ingest.py`) trabajan en archivos distintos en paralelo.
- **Cross-Story**: Una vez completada Phase 2:
  - El camino de `agent.py` (`US1` → `US2` → `US4`) puede avanzar en paralelo con el camino de `ingest.py` + evaluación (`US3` y `T021` de `US5`).
- **Within Stories**: Las tareas de pruebas (`T007`, `T011`, `T014`, `T017`, `T020`) pueden redactarse en paralelo respecto a otros archivos o justo antes de la implementación correspondiente.

---

## Parallel Example: Tras Completar Phase 2 (Foundational)

```bash
# Flujo A (Agente en agent.py + tests/test_agent.py):
T007 -> T008 -> T009 -> T010 -> T011 -> T012 -> T013 -> T017 -> T018 -> T019

# Flujo B en paralelo (Ingesta CLI, Dataset y Tests RAG en archivos independientes):
T014 (tests/test_rag.py) + T015 (ingest.py) + T021 (data/eval_preguntas.json)
```

---

## Implementation Strategy

### MVP First (User Story 1 + User Story 2)

1. Completar **Phase 1 (Setup)** y **Phase 2 (Foundational)** (`ingest.py` base + `rag.py` base).
2. Completar **Phase 3 (`US1`)** y **Phase 4 (`US2`)** para contar con el núcleo conversacional completo de **PixAI** (consultas SQLite + RAG, desambiguación, rechazo fuera de catálogo, memoria por `chat_id` con ventana de 16 mensajes y confirmación explícita previa a `registrar_pedido`).
3. Validar con `pytest tests/test_agent.py tests/test_tools_db.py`.

### Incremental Delivery

1. Añadir **Phase 5 (`US3`)**: flags CLI de Colab (`--chunk-size`, `--modo`, `--sin-garantia-ref`), ingesta completa de 52 documentos en `chroma_db/` y `tests/test_rag.py`.
2. Añadir **Phase 6 (`US4`)**: bucle robusto de 5 iteraciones, manejo total de errores, `TOOLS`/`FUNCS` listo para Fase 3 y consola interactiva `/reset` y `/salir`.
3. Añadir **Phase 7 (`US5`)**: `data/eval_preguntas.json` y `evaluar_rag.py` (`Hit@1`, `Hit@3`, `Hit@4`, `MRR`).
4. Cerrar con **Phase 8 (Polish)**: docstrings en español, verificación de intangibilidad Fase 1 y `pytest -v` completo al 100%.

---

## Notes

- Todos los archivos nuevos deben respetar la **Constitución v1.1.0** (incluida la **Enmienda Fase 2**).
- No consumir créditos de API durante `pytest`: todo test de `agent.py` debe usar mocks para `OpenAI().chat.completions.create`.
- Verificar que `tests/test_tools_db.py` (42 tests de Rodrigo) permanezca sin ningún cambio y siga pasando al 100%.
