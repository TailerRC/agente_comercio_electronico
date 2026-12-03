---
description: "Lista de tareas ordenada para la Fase 3 (Alisson): Servicios Externos, Bot de Telegram y Pruebas E2E"
---

# Tasks: Servicios Externos, Bot de Telegram y Pruebas E2E (Fase 3 - Alisson)

**Input**: Design documents from `specs/003-servicios-telegram-e2e/` (`spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/tools_ext.md`, `contracts/bot_and_agent.md`, `quickstart.md`)

**Prerequisites**: `plan.md` (required), `spec.md` (required), `research.md`, `data-model.md`, `contracts/`

**Tests**: Se sigue el flujo TDD solicitado: primero se crean las pruebas unitarias con *mocks* en `tests/test_tools_ext.py` antes de implementar `tools_ext.py`, y posteriormente las 7 pruebas *end-to-end* marcadas en `tests/test_e2e.py` para quedar excluidas de una ejecución normal de `pytest`.

**Organization**: Tareas ordenadas estrictamente según la secuencia definida para la Fase 3 (1. `tests/test_tools_ext.py` → 2. `tools_ext.py` → 3. integración mínima en `agent.py` → 4. `bot.py` → 5. `tests/test_e2e.py` → 6. evidencia en Telegram, Colab sección 3, `README.md` y ensayo final), manteniendo trazabilidad por historia de usuario (`[US1]`–`[US4]`).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Puede ejecutarse en paralelo (archivos diferentes, sin dependencias sobre tareas incompletas).
- **[Story]**: Historia de usuario a la que pertenece (`[US1]`, `[US2]`, `[US3]`, `[US4]`); las fases Setup y Final/Evidencia no llevan etiqueta `[USx]`.
- Cada tarea incluye ruta exacta de archivo, punto de verificación o commit sugerido.

## Regla de Inmutabilidad (Fases 1 y 2 Protegidas)

> **OBLIGATORIO**: Durante toda la implementación de la Fase 3 permanecen **estrictamente inmutables** (cero ediciones):
> - `tools_db.py` (incluyendo sus cuatro tools base: `consultar_stock`, `consultar_precio`, `registrar_pedido`, `listar_pedidos`)
> - `rag.py`, `ingest.py`, `evaluar_rag.py`, `init_db.py`, `generar_fichas.py`
> - Pruebas previas: `tests/test_tools_db.py`, `tests/test_rag.py`, `tests/test_agent.py` (y `pytest.ini`)

---

## Phase 1: Setup y Línea Base de Inmutabilidad

**Purpose**: Verificar entorno, variables necesarias y línea base intacta de Fases 1 y 2 antes de escribir pruebas o código de Fase 3.

- [ ] T001 Verificar dependencias instaladas (`requests`, `python-telegram-bot`, `python-dotenv`, `openai`, `pytest`) respecto a `requirements.txt` y confirmar que `pytest.ini` (`pythonpath = .`, `testpaths = tests`) permanece intacto (commit sugerido: `chore: verify Fase 3 runtime dependencies without altering baseline`)
- [ ] T002 [P] Verificar línea base de archivos inmutables (`tools_db.py`, `rag.py`, `ingest.py`, `tests/test_tools_db.py`, `tests/test_rag.py`, `tests/test_agent.py`) ejecutando `pytest tests/test_tools_db.py tests/test_rag.py -q` y confirmando existencia de `.env` fuera de Git en `.gitignore` (commit sugerido: `chore: verify baseline tests and gitignore secrets exclusion`)

**Checkpoint**: Entorno validado y línea base de Fases 1 y 2 confirmada en verde e intacta.

---

## Phase 2: Paso 1 — Pruebas Unitarias con Mocks en `tests/test_tools_ext.py` (Antes de Implementar)

**Goal**: Definir de forma anticipada (TDD) la cobertura unitaria completa con *mocks* de `requests` y `smtplib.SMTP` para validar contratos, manejo de errores sin excepciones, caché y no exposición de secretos antes de implementar `tools_ext.py`.

