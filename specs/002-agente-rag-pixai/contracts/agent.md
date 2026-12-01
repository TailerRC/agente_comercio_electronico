# Interface Contracts: Agente Conversacional (`agent.py`) y Evaluador (`evaluar_rag.py`)

**Feature**: `specs/002-agente-rag-pixai` | **Date**: 2026-11-30 | **Status**: Planned

## 1. Contrato de `agent.py`

### Configuración por Variables de Entorno (`.env`)
- `LLM_API_KEY`: clave del proveedor LLM compatible con OpenAI.
- `LLM_BASE_URL`: URL base del endpoint OpenAI-compatible.
- `LLM_MODEL`: identificador del modelo a invocar.
- `NOMBRE_AGENTE`: nombre del asistente (`PixAI`).
- `NOMBRE_TIENDA`: nombre de la tienda (`PixelOrbe`).

### Estructuras Centralizadas de Herramientas (Extensibilidad Fase 3)
- `TOOLS: list[dict]`: lista de definiciones OpenAI function-calling (`{"type": "function", "function": {...}}`) para:
  1. `consultar_stock(producto: str)`
  2. `consultar_precio(producto: str)`
  3. `registrar_pedido(cliente: str, email: str, producto_id: int, cantidad: int)`
  4. `listar_pedidos(email: str)`
  5. `buscar_documentos(pregunta: str, k: int = 4)`
- `FUNCS: dict[str, Callable]`: diccionario que mapea cada nombre de tool a su función Python callable correspondiente. La Fase 3 añadirá `tipo_de_cambio` y `enviar_correo` en ambas estructuras sin modificar el bucle principal.
- `HISTORIAL: dict[str, list[dict]]`: diccionario en memoria con ventana deslizante máxima de `16` mensajes por `chat_id` (preservando siempre el `system` prompt).

### Función Pública Principal

```python
def responder(chat_id: str | int, mensaje_usuario: str) -> str:
```

- **Comportamiento obligatorio**:
  1. Normaliza `chat_id` a `str` y gestiona su historial independiente en `HISTORIAL`.
  2. Ejecuta un bucle de hasta **5 iteraciones** de tool-calling:
     - Invoca `client.chat.completions.create(..., tools=TOOLS)`.
     - Si el modelo solicita `tool_calls`, ejecuta cada tool desde `FUNCS` parseando argumentos JSON de forma segura (si una tool no existe o los argumentos JSON son inválidos, devuelve texto de error controlado como mensaje `tool` sin caer).
     - Agrega los resultados `tool` y continúa la iteración hasta obtener respuesta textual final o agotar las 5 iteraciones.
  3. Respeta las reglas constitucionales en el `system` prompt y flujo:
     - Responde en español claro y amable como **PixAI** de **PixelOrbe**.
     - No inventa precios, stock, especificaciones ni políticas.
     - Solicita aclaración cuando hay múltiples coincidencias de producto.
     - Rechaza con cortesía solicitudes fuera del catálogo de PixelOrbe.
     - Verifica stock y exige confirmación explícita con resumen completo (cliente, producto, cantidad, precio unitario y total) antes de llamar a `registrar_pedido`.
  4. Captura cualquier excepción del cliente OpenAI o de ejecución y retorna un mensaje amigable en español (`str`), sin colapsar nunca.

### Interfaz Interactiva por Consola (`if __name__ == "__main__":`)
- Inicia una conversación interactiva usando un `chat_id` de consola (ej. `"consola"`).
- Comando `/reset`: limpia el historial de la sesión actual y confirma el reinicio.
- Comando `/salir`: finaliza el bucle de consola de forma limpia.

---

## 2. Contrato de `evaluar_rag.py`

### Invocación
```bash
python evaluar_rag.py
```

### Comportamiento
1. Lee `data/eval_preguntas.json` (al menos 20 preguntas con `pregunta` y `fuente_esperada`).
2. Para cada pregunta invoca `buscar_fuentes(pregunta, k=4)` de `rag.py`.
3. Calcula e imprime de forma clara en consola:
   - Total de preguntas evaluadas.
   - `Hit@1`
   - `Hit@3`
   - `Hit@4`
   - `MRR`
   - Desglose opcional de aciertos/fallos para diagnóstico de configuración.
