# Tienda Agent: Agente de Comercio Electrónico (PixelOrbe)

- **Tienda**: PixelOrbe
- **Bot**: PixAI
- **Curso**: Redes Neuronales Artificiales 2026-2 (URP)

---

## 👥 Esquema de Relevos del Equipo

El proyecto está diseñado bajo un modelo de relevos secuenciales con responsabilidades delimitadas:

1. **Parte 1 (Rodrigo) — Base de Datos, Tools y Catálogo**:
   - Diseño del esquema relacional en SQLite e inicialización (`init_db.py`).
   - Implementación de las tools del contrato (`tools_db.py`).
   - Generación de las 48 fichas técnicas Markdown en `data/docs/` (`generar_fichas.py`).
   - Suite de pruebas unitarias automatizadas (`tests/test_tools_db.py`).
2. **Parte 2 (Jerzy) — Agente Conversacional, RAG y Corpus**:
   - Ingesta y vectorización del corpus documental en ChromaDB (`rag.py`, `ingest.py`).
   - Estructuración del agente LLM con function calling y memoria por sesión (`agent.py`).
   - Métricas y evaluación RAG (`evaluar_rag.py`).
3. **Parte 3 (Alisson) — Servicios Externos, Bot de Telegram y E2E**:
   - Integración de API de tipo de cambio y servicio de correo SMTP (`tools_ext.py`).
   - Conexión del agente a Telegram (`bot.py`).
   - Pruebas de integración de extremo a extremo (`tests/test_e2e.py`).

---

## 🛠️ Requisitos e Instalación

### 1. Prerrequisitos
- Python 3.10 o superior instalado.
- Git para control de versiones.

### 2. Configuración del Entorno
Clonar el repositorio y crear un entorno virtual:

```bash
git clone <URL_DEL_REPOSITORIO>
cd agente_comercio_electronico

python -m venv .venv
# En Windows:
.venv\Scripts\activate
# En Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Variables de Entorno
Copiar la plantilla de variables de entorno y configurar los valores necesarios:

```bash
cp .env.example .env
```

---

## 🚀 Puesta en Marcha de la Capa de Datos (Parte 1 - Rodrigo)

### 1. Inicialización de la Base de Datos SQLite
Para crear la base de datos `data/tienda.db` con el catálogo inicial de 48 productos distribuidos en 6 categorías (9 de ellos agotados):

```bash
python init_db.py --reset
```

### 2. Generación de Fichas Técnicas Markdown
Para generar las 48 fichas técnicas en `data/docs/ficha_*.md` (12 detalladas y 36 concisas, preparadas para chunking por encabezados `##` en RAG y sin datos de precio ni stock):

```bash
python generar_fichas.py
```

### 3. Ejecución de Pruebas Automatizadas
La suite de pruebas en `tests/test_tools_db.py` opera sobre una base de datos temporal en memoria/tmp (vía monkeypatch) sin tocar `data/tienda.db`:

```bash
pytest
```

Para reporte detallado:

```bash
pytest -v
```

---

## 🔍 Contrato de Tools de Base de Datos (`tools_db.py`)

Todas las funciones retornan `str`, nunca propagan excepciones y manejan precios en USD:

- `consultar_stock(producto: str) -> str`: Busca productos activos (insensible a tildes o mayúsculas). Retorna stock disponible, aviso de producto agotado o lista de desambiguación si hay múltiples coincidencias.
- `consultar_precio(producto: str) -> str`: Retorna el precio unitario en USD.
- `registrar_pedido(cliente: str, email: str, producto_id: int, cantidad: int) -> str`: Operación atómica (`BEGIN IMMEDIATE` + `UPDATE` condicional). Valida cantidad (1 a 20 unidades), email y stock disponible. En éxito, descuenta inventario y emite ID de orden, producto, cantidad y total.
- `listar_pedidos(email: str) -> str`: Retorna el historial cronológico de compras asociadas al correo del cliente.

