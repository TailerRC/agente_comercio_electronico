# Research & Technical Decisions: Servicios Externos, Bot de Telegram y Pruebas E2E (Fase 3 - Alisson)

**Feature**: `specs/003-servicios-telegram-e2e` | **Date**: 2026-12-02

## 1. Servicio de Tipo de Cambio (`tools_ext.py` — `tipo_de_cambio`)

- **Decision**: Implementar `tipo_de_cambio(moneda_destino: str = "PEN") -> str` usando `requests.get("https://open.er-api.com/v6/latest/USD", timeout=5)` con caché en memoria por moneda destino (diccionario de módulo con marca temporal y TTL configurable, por ejemplo 3600 segundos).
- **Rationale**:
  - `requests` (`2.34.2` instalado en `.venv`) permite fijar `timeout=5` explícitamente y resulta sencillo de simular con `monkeypatch` o `unittest.mock.patch` en `tests/test_tools_ext.py`.
  - El parámetro con valor por defecto `moneda_destino: str = "PEN"` satisface tanto el requerimiento `tipo_de_cambio(moneda_destino="PEN")` como la Regla 4 de la Constitución (`tipo_de_cambio() -> str` sin argumentos).
  - La caché en memoria reduce latencia y evita llamadas repetitivas a `open.er-api.com` dentro de la misma sesión; al normalizar `moneda_destino.strip().upper()`, entradas como `"pen"` o `" PEN "` comparten la misma clave de caché.
  - Todo error (`requests.RequestException`, `ValueError`, JSON inesperado, moneda inexistente o parámetro vacío) se captura internamente para retornar siempre un `str` en español.
- **Alternatives considered**:
  - Usar `urllib.request` de la librería estándar: descartado porque `requests` ya forma parte de `requirements.txt` y ofrece API más clara para códigos HTTP, JSON y mocks en pruebas.
  - Persistir tasas en SQLite o archivo local: descartado porque la Fase 1 (`tools_db.py`, esquema SQLite) es inmutable y una caché en memoria es suficiente para un servicio referencial.

## 2. Envío de Correos SMTP STARTTLS y Modo Seguro (`tools_ext.py` — `enviar_correo`)

- **Decision**: Implementar `enviar_correo(destinatario: str, asunto: str, cuerpo: str) -> str` con `smtplib.SMTP` + `starttls()` y `email.message.EmailMessage` en UTF-8, leyendo `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_HOST`, `SMTP_PORT` y `ENVIAR_CORREO_REAL` desde variables de entorno (`.env` vía `python-dotenv`).
- **Rationale**:
  - `smtplib` y `email.message.EmailMessage` pertenecen a la librería estándar de Python (`3.14`), soportan `STARTTLS` (puerto estándar `587`), caracteres UTF-8 en español y facilitan el mockeo en `tests/test_tools_ext.py` mediante `monkeypatch.setattr(smtplib, "SMTP", ...)`.
  - Validar formato de correo (`^[^@\s]+@[^@\s]+\.[^@\s]+$`), `asunto` y `cuerpo` no vacíos antes de abrir la conexión evita intentos SMTP innecesarios.
  - Comprobar `ENVIAR_CORREO_REAL == "0"` al inicio (tras validar argumentos) garantiza que en Google Colab y pruebas automatizadas no se realice ninguna conexión SMTP ni envío real, devolviendo un mensaje `str` claro de simulación.
  - Ni los logs ni las excepciones capturadas incluyen `SMTP_PASSWORD` ni el valor de credenciales; únicamente se reporta el tipo de error o un mensaje seguro en español.
- **Alternatives considered**:
  - Usar `SMTP_SSL` en puerto 465 exclusivamente: descartado porque la especificación exige explícitamente `STARTTLS` con `SMTP_HOST` y `SMTP_PORT` configurables desde `.env`.
  - Usar un proveedor HTTP externo (SendGrid/Mailgun): descartado para no introducir dependencias ni nuevas cuentas fuera de `.env` y SMTP estándar.

## 3. Integración Mínima en `agent.py`

- **Decision**: Mantener intacta la lógica central de `responder()`, `_recortar_historial()`, `rag.py` y `tools_db.py`, aplicando únicamente cambios mínimos en `agent.py`:
  1. Importar `tipo_de_cambio` y `enviar_correo` desde `tools_ext.py`.
  2. Registrar sus definiciones JSON en `TOOLS` y sus referencias en `FUNCS`.
  3. Actualizar `construir_system_prompt()` para instruir al agente a: (a) mantener siempre los precios oficiales en `USD` y utilizar `tipo_de_cambio` para indicar el equivalente referencial en `PEN`, y (b) tras un `registrar_pedido` exitoso, enviar automáticamente el correo de confirmación al cliente mediante `enviar_correo` con estado `pendiente_pago` y total en `USD` (aprovechando además que `construir_system_prompt()` ya condiciona `nota_correo` a `if "enviar_correo" not in FUNCS:`).
  4. Como respaldo determinista en el bucle de `responder()` (o helper mínimo auxiliar llamado solo cuando `registrar_pedido` tiene éxito en ese turno y el modelo no haya invocado aún `enviar_correo` al finalizar o en su siguiente paso), asegurar el envío del correo de confirmación con el número de pedido, estado `pendiente_pago` y total en `USD`, sin alterar el flujo de `consultar_stock`, `consultar_precio`, `listar_pedidos` ni `buscar_documentos`.
