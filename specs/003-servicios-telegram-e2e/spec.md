# Feature Specification: Servicios Externos, Bot de Telegram y Pruebas E2E (Fase 3 - Alisson)

**Feature Branch**: `alisson`

**Created**: 2026-12-02

**Status**: Draft

**Input**: User description: "Crea una nueva especificación para la Fase 3 de Alisson del proyecto PixelOrbe. Debe vivir en specs/003-... y no modificar archivos existentes fuera de esa nueva carpeta. Alcance: Tool tipo_de_cambio(moneda_destino=\"PEN\") que consulta https://open.er-api.com/v6/latest/USD con timeout de 5 segundos, caché en memoria y mensajes claros sin excepciones. Tool enviar_correo(destinatario, asunto, cuerpo) por SMTP STARTTLS; variables SMTP_USER, SMTP_PASSWORD, SMTP_HOST y SMTP_PORT desde .env; validación de email; nunca registrar claves. Confirmación de pedido por correo, con estado pendiente_pago y total en USD. Integración mínima en agent.py: precio USD a PEN referencial, y correo automático después de registrar_pedido exitoso. bot.py con Telegram: /start, /ayuda, /pedidos, mensajes de texto mediante agent.responder en asyncio.to_thread, indicador escribiendo, división de respuestas de más de 4096 caracteres, logs rotativos y manejo global de errores. Pruebas unitarias con mocks para requests y SMTP, más 7 pruebas end-to-end marcadas para no ejecutarse con pytest normal. Colab usa ENVIAR_CORREO_REAL=0 para no enviar correos reales durante las pruebas."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Consulta de Tipo de Cambio Referencial USD a PEN y Conversión en el Agente (Priority: P1)

Como cliente de PixelOrbe que visualiza precios oficiales en dólares estadounidenses (`USD`), quiero conocer la equivalencia referencial en soles peruanos (`PEN`) u otra moneda solicitada durante mi conversación con PixAI, manteniendo siempre el precio base en `USD` y recibiendo una respuesta clara incluso si el servicio externo de divisas no está disponible.

**Why this priority**: Los clientes en Perú necesitan referencia rápida en `PEN` antes de decidir una compra, mientras la Constitución exige preservar `USD` como moneda oficial en la base de datos y garantizar que las herramientas nunca propaguen excepciones.

**Independent Test**: Puede probarse invocando `tipo_de_cambio` (con valor por defecto `"PEN"` y otras monedas, con respuesta exitosa, caché en memoria y fallos simulados de red/timeout) y verificando en `agent.py` que los montos oficiales permanecen en `USD` acompañados de su referencia en `PEN`.

**Acceptance Scenarios**:

1. **Given** conectividad disponible hacia `https://open.er-api.com/v6/latest/USD`, **When** se invoca `tipo_de_cambio()` o `tipo_de_cambio(moneda_destino="PEN")`, **Then** consulta el servicio con un timeout máximo de 5 segundos, almacena el tipo de cambio en caché en memoria y retorna un texto (`str`) claro con la tasa vigente y el carácter referencial de la conversión.
2. **Given** una consulta previa exitosa almacenada en caché en memoria dentro de su periodo de vigencia, **When** se vuelve a consultar `tipo_de_cambio` para la misma moneda, **Then** reutiliza el valor en caché sin realizar una nueva petición HTTP externa innecesaria.
3. **Given** una falla de red, timeout superior a 5 segundos, respuesta malformada o código de moneda inexistente, **When** se invoca `tipo_de_cambio(moneda_destino)`, **Then** captura internamente la excepción y retorna un mensaje claro y amigable en español indicando que no se pudo obtener el tipo de cambio en ese momento, sin interrumpir al agente.
4. **Given** una cotización o consulta de precio en el flujo de `agent.py`, **When** el cliente solicita el equivalente en soles o consulta precios con la herramienta integrada, **Then** PixAI informa el monto oficial en `USD` y añade la conversión referencial a `PEN` obtenida mediante `tipo_de_cambio`, sin alterar ni sustituir los precios almacenados en `tools_db.py`.

---

### User Story 2 - Confirmación de Pedido por Correo Electrónico y Modo Seguro de Pruebas (Priority: P1)