### Verificación Interactiva Rápida (Smoke Test)

```bash
python -c "import tools_db as t; print(t.consultar_stock('ideapad')); print(t.consultar_stock('mouse')); print(t.consultar_stock('odyssey'))"
```

---

## Fase 2 — Agente Conversacional PixAI y Sistema RAG (Jerzy)

### 1. Ingesta del Corpus Documental (`ingest.py`)
Lee todos los archivos `.md` en `data/docs/` (48 fichas técnicas + 4 políticas: `garantias.md`, `devoluciones.md`, `envios_pagos.md`, `faq.md`), los segmenta por encabezados `##` (o por tamaño fijo de caracteres con `--modo fijo`), genera embeddings locales con `sentence-transformers` (`paraphrase-multilingual-MiniLM-L12-v2`) y los indexa en `chroma_db/` con metadatos `{"fuente", "categoria", "seccion"}`.

```bash
# Ingesta estándar (por secciones ##)
python ingest.py

# Opciones CLI para experimentos en local o Google Colab
python ingest.py --modo secciones --sin-garantia-ref
python ingest.py --modo fijo --chunk-size 600
```

### 2. Evaluación Cuantitativa del RAG (`evaluar_rag.py`)
Evalúa la precisión de recuperación sobre las 24 preguntas etiquetadas de `data/eval_preguntas.json` mediante `rag.buscar_fuentes(pregunta, k=4)` calculando `Hit@1`, `Hit@3`, `Hit@4` y `MRR`:

```bash
python evaluar_rag.py
```

### 3. Ejecución del Agente Conversacional en Consola (`agent.py`)
Configura las credenciales en `.env` (`LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` y opcionalmente `LLM_REASONING_EFFORT=low`) y ejecuta:

```bash
python agent.py
```

- Precarga el modelo RAG antes de iniciar la interacción para evitar latencia en la primera pregunta documental.
- Convierte automáticamente marcas temporales UTC de SQLite al huso horario **America/Lima (UTC-5)** al presentar fechas de pedidos al usuario.
- Comandos interactivos disponibles en consola: `/reset` (reinicia el historial de la sesión) y `/salir` (finaliza la ejecución).

### 4. Contrato de Integración para Fase 3 (Alisson — `bot.py` y `tools_ext.py`)
- **`agent.responder(chat_id: str | int, mensaje_usuario: str) -> str`**: Punto de entrada único para el bot de Telegram. Mantiene historial independiente en memoria por `chat_id` (ventana deslizante de hasta `16` mensajes preservando siempre el `system` prompt) y ejecuta hasta `5` iteraciones de tool-calling sin propagar excepciones.
- **`agent.precargar_rag() -> bool`** *(opcional al inicio de `bot.py`)*: Precarga el modelo de embeddings y la colección de ChromaDB al arrancar el bot.
- **`agent.limpiar_historial(chat_id: str | int) -> None`**: Permite implementar `/start` o `/reset` en Telegram.
- **`agent.TOOLS` y `agent.FUNCS`**: Listas y diccionario centralizados en `agent.py` donde la Fase 3 puede registrar `tipo_de_cambio` y `enviar_correo` sin modificar la lógica del bucle ni los módulos de la Fase 1.

### 5. Pruebas Automatizadas Completas (`pytest`)
Incluye las 42 pruebas congeladas de la Fase 1 (`tests/test_tools_db.py`) más las pruebas unitarias offline de RAG (`tests/test_rag.py`) y del agente con mocks (`tests/test_agent.py`, sin consumo de créditos de API):

```bash
pytest -q
```

---

## Fase 3 — Servicios Externos y Bot de Telegram (Alisson)