- **Rationale**:
  - `agent.py` fue diseñado en Fase 2 con `TOOLS`, `FUNCS` y el condicional `if "enviar_correo" not in FUNCS:` precisamente para que Fase 3 conecte las herramientas nuevas con mínima intrusión.
  - Garantizar el envío automático después de `registrar_pedido` exitoso (y nunca cuando el pedido falla) evita depender únicamente de que el modelo recuerde hacer una segunda llamada a tool antes de responder.
- **Compatibilidad observada con pruebas previas**:
  - Se verificó que `tests/test_agent.py::test_estructura_tools_y_funcs_centralizada` compara actualmente `set(nombres_tools) == {"consultar_stock", "consultar_precio", "registrar_pedido", "listar_pedidos", "buscar_documentos"}` con igualdad estricta (`==`) de Fase 2. Conforme a la Constitución (Regla 14 y Enmienda Fase 3), `tests/test_agent.py` permanece inmutable en Fase 3; este hallazgo debe documentarse para coordinación entre integrantes (Jerzy/Alisson) sin modificar pruebas previas durante la Fase 3.
- **Alternatives considered**:
  - Modificar `registrar_pedido` en `tools_db.py` para enviar el correo desde allí: descartado y prohibido por la Constitución (Regla 4 y Enmienda Fase 3: `tools_db.py` es inmutable).

## 4. Bot de Telegram (`bot.py`)

- **Decision**: Implementar `bot.py` usando `python-telegram-bot` (`22.8` instalado, API v20+ asíncrona) con `Application.builder().token(token).build()`, handlers asíncronos para `/start`, `/ayuda`, `/pedidos` y mensajes de texto, ejecución de `agent.responder` vía `asyncio.to_thread`, envío de `ChatAction.TYPING`, partición de respuestas mayores a `4096` caracteres, `RotatingFileHandler` para logs y `application.add_error_handler(...)` global.
- **Rationale**:
  - `agent.responder` realiza llamadas síncronas al cliente `OpenAI`, SQLite y ChromaDB; envolverla con `await asyncio.to_thread(agent.responder, chat_id, texto)` evita bloquear el *event loop* de `python-telegram-bot` cuando hay múltiples chats concurrentes.
  - Dividir respuestas > `4096` caracteres en fragmentos seguros (buscando cortes en `\n` o espacios antes del límite) garantiza entrega completa sin errores `BadRequest: Message is too long` de Telegram.
  - `RotatingFileHandler` (por ejemplo `logs/bot.log` con tamaño máximo acotado y backups, más filtro/formateo que nunca registre tokens ni secretos) combinado con un `error_handler` global cumple la Regla 17 y la Enmienda Fase 3: el bot registra la traza técnica en log y siempre responde al usuario con un mensaje claro.
  - Precargar RAG al iniciar (`agent.precargar_rag()`) reduce latencia en la primera consulta documental desde Telegram.
- **Alternatives considered**:
  - Usar `polling` con `telebot` (`pyTelegramBotAPI`) síncrono: descartado porque `requirements.txt` define `python-telegram-bot` (`22.8`) y la especificación exige `Application.builder()` y `asyncio.to_thread`.

## 5. Estrategia de Pruebas Unitarias y 7 Pruebas End-to-End

- **Decision**:
  - `tests/test_tools_ext.py`: pruebas unitarias 100% offline con `monkeypatch` / `unittest.mock` sobre `requests.get` y `smtplib.SMTP`, además de pruebas unitarias para utilidades de `bot.py` (como partición de mensajes >4096 caracteres, comandos y manejo global de errores con objetos `Update`/`Context` simulados) y verificación de no exposición de secretos en logs.
  - `tests/test_e2e.py`: exactamente **7 pruebas** marcadas con `@pytest.mark.e2e` y protegidas en el propio archivo mediante un mecanismo de omisión por defecto (por ejemplo, una fixture `autouse` o condición `skipif` dentro de `tests/test_e2e.py` que solo habilita la ejecución cuando se pasa `-m e2e` en `pytest` o `RUN_E2E=1` en el entorno), manteniendo intacto `pytest.ini`.
- **Rationale**:
  - Permite que `pytest` normal ejecute todas las pruebas rápidas de Fases 1, 2 y 3 sin red, sin consumir APIs y sin modificar `pytest.ini` (respetando la regla de alcance estricto de archivos modificables de la Enmienda Fase 3).
  - En Google Colab o pipelines E2E, ejecutar `ENVIAR_CORREO_REAL=0 RUN_E2E=1 pytest -m e2e` valida los 7 escenarios integrales sin enviar correos reales.
- **Alternatives considered**:
  - Modificar `pytest.ini` con `addopts = -m "not e2e"`: descartado porque la Enmienda Fase 3 restringe los archivos modificables fuera de `tools_ext.py`, `bot.py`, `tests/test_tools_ext.py`, `tests/test_e2e.py` y cambios mínimos en `agent.py`.
