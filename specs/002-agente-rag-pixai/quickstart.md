# Quickstart & Verification Guide: Agente Conversacional PixAI y Sistema RAG

**Feature**: `specs/002-agente-rag-pixai` | **Date**: 2026-11-30 | **Status**: Ready for Task Generation

Guía reproducible para verificar la Fase 2 (ingesta, recuperación RAG, evaluación métrica, agente en consola y suite de pruebas automatizadas) sin alterar la Fase 1.

---

## 1. Prerrequisitos y Configuración

1. Entorno virtual activo con las dependencias de `requirements.txt` instaladas:
   ```bash
   pip install -r requirements.txt
   ```
2. Archivo `.env` configurado en la raíz a partir de `.env.example` con:
   - `NOMBRE_TIENDA=PixelOrbe`
   - `NOMBRE_AGENTE=PixAI`
   - `LLM_API_KEY=<tu_api_key>`
   - `LLM_BASE_URL=<endpoint_openai_compatible>`
   - `LLM_MODEL=<modelo>`
3. Base de datos y fichas técnicas de Fase 1 presentes (`data/tienda.db` y 52 archivos `.md` en `data/docs/`).

---

## 2. Ingesta del Corpus Documental

Ejecutar la ingesta estándar por secciones `##`:

```bash
python ingest.py
```

Pruebas de configuración alternativas (útiles también en Google Colab):

```bash
python ingest.py --modo secciones --sin-garantia-ref
python ingest.py --modo fijo --chunk-size 600
```

**Resultado esperado**: Se crea/actualiza la colección persistente en `chroma_db/` con fragmentos de los 52 documentos y metadatos (`fuente`, `categoria`, `seccion`).

---

## 3. Evaluación Cuantitativa del RAG

```bash
python evaluar_rag.py
```

**Resultado esperado**: Evalúa las preguntas de `data/eval_preguntas.json` contra `buscar_fuentes` e imprime las métricas `Hit@1`, `Hit@3`, `Hit@4` y `MRR` (objetivo `Hit@4 >= 0.85` y `MRR >= 0.70`).

---

## 4. Prueba Interactiva del Agente en Consola

```bash
python agent.py
```

Escenarios de validación manual:
1. Preguntar precio y stock de `"ideapad"` (verifica uso de tools SQLite y respuesta en USD).
2. Preguntar `"¿Cuántos meses de garantía tienen las laptops?"` (verifica uso de `buscar_documentos` y cita `[Fuente: garantias.md]`).
3. Preguntar por `"mouse"` (verifica solicitud de aclaración ante ambigüedad).
4. Pedir `"Quiero comprar unos pasajes de avión a Cusco"` (verifica rechazo cortés fuera de catálogo).
5. Solicitar comprar 1 unidad de `"Mouse Logitech M185"` indicando nombre y correo: verificar que PixAI muestre primero el resumen con precio unitario y total pidiendo confirmación antes de llamar a `registrar_pedido`.
6. Probar comandos `/reset` (reinicia memoria) y `/salir` (cierra la consola limpiamente).

---

## 5. Pruebas Automatizadas con `pytest` (Sin Consumo de API)

```bash
pytest -v
```

**Resultado esperado**:
- Los **42 tests existentes** de Fase 1 en `tests/test_tools_db.py` pasan al 100% sin cambios.
- Los nuevos tests unitarios en `tests/test_rag.py` y `tests/test_agent.py` pasan al 100% usando ChromaDB temporal y mocks del cliente LLM.
