# Data Model: Servicios Externos, Bot de Telegram y Pruebas E2E (Fase 3 - Alisson)

**Feature**: `specs/003-servicios-telegram-e2e` | **Date**: 2026-12-02

## 1. CotizacionDivisa (Caché en memoria en `tools_ext.py`)

Representa una tasa de cambio almacenada temporalmente en memoria para conversiones referenciales desde `USD`.

| Campo | Tipo | Descripción | Reglas / Valores |
|-------|------|-------------|------------------|
| `moneda_base` | `str` | Moneda origen fija | Siempre `"USD"` |
| `moneda_destino` | `str` | Código ISO de la divisa destino | Normalizado en mayúsculas sin espacios (`"PEN"` por defecto) |
| `tasa` | `float` | Factor de conversión `1 USD -> X destino` | Número positivo (`> 0`) obtenido de `rates[moneda_destino]` en `https://open.er-api.com/v6/latest/USD` |
| `timestamp` | `float` | Instante de consulta (`time.monotonic()`) | Usado para evaluar expiración respecto al TTL de caché (ej. `CACHE_TTL_SEGUNDOS = 3600`) |

### Reglas de Transformación y Caché
- Clave de caché en memoria (`_CACHE_TASA: dict[str, tuple[float, float]]`): `{moneda_destino: (tasa, timestamp)}`.
- Si la entrada existe y `(ahora - timestamp) < CACHE_TTL_SEGUNDOS`, se reutiliza `tasa` sin petición HTTP.
- Si no existe o expiró, se consulta `requests.get(URL_TIPO_CAMBIO, timeout=5)`.
- Nunca modifica ni sustituye los precios base almacenados en `data/tienda.db`; el valor en `PEN` se presenta únicamente como referencia.

---

## 2. NotificacionCorreo (Envío SMTP en `tools_ext.py`)

Representa la estructura lógica de un correo saliente y su configuración segura desde `.env`.

| Campo | Tipo | Descripción | Reglas / Valores |
|-------|------|-------------|------------------|
| `destinatario` | `str` | Dirección de correo del cliente | Validada con regex (`^[^@\s]+@[^@\s]+\.[^@\s]+$`), sin espacios |
| `asunto` | `str` | Asunto del mensaje | Cadena no vacía |
| `cuerpo` | `str` | Contenido textual del correo | Cadena no vacía; en confirmaciones de pedido incluye ID de orden, detalle, estado `pendiente_pago` y total en `USD` |
| `enviar_real` | `bool` | Bandera derivada de `ENVIAR_CORREO_REAL` | Si `os.getenv("ENVIAR_CORREO_REAL", "1").strip() == "0"`, simula el envío sin abrir conexión SMTP |
| `smtp_host` | `str` | Servidor SMTP (`SMTP_HOST`) | Leído de `.env` (ej. `smtp.gmail.com`) |
| `smtp_port` | `int` | Puerto SMTP STARTTLS (`SMTP_PORT`) | Leído de `.env` como entero positivo (ej. `587`) |
| `smtp_user` | `str` | Usuario remitente (`SMTP_USER`) | Leído de `.env`; nunca se registra `SMTP_PASSWORD` en logs |

### Reglas de Confirmación Automática tras `registrar_pedido`
- Solo se dispara cuando `registrar_pedido` retorna un pedido creado exitosamente (contiene el número/ID de pedido y no corresponde a un rechazo o error de stock/validación).
- El correo de confirmación incluye obligatoriamente:
  - Nombre del cliente y producto(s) / cantidad.
  - Identificador del pedido registrado.
  - Estado **`pendiente_pago`**.
  - Total oficial en **`USD`** (y referencia opcional en **`PEN`** si está disponible).

---

## 3. SesionTelegram y FragmentoRespuestaTelegram (`bot.py`)

Representa la interacción de un usuario en Telegram y la gestión segura de respuestas y logs.

| Campo / Estructura | Tipo | Descripción | Reglas / Valores |
|--------------------|------|-------------|------------------|
| `chat_id` | `int \| str` | Identificador único del chat de Telegram | Se pasa a `agent.responder(chat_id, texto)` y `agent.limpiar_historial(chat_id)` |
| `comando` | `str` | Comandos soportados | `/start`, `/ayuda`, `/pedidos` |
| `fragmentos` | `list[str]` | Partes de respuesta enviadas al chat | Cada fragmento tiene `len(frag) <= 4096`; respeta saltos de línea/espacios cuando es posible |
| `registro_log` | `LogRecord` | Evento registrado en log rotativo | Escrito vía `RotatingFileHandler`; prohibido incluir `TELEGRAM_TOKEN`, `SMTP_PASSWORD` o `LLM_API_KEY` |

---

## 4. EscenarioE2E (`tests/test_e2e.py`)

Define los 7 escenarios integrales de extremo a extremo marcados con `@pytest.mark.e2e` para validarse únicamente en ejecuciones explícitas:

1. Consulta de producto con precio en `USD` y referencia en `PEN`.
2. Consulta documental RAG (garantías/devoluciones/envíos) con cita de fuente.
3. Manejo de búsqueda ambigua solicitando aclaración al usuario.
4. Flujo de pedido bloqueado ante producto agotado o cantidad inválida.
5. Flujo completo de compra con confirmación explícita, registro en BD y envío de correo de confirmación (`ENVIAR_CORREO_REAL=0` en pruebas/Colab) con estado `pendiente_pago` y total en `USD`.
6. Consulta de historial de pedidos (`/pedidos` / `listar_pedidos`) y verificación de fechas en hora Perú (`UTC-5`).
7. Resiliencia del bot de Telegram (`bot.py`) ante comandos (`/start`, `/ayuda`), mensajes largos (> 4096 caracteres) y captura global de errores con respuesta clara al usuario.