**Independent Test**: Al ejecutar `pytest tests/test_tools_ext.py`, todas las pruebas deben existir, recolectarse correctamente y fallar inicialmente (fase Red) porque `tools_ext.py` aún no implementa `tipo_de_cambio` ni `enviar_correo`.

### Tests for User Stories 1 & 2 (TDD — Red First)

- [ ] T003 [US1] Crear pruebas unitarias con *mocks* de `requests.get` en `tests/test_tools_ext.py` validando `tipo_de_cambio()` sin argumentos y `tipo_de_cambio(moneda_destino="PEN")`, `timeout=5`, normalización de moneda (`" pen "`), reutilización de caché en memoria dentro del TTL, moneda inexistente, `Timeout`/error HTTP/JSON malformado y retorno estricto `str` sin propagar excepciones (commit sugerido: `test: add mocked unit tests for tipo_de_cambio and cache in tests/test_tools_ext.py`)
- [ ] T004 [P] [US2] Añadir pruebas unitarias con *mocks* de `smtplib.SMTP` en `tests/test_tools_ext.py` validando `enviar_correo(destinatario, asunto, cuerpo)` con `STARTTLS`, lectura de `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_HOST` y `SMTP_PORT` desde `.env`, validación regex de correo (`^[^@\s]+@[^@\s]+\.[^@\s]+$`), bloqueo de envío real con `ENVIAR_CORREO_REAL=0`, captura de errores SMTP retornando `str` y verificación con `caplog` de que `SMTP_PASSWORD` nunca aparece en logs ni salidas (commit sugerido: `test: add mocked SMTP STARTTLS and ENVIAR_CORREO_REAL tests in tests/test_tools_ext.py`)
- [ ] T005 [US1] Ejecutar `pytest tests/test_tools_ext.py -v` como punto de verificación TDD (confirmar que las pruebas se recolectan y fallan antes de implementar `tools_ext.py`) (commit sugerido: `test: verify TDD red state for tools_ext suite`)

**Checkpoint**: Suite `tests/test_tools_ext.py` creada y verificada en estado Red previa a la implementación.

---

## Phase 3: Paso 2 — Implementación de `tools_ext.py` (`tipo_de_cambio` y `enviar_correo`) 🎯 MVP

**Goal**: Implementar en `tools_ext.py` las dos herramientas externas resilientes en español cumpliendo los contratos de `specs/003-servicios-telegram-e2e/contracts/tools_ext.md` y haciendo pasar en verde `tests/test_tools_ext.py`.

**Independent Test**: Ejecutar `pytest tests/test_tools_ext.py -v` sin conexión a internet ni servidor SMTP real; el 100% de las pruebas unitarias de `tipo_de_cambio` y `enviar_correo` debe pasar.

### Implementation for User Stories 1 & 2

- [ ] T006 [US1] Implementar `tipo_de_cambio(moneda_destino: str = "PEN") -> str` en `tools_ext.py` consultando `https://open.er-api.com/v6/latest/USD` vía `requests.get(..., timeout=5)`, normalizando código de divisa, gestionando caché en memoria `_CACHE_TASA` con TTL (`CACHE_TTL_SEGUNDOS = 3600`), redactando código/docstrings/comentarios en español y capturando toda excepción para retornar siempre `str` (commit sugerido: `feat: implement tipo_de_cambio with 5s timeout and memory cache in tools_ext.py`)
- [ ] T007 [US2] Implementar `enviar_correo(destinatario: str, asunto: str, cuerpo: str) -> str` en `tools_ext.py` con `smtplib.SMTP` y `STARTTLS`, leyendo `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_HOST` y `SMTP_PORT` desde `.env`, validando correo con `^[^@\s]+@[^@\s]+\.[^@\s]+$` y campos no vacíos, respetando `ENVIAR_CORREO_REAL=0` sin abrir conexión real, protegiendo logs contra fuga de `SMTP_PASSWORD`, con docstrings/comentarios en español y retorno `str` sin excepciones (commit sugerido: `feat: implement enviar_correo with STARTTLS and ENVIAR_CORREO_REAL=0 in tools_ext.py`)
- [ ] T008 [US2] Ejecutar `pytest tests/test_tools_ext.py -v` como punto de verificación Green (100% en verde) y confirmar con `git diff --name-only` que `tools_db.py`, `rag.py`, `ingest.py` y pruebas anteriores siguen inmutables (commit sugerido: `test: verify tools_ext unit tests pass with mocks`)

