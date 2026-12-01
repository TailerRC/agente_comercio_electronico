# Research & Technical Decisions: Agente Conversacional PixAI y Sistema RAG

**Feature**: `specs/002-agente-rag-pixai` | **Date**: 2026-11-30

## 1. Cliente LLM y Configuración por Entorno

- **Decision**: Utilizar `openai.OpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)` cargando `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `NOMBRE_TIENDA` y `NOMBRE_AGENTE` con `python-dotenv` (`load_dotenv()`).
- **Rationale**: El SDK oficial `openai` soporta de forma nativa cualquier proveedor compatible con la API OpenAI (OpenAI, Groq, DeepSeek, Ollama, etc.) solo cambiando `LLM_BASE_URL` y `LLM_MODEL` en `.env`, tal como documenta `.env.example`. Además facilita el mocking en `pytest` reemplazando o parcheando `client.chat.completions.create`.
- **Alternatives considered**:
  - Usar `requests` HTTP directo: descartado porque reimplementa parseo de `tool_calls`, reintentos y tipado que `openai` ya resuelve.
  - Usar frameworks pesados (LangChain/LlamaIndex): descartado para mantener código explícito, transparente, sin abstracciones opacas y ajustado a `requirements.txt`.

## 2. Base Vectorial y Modelo de Embeddings

- **Decision**: Usar `chromadb.PersistentClient(path="chroma_db")` junto con `sentence-transformers` (`SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")`) encapsulado en una función de embedding compatible con ChromaDB (o calculando los vectores explícitamente en ingesta y consulta).
- **Rationale**: `paraphrase-multilingual-MiniLM-L12-v2` está optimizado para similitud semántica en español y consultas cortas-medias, funciona 100% local sin consumir cuota de API de embeddings y coincide con `requirements.txt`. Encapsular la carga del modelo con inicialización perezosa (lazy singleton) en `rag.py` evita penalizar importaciones o tests que parcheen el cliente/colección.
- **Alternatives considered**:
  - Embedding por defecto de ChromaDB (`all-MiniLM-L6-v2` vía ONNX): orientado principalmente al inglés, menor precisión en terminología comercial/técnica en español.
  - Embeddings vía API remota: introduciría latencia de red, costo por consulta y dependencia de red en pruebas.

## 3. Estrategia de Parsing y Fragmentación en `ingest.py`

- **Decision**: Implementar un parser Markdown por encabezados de nivel `##` como modo por defecto (`--modo secciones`) y un modo alternativo por tamaño fijo de caracteres (`--modo fijo`) configurable con `--chunk-size` y `--sin-garantia-ref`.
  - En `--modo secciones`: cada bloque `## <titulo_seccion>` se convierte en un fragmento autocontenido precedido por el título `# <documento>` (y la línea `Categoría: ...` en fichas), garantizando que el vector capture a qué producto o política pertenece la sección (ej. `Laptop Lenovo IdeaPad 15 - Especificaciones`). Si un fragmento excede `--chunk-size` (cuando se especifica un tope), se puede subdividir conservando el encabezado de contexto.
  - En `--modo fijo`: se divide el texto limpio en ventanas de longitud `--chunk-size` caracteres (con pequeño solapamiento) para comparar métricas en Google Colab.
  - Con `--sin-garantia-ref`: se omite la sección `## Garantía referencial` de las fichas `ficha_*.md`, evitando que preguntas sobre garantías generales recuperen fichas de productos en lugar de `garantias.md`.
  - Metadatos almacenados en cada chunk: `{"fuente": nombre_archivo, "categoria": categoria, "seccion": titulo_seccion}` (cumpliendo tanto la spec `fuente/categoria/seccion` como el plan `fuente/seccion`).
- **Rationale**: Las 48 fichas técnicas generadas por Fase 1 y los 4 documentos de políticas tienen una estructura limpia con `# Título` y secciones `##`. Prefijar el título del documento en cada chunk evita chunks huérfanos sin sujeto semántico ("Autonomía de 7 horas" sin saber de qué laptop).
- **Alternatives considered**:
  - Fragmentación ciega por número fijo de caracteres como único modo: suele partir listas de especificaciones o reglas de garantía a la mitad y mezcla secciones distintas. Se conserva solo como `--modo fijo` para comparación experimental en Colab.