### 1. Capacidades Incorporadas en Fase 3
- **Conversión referencial a PEN (`tools_ext.py`)**: mediante `tipo_de_cambio()`, consulta la tasa vigente desde `USD` hacia `PEN` (con timeout de 5 s y caché en memoria). Los precios oficiales se mantienen siempre en `USD` y el bot muestra la tasa aplicada (`1 USD = X PEN`) junto al equivalente referencial en `S/`.
- **Correo de confirmación por SMTP STARTTLS (`tools_ext.py` y `agent.py`)**: tras completar exitosamente `registrar_pedido`, el agente envía automáticamente un correo de confirmación al cliente con el detalle de la orden, total en `USD` y estado `pendiente de pago` (o simula el envío si `ENVIAR_CORREO_REAL=0`).
- **Bot de Telegram asíncrono (`bot.py`)**: conectado a `agent.responder` mediante `asyncio.to_thread`, con indicador de escritura (`typing`), partición automática de respuestas mayores a `4096` caracteres y manejo global de errores para responder siempre con claridad.

### 2. Configuración Local (`.env`)
Crea el archivo local `.env` copiando `.env.example` (`copy .env.example .env` en Windows o `cp .env.example .env` en Linux/macOS) y completa las variables únicamente dentro de `.env` (sin valores reales en el repositorio):

- **`LLM_API_KEY`**: clave privada del proveedor LLM compatible con OpenAI.
- **`LLM_BASE_URL`**: URL base del servicio LLM compatible con la API de OpenAI.
- **`LLM_MODEL`**: identificador del modelo de lenguaje configurado.
- **`TELEGRAM_TOKEN`**: token del bot entregado por `@BotFather` en Telegram.
- **`SMTP_USER`**: cuenta remitente autorizada en el servidor SMTP.
- **`SMTP_PASSWORD`**: credencial o contraseña de aplicación para autenticación SMTP.
- **`SMTP_HOST`**: dirección del servidor SMTP (por ejemplo, `smtp.gmail.com`).
- **`SMTP_PORT`**: puerto SMTP para cifrado `STARTTLS` (por ejemplo, `587`).
- **`ENVIAR_CORREO_REAL`**: `1` para habilitar el envío real por SMTP; `0` para simular envíos sin conexión SMTP (recomendado en pruebas y Google Colab).

### 3. Arranque desde Cero en Windows (PowerShell)

```powershell
.venv\Scripts\activate
pip install -r requirements.txt
python init_db.py --reset
python ingest.py
python bot.py
```

> **Advertencias operativas y de seguridad**:
> - Ejecuta **únicamente una instancia del bot por token**; dos procesos activos con el mismo token generan conflictos de *polling*.
> - **Nunca subas el archivo `.env`** ni compartas tokens, correos o contraseñas en capturas, logs o commits.
> - Los eventos y errores del bot se registran en **logs rotativos en `logs/bot.log`** (excluido de Git en `.gitignore`).

### 4. Comandos Disponibles en Telegram
- **`/start`**: reinicia el historial de la sesión actual y presenta a **PixAI**.
- **`/ayuda`**: muestra las funciones disponibles del asistente y ejemplos de consulta.
- **`/pedidos <correo>`**: valida que se proporcione un correo con formato válido y consulta el historial de pedidos en hora de Perú (`UTC-5`) sin bloquear el bot.

### 5. Ejecución de Pruebas (Estándar y E2E)
- **Suite unitaria estándar (sin consumo de LLM, sin modificar la BD y sin correos reales; omite las 7 pruebas E2E por defecto)**:

```powershell
python -m pytest -q
```

- **Pruebas End-to-End explícitas (`tests/test_e2e.py`, 7 escenarios)**:

```powershell
$env:EJECUTAR_E2E='1'; python -m pytest tests/test_e2e.py -q
```

> Las pruebas E2E utilizan el **LLM real** configurado en `.env`, **pueden modificar la base de datos** (`data/tienda.db`, por ejemplo al registrar un pedido de prueba y descontar stock) y fuerzan **`ENVIAR_CORREO_REAL=0`** para no enviar correos reales.