**Checkpoint**: `tools_ext.py` completo, documentado en español y validado al 100% con mocks sin tocar archivos de Fases 1 y 2.

---

## Phase 4: Paso 3 — Integración Mínima en `agent.py` (USD/PEN Referencial y Correo tras Pedido Exitoso)

**Goal**: Conectar `tipo_de_cambio` y `enviar_correo` en `agent.py` con cambios mínimos estrictamente necesarios, manteniendo precios oficiales en `USD` con referencia en `PEN` y disparando el correo automático únicamente después de un `registrar_pedido` exitoso, sin modificar `tools_db.py` ni `rag.py`.

**Independent Test**: Verificar mediante mocks en `tests/test_tools_ext.py` que `agent.TOOLS` y `agent.FUNCS` incluyen ambas tools, que los precios se presentan en `USD` con referencia en `PEN`, que un `registrar_pedido` exitoso dispara `enviar_correo` con estado `pendiente_pago` y total en `USD`, y que un pedido fallido no dispara correo.

### Implementation for User Stories 1 & 2

- [ ] T009 [US1] Importar `tipo_de_cambio` y `enviar_correo` desde `tools_ext` y registrar sus esquemas JSON y funciones en `TOOLS` y `FUNCS` dentro de `agent.py` sin alterar `consultar_stock`, `consultar_precio`, `registrar_pedido` ni `listar_pedidos` de `tools_db.py` (commit sugerido: `feat: register tipo_de_cambio and enviar_correo in agent.TOOLS and agent.FUNCS`)
- [ ] T010 [US1] Actualizar mínimamente `construir_system_prompt()` en `agent.py` para instruir el uso de `tipo_de_cambio` mostrando precios base oficiales en `USD` con equivalente referencial en `PEN`, y detallar la confirmación por correo tras `registrar_pedido` con estado `pendiente_pago` y total en `USD` (commit sugerido: `feat: update system prompt for USD-PEN reference and email confirmation in agent.py`)
- [ ] T011 [US2] Añadir lógica mínima en `responder()` dentro de `agent.py` para garantizar el disparo automático de `enviar_correo` únicamente después de un `registrar_pedido` exitoso en el turno (incluyendo ID de pedido, producto, cantidad, estado `pendiente_pago` y total en `USD`), evitando envío si el pedido falla y manejando sin fallos el caso en que `enviar_correo` retorne error (commit sugerido: `feat: trigger automatic confirmation email after successful registrar_pedido in agent.py`)
- [ ] T012 [US2] Añadir pruebas unitarias con mocks de LLM/SMTP en `tests/test_tools_ext.py` para validar en `agent.py` la conversión referencial USD a PEN, el envío automático tras `registrar_pedido` exitoso (`pendiente_pago` + total `USD`), la ausencia de correo cuando el pedido falla, y ejecutar `pytest tests/test_tools_db.py tests/test_rag.py tests/test_tools_ext.py -v` (commit sugerido: `test: verify minimal agent integration for USD-PEN and post-order email`)

**Checkpoint**: Integración mínima en `agent.py` operativa y validada; `tools_db.py`, `rag.py`, `ingest.py` y pruebas anteriores intactos. *(Nota: `tests/test_agent.py::test_estructura_tools_y_funcs_centralizada` mantiene la aserción de igualdad exacta de Fase 2 y permanece inmutable en Fase 3).*

---

## Phase 5: Paso 4 — Bot de Telegram en `bot.py` (`[US3]`)

**Goal**: Implementar el bot asíncrono de Telegram en `bot.py` con `python-telegram-bot` v20+ (`Application.builder()`), ejecución en hilo separado vía `asyncio.to_thread`, comandos `/start`, `/ayuda` y `/pedidos`, indicador `typing`, división de respuestas > `4096` caracteres, logs rotativos y manejo global de errores sin exponer secretos.

