# Feature Specification: Agente Conversacional PixAI y Sistema RAG

**Feature Branch**: `jerzy`

**Created**: 2026-11-30

**Status**: Draft

**Input**: User description: "Implementar la Fase 2 (Agente Conversacional con Function Calling y Sistema RAG) para PixelOrbe (PixAI):
1. Ingesta de documentos (ingest.py): Lee todos los archivos .md en data/docs/ (48 fichas técnicas de productos y políticas: garantias.md, devoluciones.md, envios_pagos.md, faq.md). Divide el contenido por encabezados de nivel ## en fragmentos autocontenidos con metadatos (fuente, categoria, seccion) y los indexa en una colección persistente de ChromaDB en chroma_db/. Debe soportar argumentos CLI con argparse (--chunk-size, --modo, --sin-garantia-ref) para permitir pruebas de configuración desde Google Colab.
2. Recuperación RAG (rag.py): Expone buscar_documentos(pregunta: str, k: int = 4) -> str que retorna los k fragmentos más relevantes formateados con su archivo fuente para el agente, y buscar_fuentes(pregunta: str, k: int = 4) -> list[str] que retorna únicamente los nombres de archivos recuperados para evaluación de métricas Hit@k y MRR.
3. Agente conversacional (agent.py): Usa el cliente openai apuntando a LLM_BASE_URL, LLM_API_KEY y LLM_MODEL del .env. Integra las 4 tools de tools_db.py (consultar_stock, consultar_precio, registrar_pedido, listar_pedidos) más buscar_documentos como herramienta RAG. Mantiene historial independiente por chat_id en memoria (con ventana deslizante de mensajes), maneja errores sin caídas, verifica stock y pide confirmación explícita antes de registrar_pedido, solicita aclaración si un nombre de producto es ambiguo, rechaza con cortesía consultas fuera de catálogo (ej. pasajes de avión) y expone responder(chat_id: str, mensaje_usuario: str) -> str más un bucle interactivo por consola (if __name__ == \"__main__\":) con comandos /reset y /salir. Debe mantener las listas TOOLS y FUNCS centralizadas y limpias para que la Fase 3 pueda añadir herramientas de correo y tipo de cambio.
4. Dataset y script de evaluación (data/eval_preguntas.json y evaluar_rag.py): Dataset de al menos 20 preguntas etiquetadas con formato [{\"pregunta\": \"...\", \"fuente_esperada\": \"archivo.md\"}] cubriendo políticas y fichas técnicas, más script que calcule Hit@1, Hit@3, Hit@4 y MRR."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Asistencia Comercial Basada en Datos Reales y Catálogo (Priority: P1)

Como cliente de PixelOrbe, quiero conversar en español con el asistente virtual PixAI para consultar disponibilidad, precios en dólares, especificaciones técnicas de productos y políticas de la tienda, obteniendo respuestas claras, amables y respaldadas en información real sin datos inventados.

**Why this priority**: Es la capacidad central del asistente en un comercio electrónico. Garantiza que el cliente reciba información verídica tanto de datos dinámicos (inventario y precios) como de conocimiento estático (fichas técnicas y políticas) antes de decidir una compra.

**Independent Test**: Puede probarse enviando consultas de stock, precio, características técnicas, políticas de garantía/envío, búsquedas ambiguas y temas ajenos al catálogo, verificando que cada tipo de consulta obtenga el respaldo correcto o un rechazo cortés.

**Acceptance Scenarios**:

1. **Given** un catálogo con productos disponibles y precios registrados, **When** el cliente pregunta por el precio o disponibilidad de un producto específico, **Then** PixAI consulta la información actualizada del catálogo y responde en español amable con el dato exacto sin inventar cifras.
2. **Given** un corpus documental con fichas técnicas y políticas de la tienda, **When** el cliente consulta sobre especificaciones de un producto o condiciones de garantía, devolución o envío, **Then** PixAI consulta la base de conocimiento documental y responde ciñéndose al contenido recuperado e indicando la fuente documental correspondiente.
3. **Given** un término de búsqueda ambiguo que coincide con múltiples productos (por ejemplo, "mouse" o "laptop"), **When** el cliente pregunta por disponibilidad, precio o compra sin especificar el modelo, **Then** PixAI solicita aclaración presentando las opciones encontradas en lugar de elegir una arbitrariamente.
4. **Given** una consulta completamente ajena al comercio de tecnología de PixelOrbe (por ejemplo, compra de pasajes de avión o reservas de hotel), **When** el cliente envía dicha solicitud, **Then** PixAI rechaza la petición con cortesía e informa que solo atiende consultas y pedidos de productos tecnológicos de PixelOrbe.

---

### User Story 2 - Flujo de Compra con Confirmación Explícita y Memoria por Sesión (Priority: P1)

Como cliente decidido a comprar, quiero realizar un pedido paso a paso con PixAI manteniendo el contexto de mi conversación de forma aislada respecto a otros usuarios, revisando un resumen completo y confirmando explícitamente antes de que la orden quede registrada.

**Why this priority**: Evita registros accidentales o compras con datos incompletos, protege la integridad del inventario y asegura que múltiples usuarios puedan conversar simultáneamente sin cruzar sus historiales.

**Independent Test**: Puede probarse simulando una conversación multi-turno desde la consulta inicial hasta la confirmación afirmativa (y también con rechazo/cancelación), además de intercalar mensajes de dos `chat_id` distintos para verificar el aislamiento de memoria.

**Acceptance Scenarios**:

1. **Given** un producto con stock suficiente y los datos completos del cliente (nombre, correo y cantidad válida), **When** el cliente solicita comprar dicho producto, **Then** PixAI verifica previamente el stock, muestra un resumen explícito con cliente, producto, cantidad, precio unitario y monto total, y pide confirmación antes de registrar el pedido.
2. **Given** un resumen de pedido pendiente presentado al cliente, **When** el cliente responde afirmativamente confirmando la compra, **Then** PixAI ejecuta el registro del pedido y entrega la confirmación con el identificador y detalle resultante.
3. **Given** un resumen de pedido pendiente presentado al cliente, **When** el cliente rechaza o solicita modificar la cantidad o el producto, **Then** PixAI no registra ningún pedido y actualiza o cancela el borrador según lo indicado.
4. **Given** dos conversaciones activas con distintos `chat_id`, **When** ambos clientes interactúan de forma intercalada y realizan múltiples turnos, **Then** cada sesión conserva únicamente su propio historial acotado por una ventana deslizante de mensajes sin contaminación cruzada.
5. **Given** un cliente que desea revisar compras previas, **When** solicita listar sus pedidos proporcionando su correo electrónico, **Then** PixAI consulta y muestra su historial real de pedidos.

---

### User Story 3 - Ingesta Configurable y Recuperación Documental (Priority: P2)

Como responsable del subsistema de conocimiento de PixelOrbe, quiero indexar las 48 fichas técnicas de productos y los 4 documentos de políticas en fragmentos autocontenidos con metadatos y opciones configurables por línea de comandos, para habilitar búsquedas semánticas precisas y replicar experimentos desde entornos como Google Colab.

**Why this priority**: Sin la ingesta estructurada y el módulo de recuperación, el asistente carece de acceso a las fichas técnicas y políticas; además, las opciones por línea de comandos permiten experimentar y optimizar la calidad de recuperación sin editar código.

**Independent Test**: Puede probarse ejecutando el proceso de ingesta sobre `data/docs/` con configuración por defecto y con combinaciones de argumentos CLI, verificando la persistencia en `chroma_db/` y las salidas de `buscar_documentos` y `buscar_fuentes`.

**Acceptance Scenarios**:

1. **Given** los 52 archivos Markdown en `data/docs/` (48 fichas técnicas más `garantias.md`, `devoluciones.md`, `envios_pagos.md` y `faq.md`), **When** se ejecuta la ingesta con la configuración estándar, **Then** cada documento se segmenta por encabezados de nivel `##` en fragmentos autocontenidos con metadatos (`fuente`, `categoria`, `seccion`) y queda almacenado de forma persistente en `chroma_db/`.
2. **Given** la necesidad de ajustar parámetros de fragmentación desde Google Colab o consola local, **When** se ejecuta `ingest.py` pasando `--chunk-size`, `--modo` o `--sin-garantia-ref`, **Then** el proceso aplica el modo y tamaño de fragmento especificados y, cuando se indica `--sin-garantia-ref`, excluye las secciones de garantía referencial para evitar ruido en la recuperación.
3. **Given** un índice poblado en `chroma_db/`, **When** se invoca `buscar_documentos(pregunta, k=4)`, **Then** retorna una cadena de texto con los `k` fragmentos más relevantes formateados junto a su archivo fuente; y cuando se invoca `buscar_fuentes(pregunta, k=4)`, **Then** retorna únicamente la lista ordenada de nombres de archivo recuperados.

---

### User Story 4 - Interfaz Interactiva de Consola y Extensibilidad para Fase 3 (Priority: P2)

Como desarrollador o evaluador de PixelOrbe, quiero contar con un modo interactivo por consola con comandos de control y una estructura centralizada de registro de herramientas en el agente, para probar conversaciones reales de extremo a extremo y facilitar la incorporación futura de correo y tipo de cambio en la Fase 3.

**Why this priority**: Permite validar manualmente el comportamiento conversacional completo antes de conectar Telegram y garantiza el relevo limpio hacia la Fase 3 sin modificar la lógica central del agente.

**Independent Test**: Puede probarse ejecutando `agent.py` directamente para probar `/reset` y `/salir`, verificando el manejo ante fallos simulados del proveedor de lenguaje y auditando que el registro de herramientas (`TOOLS` y `FUNCS`) esté centralizado.

**Acceptance Scenarios**:

1. **Given** el agente iniciado en modo interactivo por consola, **When** el usuario escribe `/reset`, **Then** el historial de la conversación actual se reinicia manteniendo operativa la sesión; y cuando escribe `/salir`, **Then** la sesión por consola finaliza limpiamente.
2. **Given** una falla temporal de comunicación, límite de tasa o error inesperado en el proveedor de lenguaje o en una herramienta, **When** se invoca `responder(chat_id, mensaje_usuario)`, **Then** el agente captura el error, evita cualquier caída y retorna un mensaje claro y cortés en español.
3. **Given** la arquitectura del agente en `agent.py`, **When** la Fase 3 requiera añadir nuevas herramientas (como envío de correo o tipo de cambio), **Then** estas pueden agregarse directamente en las estructuras centralizadas `TOOLS` y `FUNCS` sin reescribir el flujo principal de atención.

---

### User Story 5 - Dataset y Evaluación Cuantitativa del RAG (Priority: P3)

Como responsable de calidad del sistema RAG, quiero disponer de un conjunto de evaluación etiquetado con al menos 20 preguntas representativas y un script automatizado que calcule `Hit@1`, `Hit@3`, `Hit@4` y `MRR`, para medir objetivamente la precisión de recuperación sobre políticas y fichas técnicas.

**Why this priority**: Proporciona evidencia cuantitativa reproducible sobre la eficacia del recuperador antes y después de ajustar parámetros de fragmentación.

**Independent Test**: Puede probarse validando la estructura de `data/eval_preguntas.json` y ejecutando `evaluar_rag.py` contra un índice poblado para confirmar que produce valores válidos de `Hit@1`, `Hit@3`, `Hit@4` y `MRR`.

**Acceptance Scenarios**:

1. **Given** el archivo `data/eval_preguntas.json`, **When** se inspecciona su contenido, **Then** contiene al menos 20 registros con formato `{"pregunta": "...", "fuente_esperada": "archivo.md"}` cubriendo tanto los documentos de políticas como las fichas técnicas de productos.
2. **Given** el dataset de evaluación y el índice RAG poblado, **When** se ejecuta `evaluar_rag.py`, **Then** evalúa todas las preguntas mediante `buscar_fuentes` y reporta en consola las métricas `Hit@1`, `Hit@3`, `Hit@4` y `MRR`.

---

### Edge Cases

- **Producto agotado**: Si el cliente solicita cotizar o comprar un producto con stock `0`, PixAI debe consultar el stock, informar que está agotado y no solicitar confirmación ni intentar registrar el pedido.
- **Confirmación ambigua o cambio de última hora**: Si tras mostrar el resumen del pedido el cliente responde con dudas, cambia el producto, ajusta la cantidad o dice "mejor no", PixAI no debe invocar `registrar_pedido` hasta recalcular y recibir una nueva confirmación afirmativa explícita.
- **Límite de cantidad por pedido o datos inválidos**: Si el cliente intenta comprar más unidades que el stock disponible o más del máximo permitido (20 unidades), o entrega un correo inválido, el asistente debe informar claramente la restricción sin registrar el pedido ni generar caídas.
- **Múltiples fragmentos del mismo documento en evaluación**: Si `buscar_fuentes(pregunta, k)` recupera varios fragmentos provenientes del mismo archivo `.md`, las métricas `Hit@k` y `MRR` deben evaluar correctamente la posición del primer acierto de `fuente_esperada` dentro de los `k` resultados.
- **Índice vectorial vacío o inexistente**: Si se invoca `buscar_documentos` o `buscar_fuentes` antes de ejecutar la ingesta, el módulo debe manejar la situación sin lanzar excepciones no controladas al agente.
- **Ventana deslizante con llamadas a herramientas**: Al recortar el historial por ventana deslizante para un `chat_id`, el agente debe conservar coherencia conversacional sin truncar pares inválidos entre mensajes del usuario y respuestas del asistente ni exceder el límite configurado.
- **Preservación de la Fase 1**: Ninguna operación de desarrollo, prueba o ejecución de la Fase 2 debe modificar ni romper `database.py`, `init_db.py`, `tools_db.py`, `generar_fichas.py`, las pruebas `tests/` de Rodrigo ni `specs/001-capa-datos-pixelorbe/`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El script de ingesta (`ingest.py`) DEBE leer todos los archivos `.md` contenidos en `data/docs/` (las 48 fichas técnicas de productos y las 4 políticas: `garantias.md`, `devoluciones.md`, `envios_pagos.md`, `faq.md`).
- **FR-002**: El proceso de ingesta DEBE segmentar los documentos por encabezados de nivel `##` en fragmentos autocontenidos que incluyan contexto identificable del documento y metadatos obligatorios: `fuente` (nombre del archivo), `categoria` y `seccion`.
- **FR-003**: El proceso de ingesta DEBE indexar los fragmentos resultantes en una colección persistente dentro del directorio `chroma_db/`.
- **FR-004**: `ingest.py` DEBE admitir argumentos de línea de comandos mediante `argparse`: `--chunk-size`, `--modo` y `--sin-garantia-ref`, permitiendo experimentar con estrategias y tamaños de fragmentación (por ejemplo desde Google Colab) y omitir la sección de garantía referencial cuando se active `--sin-garantia-ref`.
- **FR-005**: El módulo de recuperación (`rag.py`) DEBE exponer `buscar_documentos(pregunta: str, k: int = 4) -> str`, retornando los `k` fragmentos más relevantes formateados junto a su archivo fuente (`[Fuente: <archivo>]` o encabezado equivalente trazable) y capturando errores internos para retornar siempre un `str`.
- **FR-006**: El módulo de recuperación (`rag.py`) DEBE exponer `buscar_fuentes(pregunta: str, k: int = 4) -> list[str]`, retornando únicamente los nombres de archivos fuente recuperados en orden de relevancia para el cálculo de métricas.
- **FR-007**: El agente conversacional (`agent.py`) DEBE configurar su cliente compatible con la API de OpenAI utilizando las variables de entorno `LLM_BASE_URL`, `LLM_API_KEY` y `LLM_MODEL` definidas en `.env`, además de `NOMBRE_AGENTE` (`PixAI`) y `NOMBRE_TIENDA` (`PixelOrbe`).
- **FR-008**: El agente DEBE responder siempre en español de forma clara, cortés y amable, identificándose como **PixAI**, asistente virtual de **PixelOrbe**.
- **FR-009**: El agente DEBE tener prohibido inventar precios, stock, especificaciones técnicas o políticas; todo dato dinámico (precios, existencias, registro e historial de pedidos) DEBE consultarse mediante las 4 herramientas de `tools_db.py` (`consultar_stock`, `consultar_precio`, `registrar_pedido`, `listar_pedidos`), y toda política o ficha técnica mediante `buscar_documentos`.
- **FR-010**: El agente DEBE mantener un historial conversacional independiente en memoria por cada `chat_id`, aplicando una ventana deslizante de mensajes para acotar el tamaño del contexto enviado al modelo.
- **FR-011**: El agente DEBE mantener las definiciones de herramientas en la lista `TOOLS` y su diccionario de despacho en `FUNCS` de forma centralizada y limpia en `agent.py`, facilitando la incorporación posterior de las herramientas de correo y tipo de cambio en la Fase 3.
- **FR-012**: Antes de invocar `registrar_pedido`, el agente DEBE verificar previamente el stock disponible y SIEMPRE solicitar confirmación explícita al cliente mostrando el resumen completo (cliente, producto, cantidad, precio unitario y total en USD), esperando su respuesta afirmativa antes de ejecutar el registro.
- **FR-013**: Cuando un nombre o término de producto sea ambiguo y arroje múltiples coincidencias, el agente DEBE solicitar aclaración al cliente listando las opciones disponibles en lugar de elegir una automáticamente.
- **FR-014**: Cuando el cliente realice consultas fuera del catálogo o dominio de PixelOrbe (por ejemplo, pasajes de avión), el agente DEBE rechazar la solicitud con cortesía indicando el alcance de su atención.
- **FR-015**: `agent.py` DEBE exponer la función pública `responder(chat_id: str, mensaje_usuario: str) -> str` (compatible también con identificadores enteros según el contrato constitucional `str | int`) y manejar cualquier error del modelo o herramientas sin provocar caídas.
- **FR-016**: `agent.py` DEBE incluir un bucle interactivo por consola bajo `if __name__ == "__main__":` que soporte los comandos `/reset` (limpiar historial del chat activo) y `/salir` (terminar la ejecución de forma ordenada).
- **FR-017**: Debe crearse el dataset `data/eval_preguntas.json` con al menos 20 preguntas etiquetadas en formato JSON `[{"pregunta": "...", "fuente_esperada": "archivo.md"}]`, cubriendo tanto los 4 documentos de políticas como una muestra representativa de las fichas técnicas.
- **FR-018**: El script `evaluar_rag.py` DEBE cargar `data/eval_preguntas.json`, ejecutar consultas contra `buscar_fuentes` y calcular e imprimir las métricas `Hit@1`, `Hit@3`, `Hit@4` y `MRR`.
- **FR-019**: Ningún archivo de la Fase 1 (`database.py`, `init_db.py`, `tools_db.py`, `generar_fichas.py`, los archivos de pruebas `tests/` de Rodrigo ni `specs/001-capa-datos-pixelorbe/`) DEBE modificarse ni romperse durante la implementación o pruebas de la Fase 2.

### Key Entities *(include if feature involves data)*

- **FragmentoDocumental**: Unidad de conocimiento extraída de un archivo Markdown en `data/docs/`. Contiene el texto autocontenido del fragmento y los metadatos `fuente` (nombre de archivo `.md`), `categoria` (categoría de producto o política) y `seccion` (título del encabezado `##` correspondiente).
- **SesionConversacional**: Registro en memoria asociado de manera única a un `chat_id`, que almacena la secuencia reciente de turnos de conversación acotada mediante ventana deslizante.
- **ResumenPedidoPendiente**: Información validada en diálogo antes de confirmar una orden, integrada por nombre del cliente, correo electrónico, producto seleccionado, cantidad, precio unitario en USD y total en USD.
- **RegistroEvaluacion**: Entrada del dataset de evaluación compuesta por una `pregunta` en lenguaje natural y la `fuente_esperada` (archivo `.md` de referencia).
- **ReporteMetricasRAG**: Resultado cuantitativo agregado de la evaluación sobre todo el dataset, compuesto por las tasas `Hit@1`, `Hit@3`, `Hit@4` y el promedio de rango recíproco `MRR`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100% de los documentos del catálogo y políticas (52 archivos) quedan indexados en fragmentos con sus metadatos completos en una única ejecución de ingesta sin pérdida de archivos.
- **SC-002**: El sistema de evaluación automatizado ejecuta al menos 20 consultas etiquetadas de políticas y fichas técnicas y alcanza al menos un 85% en `Hit@4` y un `MRR` igual o superior a 0.70 en la configuración estándar.
- **SC-003**: El 100% de las solicitudes de compra evaluadas pasan por verificación de stock y presentación de resumen completo con confirmación explícita antes de generar un registro de pedido.
- **SC-004**: El 100% de las consultas sobre productos ambiguos, agotados o temas fuera de catálogo producen una respuesta clara y amable sin inventar datos ni provocar errores no controlados.
- **SC-005**: El 100% de las pruebas unitarias existentes de la Fase 1 continúan pasando sin modificaciones después de completar la Fase 2.
- **SC-006**: Las sesiones concurrentes mantienen aislamiento total del historial por identificador de conversación, y los comandos de reinicio y salida en consola responden de forma inmediata y limpia.

## Assumptions

- Los entregables de la Fase 1 (`init_db.py`, `tools_db.py`, `generar_fichas.py`, `data/tienda.db`, los 52 archivos en `data/docs/`, `tests/test_tools_db.py` y `specs/001-capa-datos-pixelorbe/`) ya existen, están validados y permanecen inmutables.
- Las credenciales y configuración del modelo (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`) así como `NOMBRE_TIENDA` (`PixelOrbe`) y `NOMBRE_AGENTE` (`PixAI`) se proporcionan mediante `.env` siguiendo la plantilla `.env.example`, sin incluirse nunca en el código fuente.
- El modo por defecto de `ingest.py` (`--modo`) segmenta por encabezados de nivel `##`, mientras que las variantes `--modo` y `--chunk-size` permiten subdividir o comparar estrategias alternativas (por ejemplo, fragmentación por tamaño fijo) durante las pruebas en Google Colab.
- Cuando se activa `--sin-garantia-ref`, la ingesta omite la sección `## Garantía referencial` de las fichas técnicas de producto para reducir ruido semántico frente a consultas sobre la política central `garantias.md`.
- La firma `buscar_documentos(pregunta: str, k: int = 4) -> str` mantiene compatibilidad total con invocaciones de un solo argumento `buscar_documentos(consulta)` definidas en el contrato constitucional de la Regla 4, y `responder(chat_id: str, mensaje_usuario: str) -> str` acepta identificadores `str` o `int`.
- La ventana deslizante del historial por `chat_id` conserva un número máximo acotado de mensajes recientes por defecto (por ejemplo, los últimos 10 a 20 mensajes) para mantener contexto útil sin exceder el límite de tokens del modelo.