Como cliente que confirma una compra en PixelOrbe, quiero recibir automáticamente un correo electrónico de confirmación con el resumen de mi pedido, estado `pendiente_pago` y total en `USD` una vez registrada la orden; y como evaluador en entornos de prueba (como Google Colab), quiero controlar mediante `ENVIAR_CORREO_REAL=0` que no se despachen correos reales durante las pruebas.

**Why this priority**: Completa el ciclo transaccional esperado en la Fase 3 y garantiza que el envío automático tras `registrar_pedido` sea seguro, trazable, libre de exposición de credenciales y ejecutable sin efectos secundarios en entornos de evaluación.

**Independent Test**: Puede probarse ejecutando `enviar_correo` con un servidor SMTP simulado (verificando STARTTLS, validación de destinatario, omisión con `ENVIAR_CORREO_REAL=0` y ausencia de secretos en logs) y probando el flujo en `agent.py` tras un `registrar_pedido` exitoso.

**Acceptance Scenarios**:

1. **Given** credenciales `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_HOST` y `SMTP_PORT` válidas en `.env`, `ENVIAR_CORREO_REAL` habilitado y un correo destinatario válido, **When** se invoca `enviar_correo(destinatario, asunto, cuerpo)`, **Then** establece conexión SMTP con `STARTTLS`, autentica sin registrar contraseñas ni claves en logs, envía el mensaje y retorna una confirmación en formato `str`.
2. **Given** un destinatario con formato inválido, variables SMTP faltantes en `.env` o un error de conexión/autenticación SMTP, **When** se invoca `enviar_correo(...)`, **Then** captura el error sin lanzar excepciones, evita exponer `SMTP_PASSWORD` u otros secretos en salidas o logs y retorna un mensaje descriptivo y amigable (`str`).
3. **Given** la variable de entorno `ENVIAR_CORREO_REAL=0` (modo de pruebas / Google Colab), **When** se invoca `enviar_correo(...)` o se completa un pedido en pruebas, **Then** no se abre conexión SMTP real ni se envía correo externo, registrando la simulación de forma segura y retornando un mensaje `str` claro de envío simulado.
4. **Given** una confirmación explícita del cliente en `agent.py` que produce una llamada exitosa a `registrar_pedido`, **When** la orden queda registrada en SQLite, **Then** `agent.py` dispara automáticamente el envío del correo de confirmación (vía `enviar_correo`) al correo del cliente incluyendo el identificador del pedido, producto, cantidad, total oficial en `USD` (con referencia en `PEN` si está disponible) y el estado `pendiente_pago`.
5. **Given** un fallo al invocar `registrar_pedido` (por ejemplo, stock insuficiente o datos inválidos) o un fallo temporal del envío de correo tras un pedido exitoso, **When** `agent.py` procesa el resultado, **Then** nunca envía correo si el pedido falló, y si el pedido sí se registró pero el correo falló, confirma igualmente el pedido por chat e informa el inconveniente con el correo sin ocultar el número de orden.

---

### User Story 3 - Atención al Cliente vía Bot de Telegram Resiliente (Priority: P1)

Como cliente de PixelOrbe en Telegram, quiero interactuar con PixAI mediante comandos dedicados (`/start`, `/ayuda`, `/pedidos`) y mensajes de texto naturales con indicador visual de escritura, recibiendo respuestas completas aunque superen los 4096 caracteres y sin que el bot falle ni me deje sin respuesta ante cualquier error.

**Why this priority**: Telegram es el canal conversacional público de entrega de la Fase 3 y su estabilidad, concurrencia no bloqueante y observabilidad están exigidas directamente por la Enmienda Fase 3 de la Constitución.

**Independent Test**: Puede probarse simulando actualizaciones de Telegram (`Update`/`Context`) para `/start`, `/ayuda`, `/pedidos`, mensajes de texto largos (>4096 caracteres), reinicio de sesión y excepciones provocadas en `agent.responder`, verificando logs rotativos y respuestas visibles en el chat.

**Acceptance Scenarios**:

1. **Given** un usuario que inicia o consulta ayuda en Telegram, **When** envía `/start` o `/ayuda`, **Then** `/start` reinicia o inicializa la sesión asociada a su `chat_id` y da la bienvenida como PixAI de PixelOrbe, mientras `/ayuda` muestra de forma clara las capacidades disponibles (consultas de catálogo, precios en USD/PEN, políticas, registro de pedidos y comando `/pedidos`).
2. **Given** un usuario que desea consultar su historial de compras desde Telegram, **When** envía el comando `/pedidos` (con o sin correo adjunto en el comando), **Then** el bot gestiona la consulta de pedidos asociada al correo indicado (o solicita/guía al usuario para proporcionarlo sin bloquear el bucle asíncrono) y presenta el resultado en español.
3. **Given** un usuario que envía un mensaje de texto al bot, **When** `bot.py` recibe el mensaje, **Then** envía la acción de chat *"escribiendo"* (`typing`), ejecuta `agent.responder(chat_id, texto)` en un hilo separado mediante `asyncio.to_thread` para no bloquear el *event loop* de Telegram y responde en el chat correspondiente.
4. **Given** una respuesta generada por `agent.responder` cuya longitud excede el límite de `4096` caracteres de Telegram, **When** `bot.py` envía la contestación al usuario, **Then** divide el texto en fragmentos secuenciales de máximo `4096` caracteres respetando en lo posible saltos de línea o espacios para no cortar palabras ni perder contenido.
5. **Given** un error inesperado en cualquier manejador de Telegram, en la API de Telegram o dentro del flujo conversacional, **When** ocurre la excepción, **Then** el manejador global de errores la registra en archivos de log rotativos (sin exponer tokens ni credenciales) y responde al usuario afectado con un mensaje claro y cortés, sin dejarlo en silencio ni detener el bot.

---

### User Story 4 - Suite de Pruebas Unitarias con Mocks y Pruebas End-to-End Aisladas (Priority: P2)

Como responsable de calidad del relevo Fase 3, quiero contar con pruebas unitarias rápidas con *mocks* para servicios externos (`requests` y SMTP) y con exactamente 7 pruebas *end-to-end* marcadas para quedar excluidas de una ejecución normal de `pytest`, con el fin de validar el sistema completo de forma reproducible sin consumir APIs externas ni enviar correos reales por defecto.

**Why this priority**: Permite verificar en CI/local la totalidad de los flujos de `tools_ext.py`, `agent.py` y `bot.py` en segundos con `pytest`, reservando las 7 pruebas E2E para ejecuciones explícitas bajo demanda.

**Independent Test**: Puede probarse ejecutando `pytest` estándar (verificando que todas las pruebas unitarias pasan sin red y las 7 pruebas E2E no se ejecutan) y ejecutando explícitamente las pruebas E2E mediante su marcador específico.

**Acceptance Scenarios**:

1. **Given** la suite `tests/test_tools_ext.py`, **When** se ejecuta `pytest` en modo normal (sin conexión a internet ni servidor SMTP), **Then** las pruebas unitarias usan *mocks* de `requests.get` y `smtplib.SMTP` para validar tipo de cambio, caché, timeouts, validación de email, STARTTLS, `ENVIAR_CORREO_REAL=0` y ausencia de secretos en logs, pasando al 100%.
2. **Given** la suite `tests/test_e2e.py` con 7 escenarios de extremo a extremo, **When** se ejecuta `pytest` sin flags especiales de E2E, **Then** las 7 pruebas E2E quedan omitidas/deseleccionadas automáticamente para no ejecutarse en `pytest` normal y no afectar las pruebas rápidas de Fases 1, 2 y 3.
3. **Given** la necesidad de validar el flujo completo de extremo a extremo, **When** se invocan explícitamente las 7 pruebas de `tests/test_e2e.py` mediante su marcador dedicado (con `ENVIAR_CORREO_REAL=0` en entornos como Google Colab), **Then** se ejecutan los 7 escenarios integrales cubriendo consultas de catálogo/RAG, conversión referencial USD/PEN, flujo de pedido con confirmación explícita, disparo de correo de confirmación y manejo en el bot.

---

### Edge Cases