**Independent Test**: Ejecutar pruebas unitarias con objetos `Update`/`Context` simulados en `tests/test_tools_ext.py` comprobando `/start` (reinicio de historial), `/ayuda`, `/pedidos`, invocación mediante `asyncio.to_thread`, `ChatAction.TYPING`, partición de textos > 4096 caracteres, escritura en log rotativo sin `TELEGRAM_TOKEN`/`SMTP_PASSWORD` y respuesta clara ante excepciones.

### Tests for User Story 3

- [ ] T013 [P] [US3] Añadir pruebas unitarias con mocks en `tests/test_tools_ext.py` para `bot.py` cubriendo `dividir_mensaje` (> 4096 caracteres), handlers `/start`, `/ayuda`, `/pedidos`, envío de `ChatAction.TYPING`, ejecución de `agent.responder` vía `asyncio.to_thread`, logs rotativos sin credenciales y `error_handler` global respondiendo mensaje claro sin fallos silenciosos (commit sugerido: `test: add mocked Telegram bot handler and chunking tests in tests/test_tools_ext.py`)

### Implementation for User Story 3

- [ ] T014 [US3] Implementar configuración de logging rotativo (`RotatingFileHandler` en `logs/bot.log`), carga de `TELEGRAM_TOKEN` desde `.env` (sin exponerlo en logs/errores), precarga `agent.precargar_rag()` y función `dividir_mensaje(texto: str, limite: int = 4096) -> list[str]` en español en `bot.py` (commit sugerido: `feat: setup rotating logs, token validation and 4096-char splitter in bot.py`)
- [ ] T015 [US3] Implementar handlers asíncronos `/start` (reinicio vía `agent.limpiar_historial`), `/ayuda`, `/pedidos` y mensajes de texto con `ChatAction.TYPING`, `await asyncio.to_thread(agent.responder, ...)` y envío fragmentado <= 4096 caracteres en `bot.py` (commit sugerido: `feat: implement Telegram commands and non-blocking agent dispatch in bot.py`)
- [ ] T016 [US3] Implementar `error_handler` global y constructor/arranque con `Application.builder().token(...).build()` en `bot.py`, registrando toda excepción no controlada en logs rotativos sin secretos y respondiendo siempre al chat con un mensaje claro y amable en español, y ejecutar `pytest tests/test_tools_ext.py -v` como punto de verificación (commit sugerido: `feat: add global error handler and Application.builder bootstrap in bot.py`)

**Checkpoint**: `bot.py` implementado en español, no bloqueante, resiliente y verificado al 100% mediante mocks en `tests/test_tools_ext.py`.

---

## Phase 6: Paso 5 — 7 Pruebas End-to-End Marcadas en `tests/test_e2e.py` (`[US4]`)

**Goal**: Implementar exactamente 7 pruebas *end-to-end* en `tests/test_e2e.py` marcadas con `@pytest.mark.e2e` y configuradas para quedar excluidas automáticamente de `pytest` normal (sin modificar `pytest.ini`), ejecutables explícitamente con `ENVIAR_CORREO_REAL=0`.

**Independent Test**: Verificar que `pytest -v` omite automáticamente los 7 casos de `tests/test_e2e.py` manteniendo en verde la suite normal, y que `ENVIAR_CORREO_REAL=0 RUN_E2E=1 pytest -m e2e -v` ejecuta y aprueba los 7 escenarios E2E sin enviar correos reales.

### Implementation & Verification for User Story 4