## 4. Diseño del Bucle de Tool-Calling y Memoria en `agent.py`

- **Decision**:
  - Definir `TOOLS` (lista de esquemas JSON `type: "function"`) y `FUNCS` (`dict[str, Callable]`) como estructuras de nivel de módulo en `agent.py`, conteniendo inicialmente `consultar_stock`, `consultar_precio`, `registrar_pedido`, `listar_pedidos` (importadas de `tools_db.py`) y `buscar_documentos` (importada de `rag.py`).
  - Implementar en `responder(chat_id, mensaje_usuario)` un bucle `for _ in range(MAX_ITERACIONES)` con `MAX_ITERACIONES = 5`: mientras el modelo devuelva `tool_calls`, se ejecuta cada función registrada en `FUNCS`, se adjunta el mensaje con rol `"tool"` y se vuelve a consultar al modelo. Si se alcanza el tope o hay error de API/herramienta, se retorna un mensaje amigable en español.
  - Almacenar el historial en `HISTORIAL: dict[str, list[dict]]` normalizando `chat_id` con `str(chat_id)` para aceptar `str | int` de forma uniforme.
  - Aplicar ventana deslizante de **16 mensajes** (excluyendo el `system` prompt, que siempre se antepone en cada llamada o se preserva fuera del recorte), cuidando que el primer mensaje de la ventana recortada no sea un mensaje con rol `"tool"` ni una respuesta intermedia sin su `assistant` con `tool_calls` (ya que la API OpenAI rechaza mensajes `tool` huérfanos).
- **Rationale**: 5 iteraciones permiten cadenas realistas en un solo turno (ej. `consultar_stock` -> `consultar_precio` -> respuesta, o `buscar_documentos` + `consultar_stock` -> respuesta, o confirmación -> `registrar_pedido`). Mantener `TOOLS` y `FUNCS` centralizados permite que Fase 3 simplemente añada `enviar_correo` y `tipo_de_cambio` o sus wrappers sin tocar la lógica del bucle.
- **Alternatives considered**:
  - Guardar el `system` prompt dentro del historial y truncar por índice fijo: riesgoso porque podría cortar el `system` prompt o dejar un mensaje `tool` sin su `assistant` predecesor, causando errores `400 Bad Request` en la API.

## 5. Estrategia de Pruebas Unitarias Sin Consumo de API

- **Decision**:
  - `tests/test_rag.py`: Crea un subconjunto controlado de archivos Markdown en `tmp_path` (incluyendo ficha técnica con `## Garantía referencial` y un documento de política), ejecuta el parser e indexación sobre un directorio `chroma_db` temporal en `tmp_path` (o mockeando/inyectando la ruta de ChromaDB) y verifica metadatos, filtro `--sin-garantia-ref`, `--modo fijo`, `buscar_documentos` (formato `[Fuente: ...]` y retorno `str` ante errores/índice vacío) y `buscar_fuentes` (`list[str]`).
  - `tests/test_agent.py`: Parchea el cliente LLM (`openai`) con respuestas simuladas (`MagicMock` / objetos simples con `choices[0].message.content` y `tool_calls`) para verificar sin llamadas externas:
    1. Presencia y consistencia de `TOOLS` y `FUNCS` (las 5 tools registradas y sus esquemas válidos).
    2. Aislamiento de memoria entre dos `chat_id` distintos y truncamiento a ventana de 16 mensajes preservando el `system` prompt.
    3. Ejecución de tool-calling iterativo (ej. llamada simulada a `consultar_stock` -> respuesta final) y límite de 5 iteraciones.
    4. Manejo resiliente de errores cuando el cliente LLM lanza una excepción (retorna mensaje amigable `str` sin caer).
    5. Contenido esencial del system prompt (identidad `PixAI`/`PixelOrbe`, prohibición de inventar datos, confirmación previa a `registrar_pedido`, rechazo cortés fuera de catálogo).
- **Rationale**: Garantiza ejecución determinista, offline y sin costo de tokens en `pytest`, manteniendo intacto `tests/test_tools_db.py` (42 tests de Rodrigo).
