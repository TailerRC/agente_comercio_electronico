# Quickstart & Verification Guide: Servicios Externos, Bot de Telegram y Pruebas E2E (Fase 3 - Alisson)

**Feature**: `specs/003-servicios-telegram-e2e` | **Date**: 2026-12-02

Guía de verificación reproducible para la Fase 3 una vez implementada en los archivos permitidos (`tools_ext.py`, `bot.py`, cambios mínimos en `agent.py`, `tests/test_tools_ext.py` y `tests/test_e2e.py`), sin alterar `tools_db.py`, `rag.py`, `ingest.py` ni pruebas previas.

---

## 1. Prerrequisitos y Variables de Entorno

1. Entorno virtual `.venv` con las dependencias de `requirements.txt` instaladas (`requests`, `python-telegram-bot`, `openai`, `chromadb`, `sentence-transformers`, `python-dotenv`, `pytest`).
2. Archivo `.env` local configurado (nunca subido a Git) con:
   - Variables existentes de Fases 1 y 2 (`NOMBRE_TIENDA`, `NOMBRE_AGENTE`, `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`).
   - Bot de Telegram: `TELEGRAM_TOKEN`.
   - Correo SMTP STARTTLS: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`.
   - Control de envío seguro en pruebas/Colab: `ENVIAR_CORREO_REAL=0` (en producción `1`).
3. Base de datos e índice vectorial inicializados (`data/tienda.db` y `chroma_db/`).

---

## 2. Verificación Rápida de Pruebas Unitarias (Sin Red ni Envío Real)

Ejecutar la suite estándar de `pytest`:

```bash
pytest -v
```

**Resultado esperado**:
- Pasan al 100% las pruebas unitarias de `tests/test_tools_ext.py` usando *mocks* para `requests.get` (timeout de 5s, caché en memoria, fallos de red/moneda) y `smtplib.SMTP` (`STARTTLS`, validación de email, `ENVIAR_CORREO_REAL=0`, cero secretos en logs), así como las pruebas unitarias de `bot.py` (comandos, división >4096 caracteres, `asyncio.to_thread`, logs rotativos y error handler).
- Las **7 pruebas E2E** de `tests/test_e2e.py` quedan omitidas automáticamente en `pytest` normal.

---

## 3. Ejecución Explícita de las 7 Pruebas End-to-End (Colab / Local)

En Google Colab o entorno de validación integral con correos desactivados:

```bash
# PowerShell (Windows)
$env:ENVIAR_CORREO_REAL="0"; $env:RUN_E2E="1"; pytest -m e2e -v

# Bash / Google Colab (Linux)
ENVIAR_CORREO_REAL=0 RUN_E2E=1 pytest -m e2e -v
```

**Resultado esperado**:
- Se ejecutan exactamente los **7 escenarios E2E** de `tests/test_e2e.py` validando consultas USD/PEN, RAG, desambiguación, control de stock, compra con confirmación explícita y correo simulado (`pendiente_pago` + total `USD`), `/pedidos` con hora Perú (`UTC-5`) y resiliencia del bot de Telegram, sin enviar ningún correo real.

---

## 4. Validación Manual del Bot de Telegram (`bot.py`)

```bash
python bot.py
```

Escenarios manuales en Telegram:
1. Enviar `/start` y verificar bienvenida de PixAI + reinicio limpio de sesión.
2. Enviar `/ayuda` y verificar listado de capacidades y comandos.
3. Preguntar precio y equivalencia en soles de un producto: verificar indicador *"escribiendo"*, monto oficial en `USD` y referencia en `PEN` (ver [contracts/tools_ext.md](contracts/tools_ext.md)).
4. Confirmar una compra con nombre, correo y cantidad: verificar que tras `registrar_pedido` exitoso se envía el correo de confirmación con estado `pendiente_pago` y total en `USD` (o simulación si `ENVIAR_CORREO_REAL=0`).
5. Enviar `/pedidos <correo>` y verificar historial en hora de Perú (`UTC-5`).
6. Revisar el archivo de log rotativo en `logs/` confirmando registro de eventos/errores sin presencia de `TELEGRAM_TOKEN`, `SMTP_PASSWORD` ni `LLM_API_KEY` (ver [contracts/bot_and_agent.md](contracts/bot_and_agent.md)).
