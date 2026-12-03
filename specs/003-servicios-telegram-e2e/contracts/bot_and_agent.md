# Interface Contracts: Integración Mínima en `agent.py` y Bot de Telegram (`bot.py`)

**Feature**: `specs/003-servicios-telegram-e2e` | **Date**: 2026-12-02

## 1. Cambios Mínimos en `agent.py`

### Inmutabilidad y Alcance
- **Prohibido modificar**: `tools_db.py`, `rag.py`, `ingest.py`, `evaluar_rag.py`, `init_db.py`, `generar_fichas.py` y pruebas previas (`tests/test_tools_db.py`, `tests/test_rag.py`, `tests/test_agent.py`).
- **Contrato público intacto**: `responder(chat_id: str | int, mensaje_usuario: str) -> str`, `limpiar_historial(chat_id: str | int) -> None`, `precargar_rag() -> bool`.

### Registro en `TOOLS` y `FUNCS`
- Importar `tipo_de_cambio` y `enviar_correo` desde `tools_ext`.
- Añadir a `TOOLS` y `FUNCS`:
  1. `tipo_de_cambio(moneda_destino: str = "PEN") -> str`
  2. `enviar_correo(destinatario: str, asunto: str, cuerpo: str) -> str`

### Comportamiento en `construir_system_prompt()` y `responder()`
1. **Conversión referencial USD -> PEN**:
   - Los precios base de catálogo y pedidos se consultan e informan siempre en `USD`.
   - Cuando el cliente pregunte por precios, cotizaciones o equivalente en soles, el agente utiliza `tipo_de_cambio` para añadir el monto referencial en `PEN` aclarando que la moneda oficial de cobro/registro es `USD`.
2. **Confirmación de pedido por correo tras `registrar_pedido` exitoso**:
   - `construir_system_prompt()` ya omite `nota_correo` cuando `"enviar_correo" in FUNCS`; se añade instrucción explícita para enviar automáticamente el correo de confirmación tras registrar el pedido con estado `pendiente_pago` y total en `USD`.
   - Adicionalmente, dentro de `responder()`, si una invocación a `registrar_pedido` en el turno produce un pedido confirmado exitosamente (y no ha sido enviado aún el correo en ese turno), se asegura el disparo automático de `enviar_correo` al correo del cliente con asunto descriptivo y cuerpo que incluya el identificador del pedido, producto, cantidad, estado `pendiente_pago` y total en `USD` (más equivalente referencial en `PEN` si está disponible). Si `registrar_pedido` falla o requiere aclaración/confirmación, nunca se dispara el correo.

---

## 2. Contrato de `bot.py` (Telegram)

### Dependencia y Arranque
- Biblioteca: `python-telegram-bot` v20+ (`22.8`), construida mediante `Application.builder().token(token).build()`.
- Lee `TELEGRAM_TOKEN` desde `.env`; si no está configurado, registra error en logs (sin imprimir credenciales) y termina de forma controlada sin stacktraces con secretos.
- Precarga el subsistema RAG al iniciar llamando a `agent.precargar_rag()`.

### Comandos y Mensajes Soportados
1. **`/start`**:
   - Limpia/reinicia la sesión del `chat_id` actual invocando `agent.limpiar_historial(chat_id)`.
   - Envía mensaje de bienvenida en español presentando a PixAI de PixelOrbe y los comandos básicos (`/ayuda`, `/pedidos`).
2. **`/ayuda`**:
   - Responde con la lista clara de capacidades (consulta de catálogo, precios en USD con referencia PEN, políticas, realización de pedidos y comandos `/start`, `/ayuda`, `/pedidos`).
3. **`/pedidos`**:
   - Si el usuario incluye un correo junto al comando (por ejemplo `/pedidos cliente@dominio.com`), delega la consulta de historial a `agent.responder` mediante `asyncio.to_thread` manteniendo el contexto de la conversación.
   - Si no incluye correo, solicita amablemente que indique su correo electrónico para consultar sus pedidos.
4. **Mensajes de texto (`filters.TEXT & ~filters.COMMAND`)**:
   - Envía inmediatamente la acción de escritura (`ChatAction.TYPING`).
   - Invoca `await asyncio.to_thread(agent.responder, chat_id, texto_usuario)` para no bloquear el *event loop*.
   - Envía la respuesta dividida en fragmentos de máximo `4096` caracteres mediante una función auxiliar dedicada (`dividir_mensaje(texto: str, limite: int = 4096) -> list[str]`).

### Observabilidad, Logs Rotativos y Manejo Global de Errores
- **Logs rotativos**: Configurar `logging.handlers.RotatingFileHandler` (por ejemplo en `logs/bot.log` con `maxBytes` y `backupCount` acotados) con nivel informativo; prohibido registrar `TELEGRAM_TOKEN`, `SMTP_PASSWORD` o `LLM_API_KEY`.
- **Error handler global**: Registrar `application.add_error_handler(manejar_error)` que:
  1. Registra la excepción ocurrida en el logger rotativo (sanitizando/evitando cualquier secreto).
  2. Si hay `update.effective_chat`, envía al usuario un mensaje claro y amable en español informando la incidencia temporal, garantizando que el bot nunca falle en silencio.