- [ ] T017 [US4] Configurar en `tests/test_e2e.py` el marcador `@pytest.mark.e2e` y la guarda automática de exclusión en `pytest` normal (activándose solo ante `-m e2e` o `RUN_E2E=1`) sin modificar `pytest.ini`, junto con entorno seguro `ENVIAR_CORREO_REAL=0` y base de datos/mocks controlados (commit sugerido: `test: configure e2e pytest marker and default exclusion in tests/test_e2e.py`)
- [ ] T018 [US4] Implementar los 7 escenarios *end-to-end* en `tests/test_e2e.py` (1. precio `USD` + `PEN` referencial; 2. consulta RAG con `[Fuente: ...]`; 3. desambiguación ante producto ambiguo; 4. bloqueo ante producto agotado/cantidad inválida; 5. compra con confirmación explícita + registro BD + correo `pendiente_pago` y total `USD` bajo `ENVIAR_CORREO_REAL=0`; 6. historial `/pedidos` con hora Perú `UTC-5`; 7. resiliencia de `bot.py` ante `/start`, `/ayuda`, >4096 caracteres y error controlado) (commit sugerido: `test: implement 7 end-to-end scenarios in tests/test_e2e.py`)
- [ ] T019 [US4] Punto de verificación dual de suite: ejecutar `pytest tests/test_tools_db.py tests/test_rag.py tests/test_tools_ext.py tests/test_e2e.py -v` comprobando que los 7 tests E2E se omiten en corrida normal, y luego ejecutar `ENVIAR_CORREO_REAL=0 RUN_E2E=1 pytest -m e2e -v` verificando los 7 casos E2E en verde sin correos reales (commit sugerido: `test: verify default pytest skips e2e and explicit -m e2e passes`)

**Checkpoint**: 7 pruebas E2E operativas bajo demanda con `ENVIAR_CORREO_REAL=0` y excluidas automáticamente del `pytest` estándar.

---

## Phase 7: Paso 6 — Evidencia en Telegram, Colab Sección 3, README y Ensayo Final

**Purpose**: Completar la evidencia operativa en Telegram y Google Colab (sección 3 con `ENVIAR_CORREO_REAL=0`), actualizar `README.md`, validar inmutabilidad estricta de archivos protegidos y realizar el ensayo final de extremo a extremo.

- [ ] T020 Auditar inmutabilidad con `git status` / `git diff` verificando que `tools_db.py`, `rag.py`, `ingest.py`, `evaluar_rag.py`, `init_db.py`, `generar_fichas.py`, `tests/test_tools_db.py`, `tests/test_rag.py`, `tests/test_agent.py` y `pytest.ini` permanecen sin cambios, y confirmar que `.env` y `logs/` no contienen secretos versionados en Git (commit sugerido: `chore: audit Fase 1 and Fase 2 file immutability and secret hygiene`)
- [ ] T021 [P] Ejecutar sesión real de validación en Telegram (`python bot.py`) y recopilar evidencia (capturas/registro sin exponer `TELEGRAM_TOKEN`, `SMTP_PASSWORD` ni `LLM_API_KEY`) probando `/start`, `/ayuda`, consulta USD/PEN, flujo de pedido con confirmación explícita y correo, `/pedidos` y verificación de log rotativo en `logs/bot.log` (commit sugerido: `docs: verify Telegram bot live flow and capture sanitized evidence`)
- [ ] T022 [P] Validar ejecución de Colab Sección 3 configurando `ENVIAR_CORREO_REAL=0`, ejecutando las pruebas unitarias y las 7 pruebas E2E (`ENVIAR_CORREO_REAL=0 RUN_E2E=1 pytest -m e2e -v`) y confirmando cero envíos SMTP reales durante las pruebas en Colab (commit sugerido: `docs: validate Colab section 3 execution with ENVIAR_CORREO_REAL=0`)
- [ ] T023 Actualizar `README.md` documentando la Fase 3 (Alisson): variables `.env` (`TELEGRAM_TOKEN`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `ENVIAR_CORREO_REAL`), arranque de `bot.py`, comandos de Telegram, ejecución de `pytest` normal vs. `pytest -m e2e` y uso de `ENVIAR_CORREO_REAL=0` en Google Colab (commit sugerido: `docs: document Fase 3 bot, SMTP config, E2E and Colab ENVIAR_CORREO_REAL=0 in README.md`)
- [ ] T024 Realizar ensayo final completo de extremo a extremo siguiendo `specs/003-servicios-telegram-e2e/quickstart.md` (pruebas automatizadas, revisión de checklist constitucional v1.2.0 y demostración completa del flujo comercial en español) (commit sugerido: `chore: complete Fase 3 final rehearsal and quickstart validation`)

**Checkpoint**: Fase 3 lista para revisión final e integración hacia `main`.

---

## Dependencies & Execution Order

### Phase Dependencies