- **Token de Telegram faltante o inválido al iniciar `bot.py`**: El arranque del bot debe validar la presencia de `TELEGRAM_TOKEN` desde `.env`, registrar un mensaje descriptivo en logs sin imprimir el valor del token ni fallar exponiendo secretos.
- **Timeout o caída de `open.er-api.com`**: Si `requests.get` excede los 5 segundos o devuelve estado HTTP distinto de 200 o JSON sin el diccionario `"rates"`, `tipo_de_cambio` captura la excepción y devuelve un texto claro; si existe un valor previo válido o expirado utilizable según política de caché definida en diseño, nunca debe propagar errores ni bloquear una cotización en `USD`.
- **Moneda destino en minúsculas, con espacios o inexistente**: `tipo_de_cambio(" pen ")` debe normalizarse a `"PEN"`; si la moneda no existe en la respuesta de la API (por ejemplo, `"XYZ"`), debe devolver un mensaje amigable indicando que la divisa no está disponible.
- **Validación estricta de correo en `enviar_correo`**: Correos vacíos, sin `@`, sin dominio o con espacios deben ser rechazados antes de abrir conexión SMTP, devolviendo un mensaje `str` de error de validación.
- **Credenciales SMTP con espacios o configuración incompleta**: Si falta `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_HOST` o `SMTP_PORT` (o `SMTP_PORT` no es entero válido) cuando `ENVIAR_CORREO_REAL` está activo, `enviar_correo` captura el fallo y retorna un mensaje claro sin registrar `SMTP_PASSWORD`.
- **Correo automático en `agent.py` cuando `registrar_pedido` se confirma vs. cuando falta confirmación**: `agent.py` solo dispara el correo automático después de una ejecución exitosa de `registrar_pedido`; si el cliente cancela o solo pregunta precios/stock, no se envía ningún correo.
- **Mensajes de Telegram vacíos, muy largos o con múltiples usuarios concurrentes**: Mensajes que superen 4096 caracteres deben partirse en múltiples mensajes ordenados sin superar 4096 caracteres cada uno; conversaciones simultáneas en distintos `chat_id` no deben mezclarse ni bloquear el *event loop* gracias a `asyncio.to_thread`.
- **Protección de Fases 1 y 2**: Ninguna operación de la Fase 3 debe modificar `tools_db.py`, `init_db.py`, `rag.py`, `ingest.py`, `evaluar_rag.py` ni las pruebas existentes (`tests/test_tools_db.py`, `tests/test_rag.py`, `tests/test_agent.py`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `tools_ext.py` DEBE implementar `tipo_de_cambio(moneda_destino: str = "PEN") -> str` consultando el endpoint `https://open.er-api.com/v6/latest/USD` mediante `requests` con un timeout máximo de `5` segundos.
- **FR-002**: `tipo_de_cambio` DEBE mantener una caché en memoria para reutilizar tasas consultadas recientemente, normalizar el código de `moneda_destino` (por defecto `"PEN"`), conservar compatibilidad con invocaciones sin argumentos (`tipo_de_cambio()`), capturar toda excepción de red, timeout o formato y retornar siempre un `str` comprensible en español.
- **FR-003**: `tools_ext.py` DEBE implementar `enviar_correo(destinatario: str, asunto: str, cuerpo: str) -> str` utilizando SMTP con cifrado `STARTTLS`, leyendo `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_HOST` y `SMTP_PORT` exclusivamente desde `.env` mediante variables de entorno.
- **FR-004**: `enviar_correo` DEBE validar el formato del correo electrónico `destinatario`, verificar los parámetros requeridos (`asunto`, `cuerpo`), capturar todas las excepciones SMTP o de configuración y retornar siempre un `str` descriptivo en español sin propagar excepciones.
- **FR-005**: `enviar_correo` (y todo el sistema) NUNCA DEBE registrar en logs, mensajes de retorno, prompts ni salidas de prueba `SMTP_PASSWORD`, `TELEGRAM_TOKEN`, `LLM_API_KEY` ni ninguna credencial sensible.
- **FR-006**: `enviar_correo` DEBE soportar la variable de entorno `ENVIAR_CORREO_REAL`: cuando tenga valor `"0"` (modo usado en pruebas y Google Colab), NO DEBE establecer conexión SMTP real ni enviar correos externos, retornando una confirmación `str` clara de envío simulado.
- **FR-007**: El correo de confirmación de pedido generado tras una compra registrada DEBE incluir los datos esenciales de la orden (identificador del pedido, cliente, producto, cantidad), el estado **`pendiente_pago`** y el monto **total en `USD`** (pudiendo incluir adicionalmente el equivalente referencial en `PEN`).
- **FR-008**: La integración en `agent.py` DEBE limitarse a cambios mínimos estrictamente necesarios conforme a la Constitución: registrar `tipo_de_cambio` y `enviar_correo` en `TOOLS` y `FUNCS`, ajustar mínimamente el *system prompt* para presentar precios oficiales en `USD` con referencia en `PEN` cuando corresponda, y asegurar el envío automático del correo de confirmación únicamente después de un resultado exitoso de `registrar_pedido` (manteniendo intacta la lógica central de `responder`, memoria y RAG).
- **FR-009**: Las cuatro herramientas base de `tools_db.py` (`consultar_stock`, `consultar_precio`, `registrar_pedido`, `listar_pedidos`) y el módulo `rag.py` DEBEN permanecer completamente inmutables y sin modificaciones.
- **FR-010**: `bot.py` DEBE implementar el bot de Telegram conectado a `agent.responder` ejecutando cada invocación síncrona del agente mediante `asyncio.to_thread` para no bloquear el bucle asíncrono.
- **FR-011**: `bot.py` DEBE soportar los comandos `/start` (bienvenida y reinicio limpio de sesión por `chat_id` vía `agent.limpiar_historial`), `/ayuda` (guía de uso y comandos disponibles) y `/pedidos` (consulta del historial de pedidos por correo electrónico).
- **FR-012**: `bot.py` DEBE enviar el indicador de chat *"escribiendo"* (`ChatAction.TYPING`) mientras procesa mensajes de texto del usuario con `agent.responder`.
- **FR-013**: `bot.py` DEBE dividir automáticamente cualquier respuesta que supere los `4096` caracteres en múltiples mensajes consecutivos válidos para Telegram, sin truncar información relevante.
- **FR-014**: `bot.py` DEBE configurar registro de eventos con archivos de log rotativos y contar con un manejador global de errores que capture toda excepción no controlada, la registre en el log (sin exponer secretos) y responda siempre al usuario afectado con un mensaje claro en español, evitando fallos silenciosos.
- **FR-015**: Toda la implementación nueva en `tools_ext.py`, `bot.py`, `tests/test_tools_ext.py`, `tests/test_e2e.py` y los ajustes mínimos en `agent.py` DEBE redactar código, comentarios y docstrings en español, cumpliendo con la Enmienda Fase 3 de la Constitución.
- **FR-016**: `tests/test_tools_ext.py` DEBE cubrir con *mocks* de `requests` y `SMTP` las funcionalidades y casos de error de `tipo_de_cambio` y `enviar_correo` (incluyendo timeout de 5s, caché en memoria, validación de correo, `STARTTLS`, `ENVIAR_CORREO_REAL=0` y no exposición de credenciales), ejecutándose sin red en `pytest` normal.
- **FR-017**: `tests/test_e2e.py` DEBE definir **7 pruebas end-to-end** marcadas con un marcador explícito (por ejemplo `@pytest.mark.e2e`) y configuradas para **no ejecutarse** en una corrida normal de `pytest` sin selección explícita.
- **FR-018**: En el entorno de pruebas y Google Colab, el uso de `ENVIAR_CORREO_REAL=0` DEBE garantizar que ni las pruebas unitarias ni las ejecuciones de validación envíen correos reales.

### Key Entities *(include if feature involves data)*

- **CotizacionDivisa**: Registro temporal en caché en memoria con la moneda base (`USD`), moneda destino (por defecto `PEN`), tasa de conversión vigente, marca temporal de consulta y tiempo de vida útil.
- **NotificacionCorreo**: Mensaje transaccional enviado tras confirmar una orden, compuesto por `destinatario`, `asunto`, `cuerpo`, identificador de pedido, estado `pendiente_pago`, total oficial en `USD` y referencia opcional en `PEN`.
- **SesionTelegram**: Interacción identificada por `chat_id` de Telegram que enlaza comandos (`/start`, `/ayuda`, `/pedidos`) y mensajes de texto con la memoria conversacional del agente y los fragmentos de respuesta acotados a `4096` caracteres.
- **EscenarioE2E**: Caso de prueba integral etiquetado como prueba de extremo a extremo (7 casos en total) que valida flujos completos del sistema bajo ejecución explícita y modo `ENVIAR_CORREO_REAL=0` cuando aplica.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de las consultas de tipo de cambio válidas y simulaciones de falla (timeout de 5s, error HTTP, moneda desconocida y lectura desde caché en memoria) retornan una respuesta textual clara sin lanzar excepciones hacia el llamador.
- **SC-002**: El 100% de los intentos de envío de correo con destinatario inválido, credenciales incompletas, fallos SMTP o con `ENVIAR_CORREO_REAL=0` completan de forma controlada sin propagar excepciones, sin despachar correos reales cuando el modo seguro está activo y con cero aparición de claves o contraseñas en logs o salidas.
- **SC-003**: El 100% de los pedidos registrados exitosamente a través del flujo del agente generan automáticamente una notificación de confirmación de pedido con estado `pendiente_pago` y el monto total oficial en `USD` (más referencia en `PEN` cuando el servicio de cambio esté disponible), mientras los pedidos fallidos nunca disparan correos.
- **SC-004**: El bot atiende comandos (`/start`, `/ayuda`, `/pedidos`), mensajes de texto concurrentes y respuestas superiores a 4096 caracteres entregando el 100% del contenido dividido en partes válidas y respondiendo con un mensaje informativo en el 100% de los errores simulados, manteniendo logs rotativos activos.
- **SC-005**: La ejecución estándar de `pytest` ejecuta todas las pruebas unitarias existentes de Fases 1 y 2 más las pruebas unitarias con *mocks* de Fase 3 logrando el 100% de aprobación sin llamadas de red ni ejecución de las 7 pruebas E2E.
- **SC-006**: Las 7 pruebas de extremo a extremo están claramente identificadas y pueden ejecutarse de forma explícita mediante su marcador dedicado (respetando `ENVIAR_CORREO_REAL=0` en entornos de prueba como Google Colab).
- **SC-007**: Ningún archivo de las Fases 1 y 2 fuera del alcance permitido (`tools_db.py`, `init_db.py`, `rag.py`, `ingest.py`, `evaluar_rag.py` y pruebas previas) presenta modificaciones tras completar la Fase 3.

## Assumptions

- Las variables `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_HOST` y `SMTP_PORT` se configurarán en `.env` (y se documentarán en `.env.example` durante la fase de implementación/documentación de Fase 3 sin romper la compatibilidad con el resto del proyecto; en la etapa actual de especificación no se modifica `.env.example`).
- La firma `tipo_de_cambio(moneda_destino: str = "PEN") -> str` mantiene compatibilidad total con la Regla 4 de la Constitución (`tipo_de_cambio() -> str`) al usar `"PEN"` como parámetro opcional con valor por defecto.
- La caché en memoria de `tipo_de_cambio` utilizará un TTL razonable de nivel de sesión (por ejemplo, varios minutos u horas, detallado en la fase de planificación técnica `/speckit.plan`) para evitar llamadas repetitivas a `https://open.er-api.com/v6/latest/USD`.
- Cuando `ENVIAR_CORREO_REAL` no está definido, se definirá un valor por defecto documentado en planificación (recomendado `"0"` o `"1"` según entorno de producción vs. pruebas, garantizando que `ENVIAR_CORREO_REAL=0` desactive siempre el envío SMTP real).
- El mecanismo de exclusión por defecto de las 7 pruebas en `tests/test_e2e.py` durante una corrida normal de `pytest` se resolverá en planificación respetando `pytest.ini` (por ejemplo, mediante marcador `@pytest.mark.e2e` y omitiendo E2E por defecto salvo ejecución explícita con `-m e2e` o variable de entorno habilitadora).
- La integración en `agent.py` aprovechará la arquitectura existente de `TOOLS`, `FUNCS`, `construir_system_prompt()` (que ya contempla el comportamiento condicional de `enviar_correo`) y el bucle de *tool calling* en `responder()` sin alterar su contrato público `responder(chat_id: str | int, mensaje_usuario: str) -> str`.
