# Implementation Plan: Servicios Externos, Bot de Telegram y Pruebas E2E (Fase 3 - Alisson)

**Branch**: `alisson` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/003-servicios-telegram-e2e/spec.md`

## Summary

Implementación técnica de la **Fase 3 (Alisson)** sobre la base inmutable de las Fases 1 y 2:
1. **`tools_ext.py`**: Implementación de `tipo_de_cambio(moneda_destino="PEN")` contra `https://open.er-api.com/v6/latest/USD` usando `requests.get(..., timeout=5)` con caché en memoria, y `enviar_correo(destinatario, asunto, cuerpo)` por `smtplib.SMTP` con `STARTTLS` leyendo `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_HOST` y `SMTP_PORT` desde `.env`, validación de correo, soporte de `ENVIAR_CORREO_REAL=0` para Colab/pruebas y retorno estricto `str` sin propagar excepciones ni registrar secretos.
2. **Integración mínima en `agent.py`**: Registro de `tipo_de_cambio` y `enviar_correo` en `TOOLS` y `FUNCS`, ajuste acotado de `construir_system_prompt()` para mostrar referencia en `PEN` manteniendo precios base en `USD`, y disparo automático del correo de confirmación (con estado `pendiente_pago` y total en `USD`) únicamente tras un `registrar_pedido` exitoso, sin modificar las tools base de `tools_db.py` ni `rag.py`.
3. **`bot.py`**: Bot asíncrono con `python-telegram-bot` v20+ (`Application.builder()`), ejecución no bloqueante de `agent.responder` vía `asyncio.to_thread`, comandos `/start`, `/ayuda` y `/pedidos`, indicador `typing`, división de respuestas > `4096` caracteres, logs rotativos (`RotatingFileHandler`) y `error_handler` global para garantizar respuestas claras sin fallos silenciosos.
4. **Pruebas (`tests/test_tools_ext.py`, `tests/test_e2e.py`)**: Pruebas unitarias offline con *mocks* de `requests` y `SMTP`, más 7 pruebas *end-to-end* marcadas con `@pytest.mark.e2e` para quedar excluidas de ejecuciones normales de `pytest` y ejecutables bajo demanda con `ENVIAR_CORREO_REAL=0`.

## Technical Context

**Language/Version**: Python 3.10+ (entorno actual Python 3.14.0 en `.venv`).

**Primary Dependencies**: `requests` (`2.34.2`), `python-telegram-bot` (`22.8`, API v20+ asíncrona), `smtplib` + `email.message` (stdlib), `python-dotenv`, `openai`, `pytest` (`9.2.0`), todas compatibles con `requirements.txt`.

**Storage**:
- Caché en memoria en `tools_ext.py` para tasas de cambio (`dict[str, tuple[float, float]]`).
- Persistencia existente solo vía interfaces públicas: SQLite `data/tienda.db` (mediante `tools_db.py`, inmutable) y ChromaDB `chroma_db/` (mediante `rag.py`, inmutable).
- Archivos de log rotativos en tiempo de ejecución en `logs/` (creados por `bot.py` al ejecutarse).

**Testing**: `pytest` (`pytest.ini` inmutable con `pythonpath = .`, `testpaths = tests`):
- `tests/test_tools_ext.py`: pruebas unitarias con *mocks* (`requests.get`, `smtplib.SMTP`, `Update`/`Context` simulados).
- `tests/test_e2e.py`: 7 pruebas E2E marcadas con `@pytest.mark.e2e` y omitidas por defecto en `pytest` normal salvo ejecución explícita (`-m e2e` / `RUN_E2E=1`), usando `ENVIAR_CORREO_REAL=0` en pruebas/Colab.

**Target Platform**: Multiplataforma (Windows local para desarrollo/bot y Linux/Google Colab para pruebas automatizadas con `ENVIAR_CORREO_REAL=0`).

**Project Type**: Módulo de herramientas externas (`tools_ext.py`), bot conversacional Telegram (`bot.py`), integración mínima en agente (`agent.py`) y suite de pruebas de Fase 3.

**Performance Goals**:
- Timeout máximo de `5` segundos por petición HTTP en `tipo_de_cambio` y reutilización inmediata en memoria vía caché.
- Bucle asíncrono de Telegram no bloqueado gracias a `asyncio.to_thread(agent.responder, ...)`.
- Entrega completa de mensajes largos mediante partición determinista en fragmentos `<= 4096` caracteres.

**Constraints**:
- Inmutabilidad estricta de `tools_db.py`, `rag.py`, `ingest.py`, `evaluar_rag.py`, `init_db.py`, `generar_fichas.py` y pruebas previas (`tests/test_tools_db.py`, `tests/test_rag.py`, `tests/test_agent.py`).
- Alcance acotado de archivos en Fase 3: únicamente `tools_ext.py`, `bot.py`, `tests/test_tools_ext.py`, `tests/test_e2e.py` y cambios mínimos estrictamente necesarios en `agent.py`.
- Cero exposición de credenciales (`LLM_API_KEY`, `TELEGRAM_TOKEN`, `SMTP_PASSWORD`) en código, logs, prompts o salidas.
- Código, comentarios y docstrings íntegramente en español.

