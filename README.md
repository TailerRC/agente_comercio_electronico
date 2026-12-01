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