1. **Phase 1 (Setup y Línea Base)**: Sin dependencias; debe ejecutarse primero.
2. **Phase 2 (Paso 1 — `tests/test_tools_ext.py`)**: Depende de Phase 1 (TDD Red antes de implementar `tools_ext.py`).
3. **Phase 3 (Paso 2 — `tools_ext.py`)**: Depende de Phase 2 (`T003`–`T005`).
4. **Phase 4 (Paso 3 — Integración mínima en `agent.py`)**: Depende de Phase 3 (`tools_ext.py` operativo).
5. **Phase 5 (Paso 4 — `bot.py`)**: Depende de Phase 4 (`agent.py` integrado con ambas tools); dentro de esta fase, `T013` (pruebas unitarias de `bot.py` con mocks) puede prepararse en paralelo antes de finalizar `T016`.
6. **Phase 6 (Paso 5 — `tests/test_e2e.py`)**: Depende de Phases 3, 4 y 5 (`tools_ext.py`, `agent.py` y `bot.py` completos).
7. **Phase 7 (Paso 6 — Evidencia, Colab, `README.md` y Ensayo Final)**: Depende de Phase 6 completada en verde.

### User Story Coverage Map

- **User Story 1 (`US1` — Tipo de cambio USD/PEN referencial)**: `T003`, `T005`, `T006`, `T009`, `T010`
- **User Story 2 (`US2` — Correo SMTP STARTTLS, `ENVIAR_CORREO_REAL=0` y confirmación tras pedido)**: `T004`, `T007`, `T008`, `T011`, `T012`
- **User Story 3 (`US3` — Bot de Telegram resiliente)**: `T013`, `T014`, `T015`, `T016`
- **User Story 4 (`US4` — 7 pruebas E2E aisladas)**: `T017`, `T018`, `T019`
- **Setup & Evidencia / Cierre (sin etiqueta de historia)**: `T001`, `T002`, `T020`–`T024`

---

## Parallel Opportunities

- **En Phase 1**: `T002` puede correr en paralelo con la revisión de dependencias `T001`.
- **En Phase 2**: `T003` (`tipo_de_cambio`) y `T004` (`enviar_correo`) pueden redactarse en paralelo dentro de `tests/test_tools_ext.py` antes de verificar el estado Red en `T005`.
- **En Phase 5**: `T013` (mocks de Telegram en `tests/test_tools_ext.py`) puede avanzarse en paralelo con `T014` (`bot.py` base/logging/splitter).
- **En Phase 7**: `T021` (evidencia Telegram) y `T022` (validación Colab sección 3 con `ENVIAR_CORREO_REAL=0`) pueden ejecutarse en paralelo una vez auditada la inmutabilidad en `T020`.

### Parallel Example: Phase 2 (Paso 1 — Mocks previos)

```text
T003 [US1] Mocks de requests.get (timeout=5, caché, errores) en tests/test_tools_ext.py
T004 [P] [US2] Mocks de smtplib.SMTP (STARTTLS, ENVIAR_CORREO_REAL=0, sin secretos en logs) en tests/test_tools_ext.py
```

---

## Implementation Strategy

### MVP First (Pasos 1 a 3)

1. Completar Phase 1 (Setup + verificación de archivos inmutables).
2. Completar Phase 2 (`tests/test_tools_ext.py` con mocks en Red).
3. Completar Phase 3 (`tools_ext.py` en Green).
4. Completar Phase 4 (integración mínima en `agent.py`).
5. **STOP y VALIDAR**: El agente en consola ya convierte USD/PEN referencialmente y envía confirmación por correo tras un pedido exitoso (o simula con `ENVIAR_CORREO_REAL=0`).

### Incremental Delivery (Pasos 4 a 6)

1. Completar Phase 5 (`bot.py` asíncrono, `/start`, `/ayuda`, `/pedidos`, >4096 chars, logs rotativos y error handler).
2. Completar Phase 6 (`tests/test_e2e.py` con los 7 escenarios marcados `@pytest.mark.e2e`, excluidos de `pytest` normal).
3. Completar Phase 7 (evidencia en Telegram, Colab sección 3 con `ENVIAR_CORREO_REAL=0`, `README.md` y ensayo final).