**Scale/Scope**: 2 herramientas nuevas en `tools_ext.py`, 1 interfaz Telegram con 3 comandos + texto libre + error handler en `bot.py`, integración mínima en `agent.py`, suite unitaria con mocks en `tests/test_tools_ext.py` y 7 escenarios en `tests/test_e2e.py`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio / Regla | Estado | Justificación / Cumplimiento |
|-------------------|--------|------------------------------|
| **I. Seguridad Absoluta y Secretos (Reglas 1-3)** | **PASS** | `TELEGRAM_TOKEN`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_HOST`, `SMTP_PORT` y `LLM_API_KEY` se leen exclusivamente desde `.env`. Los logs rotativos y mensajes de error sanitizan salidas para nunca registrar claves. |
| **II. Contratos e Interfaces Robustas (Reglas 4-7)** | **PASS** | `tipo_de_cambio(moneda_destino: str = "PEN") -> str` es compatible con `tipo_de_cambio() -> str`; `enviar_correo(destinatario: str, asunto: str, cuerpo: str) -> str` cumple la firma exacta. Ambas devuelven siempre `str` sin propagar excepciones y mantienen `USD` como moneda base oficial. |
| **III. Comportamiento Fidedigno y Anclaje (Reglas 8-11)** | **PASS** | El agente mantiene respuestas en español amable, precios oficiales en `USD` con referencia `PEN` y confirmación explícita previa a `registrar_pedido` antes del correo automático. |
| **IV. Calidad, Relevos y Observabilidad (Reglas 12-17)** | **PASS** | `bot.py` registra errores en log rotativo y siempre responde al usuario (`error_handler` global). `tools_db.py`, `rag.py`, `ingest.py` y pruebas previas permanecen inmutables. *(Nota documentada en [research.md](research.md): `tests/test_agent.py::test_estructura_tools_y_funcs_centralizada` compara igualdad exacta de las 5 tools de Fase 2, lo cual se reportará sin modificar pruebas ajenas).* |
| **V. Código Limpio e Idioma (Reglas 18-20)** | **PASS** | Todo el código, comentarios y docstrings nuevos se redactan en español con responsabilidades claras. |
| **Enmienda Fase 3 - Alisson (Reglas 1-7)** | **PASS** | Cumple resiliencia total del bot, secretos solo en `.env`, tools retornando `str` sin excepciones, alcance estricto (`tools_ext.py`, `bot.py`, `tests/test_tools_ext.py`, `tests/test_e2e.py`, cambios mínimos en `agent.py`), inmutabilidad de las 4 tools base, `USD` base / `PEN` referencial y español obligatorio. |

*Re-check post-design (Fase 1)*: Los modelos en [data-model.md](data-model.md), contratos en [contracts/](contracts/) y guía de verificación en [quickstart.md](quickstart.md) mantienen conformidad total con la Constitución v1.2.0 sin violaciones ni excepciones de arquitectura.

## Project Structure

### Documentation (this feature)

```text
specs/003-servicios-telegram-e2e/
├── plan.md              # Este plan de implementación
├── research.md          # Decisiones técnicas y análisis de compatibilidad (Fase 0)
├── data-model.md        # Entidades de caché, correo, Telegram y escenarios E2E (Fase 1)
├── quickstart.md        # Guía de validación unitaria, E2E y Telegram (Fase 1)
├── contracts/
│   ├── tools_ext.md     # Contratos de tipo_de_cambio y enviar_correo (Fase 1)
│   └── bot_and_agent.md # Contratos de bot.py e integración mínima en agent.py (Fase 1)
└── tasks.md             # Lista de tareas (/speckit-tasks, siguiente comando)
```

### Source Code (repository root)

```text
agente_comercio_electronico/
├── tools_ext.py               # [Fase 3 - MODIFICAR] tipo_de_cambio() y enviar_correo()
├── bot.py                     # [Fase 3 - MODIFICAR] Bot Telegram v20+, comandos, typing, split 4096, logs rotativos, error handler
├── agent.py                   # [Fase 3 - CAMBIOS MÍNIMOS] Registrar TOOLS/FUNCS, prompt USD/PEN y correo tras pedido exitoso
├── tests/
│   ├── test_tools_ext.py      # [Fase 3 - CREAR] Pruebas unitarias con mocks (requests/SMTP) y bot
│   ├── test_e2e.py            # [Fase 3 - MODIFICAR] 7 pruebas E2E marcadas (@pytest.mark.e2e) excluidas por defecto
│   ├── test_tools_db.py       # [Fase 1 - INMUTABLE]
│   ├── test_rag.py            # [Fase 2 - INMUTABLE]
│   └── test_agent.py          # [Fase 2 - INMUTABLE]
├── tools_db.py                # [Fase 1 - INMUTABLE]
├── rag.py                     # [Fase 2 - INMUTABLE]
├── ingest.py                  # [Fase 2 - INMUTABLE]
└── evaluar_rag.py             # [Fase 2 - INMUTABLE]
```

**Structure Decision**: Se preserva la estructura plana en la raíz del proyecto configurada en `pytest.ini` (`pythonpath = .`, `testpaths = tests`), limitando los cambios de código en implementación estrictamente a los 5 archivos permitidos por la Enmienda Fase 3 (`tools_ext.py`, `bot.py`, `tests/test_tools_ext.py`, `tests/test_e2e.py` y ajustes mínimos en `agent.py`).

## Complexity Tracking

No existen violaciones constitucionales que requieran justificación de complejidad adicional.
