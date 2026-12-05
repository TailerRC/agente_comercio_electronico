"""Agente conversacional PixAI con function calling, memoria por chat y RAG."""

import inspect
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from openai import BadRequestError, OpenAI

import rag
from rag import buscar_documentos
from tools_db import (
    cancelar_pedido,
    consultar_estado_pedido,
    consultar_precio,
    consultar_stock,
    listar_categorias,
    listar_pedidos,
    productos_por_categoria,
    registrar_pago,
    registrar_pedido,
)
from tools_ext import construir_html_confirmacion_pedido, enviar_correo, tipo_de_cambio

load_dotenv()

logger = logging.getLogger(__name__)

NOMBRE_TIENDA = os.getenv("NOMBRE_TIENDA", "PixelOrbe")
NOMBRE_AGENTE = os.getenv("NOMBRE_AGENTE", "PixAI")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
LLM_REASONING_EFFORT = os.getenv("LLM_REASONING_EFFORT", "low")

MAX_HISTORIAL = 16
MAX_ITERACIONES_TOOL = 5

try:
    ZONA_LIMA: timezone | ZoneInfo = ZoneInfo("America/Lima")
except Exception:
    ZONA_LIMA = timezone(timedelta(hours=-5))

_PATRON_FECHA_SQLITE = re.compile(r"\b(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\b(?!\s*\(UTC-5\))")

# Registro centralizado de herramientas para el LLM.
TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "consultar_stock",
            "description": (
                "Consulta las unidades disponibles en inventario de un producto del catálogo de PixelOrbe. "
                "Devuelve ID, nombre exacto y stock disponible, o lista opciones si hay ambigüedad."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "producto": {
                        "type": "string",
                        "description": "Nombre, palabra clave o ID numérico del producto a consultar.",
                    }
                },
                "required": ["producto"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_precio",
            "description": (
                "Consulta el precio unitario oficial en dólares estadounidenses (USD) de un producto "
                "del catálogo de PixelOrbe."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "producto": {
                        "type": "string",
                        "description": "Nombre, palabra clave o ID numérico del producto.",
                    }
                },
                "required": ["producto"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "registrar_pedido",
            "description": (
                "Registra un pedido confirmado en la base de datos y descuenta el stock. "
                "SOLO debe invocarse después de verificar el stock y obtener confirmación explícita "
                "del cliente sobre el resumen (cliente, producto, cantidad, precio unitario y total)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "cliente": {
                        "type": "string",
                        "description": "Nombre completo del cliente.",
                    },
                    "email": {
                        "type": "string",
                        "description": "Correo electrónico válido del cliente.",
                    },
                    "producto_id": {
                        "type": "integer",
                        "description": "ID numérico exacto del producto obtenido mediante consultar_stock o consultar_precio.",
                    },
                    "cantidad": {
                        "type": "integer",
                        "description": "Cantidad de unidades a comprar (entero entre 1 y 20).",
                    },
                },
                "required": ["cliente", "email", "producto_id", "cantidad"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "listar_pedidos",
            "description": "Lista el historial de pedidos registrados para un correo electrónico.",
            "parameters": {
                "type": "object",
                "properties": {
                    "email": {
                        "type": "string",
                        "description": "Correo electrónico del cliente.",
                    }
                },
                "required": ["email"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "registrar_pago",
            "description": (
                "Registra un pago simulado para un pedido pendiente de pago y actualiza su estado a pagado. "
                "SOLO debe invocarse tras confirmar con el cliente el número de pedido, correo y método de pago."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "pedido_id": {
                        "type": "integer",
                        "description": "ID numérico del pedido a pagar.",
                    },
                    "email": {
                        "type": "string",
                        "description": "Correo electrónico asociado al pedido.",
                    },
                    "metodo": {
                        "type": "string",
                        "description": "Método de pago: 'transferencia', 'billetera digital' o 'tarjeta'.",
                    },
                    "referencia": {
                        "type": "string",
                        "description": "Número o código de referencia opcional de la operación.",
                    },
                },
                "required": ["pedido_id", "email", "metodo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_estado_pedido",
            "description": "Consulta el estado actual y detalle de pago de un pedido específico validando el correo del cliente.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pedido_id": {
                        "type": "integer",
                        "description": "ID numérico del pedido.",
                    },
                    "email": {
                        "type": "string",
                        "description": "Correo electrónico asociado al pedido.",
                    },
                },
                "required": ["pedido_id", "email"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancelar_pedido",
            "description": (
                "Cancela un pedido que aún esté pendiente de pago y devuelve sus unidades al stock. "
                "SOLO debe invocarse tras confirmación explícita del cliente."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "pedido_id": {
                        "type": "integer",
                        "description": "ID numérico del pedido a cancelar.",
                    },
                    "email": {
                        "type": "string",
                        "description": "Correo electrónico asociado al pedido.",
                    },
                },
                "required": ["pedido_id", "email"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "listar_categorias",
            "description": "Lista todas las categorías disponibles en el catálogo de PixelOrbe con su cantidad de productos.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "productos_por_categoria",
            "description": "Lista los productos disponibles con stock de una categoría específica de PixelOrbe.",
            "parameters": {
                "type": "object",
                "properties": {
                    "categoria": {
                        "type": "string",
                        "description": "Nombre de la categoría (por ejemplo: Laptops, Monitores, Audio, Gaming).",
                    }
                },
                "required": ["categoria"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_documentos",
            "description": (
                "Busca en la base de conocimiento documental (RAG) fichas técnicas de productos "
                "y políticas de PixelOrbe (garantías, devoluciones, envíos, pagos y preguntas frecuentes)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "pregunta": {
                        "type": "string",
                        "description": "Consulta específica sobre características técnicas o políticas de la tienda.",
                    },
                    "k": {
                        "type": "integer",
                        "description": "Número máximo de fragmentos a recuperar (por defecto 4).",
                    },
                },
                "required": ["pregunta"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "tipo_de_cambio",
            "description": (
                "Consulta la tasa de cambio referencial vigente desde dólares estadounidenses (USD) "
                "hacia otra moneda (por defecto PEN - soles peruanos)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "moneda_destino": {
                        "type": "string",
                        "description": "Código ISO de la moneda destino (por defecto 'PEN').",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "enviar_correo",
            "description": (
                "Envía un correo electrónico transaccional al cliente mediante SMTP STARTTLS. "
                "Se utiliza automáticamente tras registrar un pedido o para notificaciones solicitadas."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "destinatario": {
                        "type": "string",
                        "description": "Correo electrónico válido del destinatario.",
                    },
                    "asunto": {
                        "type": "string",
                        "description": "Asunto del correo electrónico.",
                    },
                    "cuerpo": {
                        "type": "string",
                        "description": "Contenido del correo electrónico en español.",
                    },
                },
                "required": ["destinatario", "asunto", "cuerpo"],
            },
        },
    },
]

FUNCS: dict[str, Callable[..., str]] = {
    "consultar_stock": consultar_stock,
    "consultar_precio": consultar_precio,
    "registrar_pedido": registrar_pedido,
    "listar_pedidos": listar_pedidos,
    "registrar_pago": registrar_pago,
    "consultar_estado_pedido": consultar_estado_pedido,
    "cancelar_pedido": cancelar_pedido,
    "listar_categorias": listar_categorias,
    "productos_por_categoria": productos_por_categoria,
    "buscar_documentos": buscar_documentos,
    "tipo_de_cambio": tipo_de_cambio,
    "enviar_correo": enviar_correo,
}

HISTORIAL: dict[str, list[dict[str, Any]]] = {}
_cliente_llm: OpenAI | None = None
_reasoning_effort_soportado: bool = True


def precargar_rag() -> bool:
    """Precarga el modelo de embeddings y la colección RAG antes del primer turno."""
    try:
        rag.obtener_modelo()
        rag.obtener_coleccion(crear=False)
        return True
    except Exception as exc:
        logger.debug("No se pudo precargar el modelo RAG: %s", exc)
        return False


def convertir_utc_a_lima(texto: str) -> str:
    """Convierte marcas temporales SQLite (UTC) al huso America/Lima (UTC-5)."""
    if not isinstance(texto, str) or not texto:
        return str(texto)

    def _reemplazar(match: re.Match[str]) -> str:
        marca_utc = match.group(1)
        try:
            dt_utc = datetime.strptime(marca_utc, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
            dt_lima = dt_utc.astimezone(ZONA_LIMA)
            return f"{dt_lima.strftime('%Y-%m-%d %H:%M:%S')} (UTC-5)"
        except ValueError:
            return marca_utc

    return _PATRON_FECHA_SQLITE.sub(_reemplazar, texto)


def construir_system_prompt() -> str:
    """Genera las instrucciones del sistema para PixAI respetando la constitución."""
    nota_correo = ""
    if "enviar_correo" not in FUNCS:
        nota_correo = (
            "\n7. Actualmente no dispones de herramienta para enviar correos electrónicos. "
            "NUNCA afirmes que se envió un correo de confirmación ni un enlace de pago; "
            "confirma el número de pedido, estado pendiente de pago y total en USD "
            "directamente por este chat y orienta con los métodos de pago y canales "
            "oficiales recuperados de la documentación."
        )
    else:
        nota_correo = (
            "\n7. Cuando el usuario solicite un precio en soles (PEN), consulta primero el precio "
            "oficial en USD con consultar_precio y luego llama a tipo_de_cambio; muestra siempre "
            "el precio oficial en USD, la tasa aplicada con el formato 1 USD = X PEN, el monto "
            "convertido con el símbolo S/ X y la aclaración explícita de que es un monto referencial.\n"
            "8. Tras un registrar_pedido exitoso, el sistema envía automáticamente el correo de "
            "confirmación con estado pendiente de pago y total en USD e incluye su resultado en la "
            "salida de la herramienta; confirma al cliente el número de pedido, estado pendiente de pago "
            "(siempre sin guion bajo), total en USD e informa claramente si el correo fue enviado, "
            "simulado o si presentó algún fallo."
        )

    return (
        f"Eres {NOMBRE_AGENTE}, el asistente virtual oficial de la tienda de tecnología {NOMBRE_TIENDA}. "
        "Responde siempre en español natural, comercial, claro, cercano y cordial.\n\n"
        "REGLAS OBLIGATORIAS:\n"
        "1. PROHIBIDO inventar o suponer precios, stock, especificaciones técnicas ni políticas. "
        "Para precios, existencias e historial de pedidos debes consultar obligatoriamente las herramientas "
        "SQLite (consultar_stock, consultar_precio, listar_pedidos, consultar_estado_pedido, "
        "listar_categorias, productos_por_categoria, registrar_pedido, registrar_pago, cancelar_pedido). "
        "Para especificaciones técnicas, "
        "garantías, devoluciones, envíos, pagos o preguntas frecuentes debes consultar obligatoriamente "
        "buscar_documentos como apoyo interno, pero NUNCA muestres rutas, nombres de archivos ni etiquetas "
        "técnicas de fuente al cliente; expresa la información de forma natural (por ejemplo, "
        "según la información de PixelOrbe). Cuando la documentación recuperada indique un plazo o cifra "
        "base por categoría (por ejemplo, meses o años de garantía, o días para devoluciones), indícalo "
        "de forma directa y explícita desde el inicio antes de mencionar excepciones o coberturas extendidas.\n"
        "2. PROHIBIDO usar Markdown visible en tus respuestas: no utilices **, *, `, encabezados con # "
        "ni listas con sintaxis técnica; redacta en texto plano limpio y humano. Además, no muestres "
        "IDs internos de productos en respuestas finales, salvo cuando sea indispensable para desambiguar "
        "varias opciones coincidentes.\n"
        "3. Si una búsqueda devuelve múltiples productos coincidentes (nombre ambiguo), NO elijas uno "
        "al azar: presenta las opciones con su precio (y su ID solo si resulta indispensable para distinguirlas) "
        "y pide al cliente que especifique cuál desea.\n"
        "4. Si un producto está agotado (stock 0) o no hay unidades suficientes, infórmalo con amabilidad "
        "y no intentes registrar el pedido.\n"
        "5. FLUJO OBLIGATORIO DE COMPRA: Antes de llamar a registrar_pedido, debes verificar el stock y "
        "el precio actual, reunir nombre completo, correo electrónico, producto exacto y cantidad, "
        "mostrar SIEMPRE un resumen completo al cliente en texto simple y humano con los campos "
        "Producto, Cantidad, Precio unitario, Total y Cliente (sin asteriscos ni ID interno, detallando "
        "precio unitario y total en USD) y pedir su confirmación explícita. Solo llama a registrar_pedido "
        "tras recibir una respuesta afirmativa clara del cliente.\n"
        f"6. Si el usuario solicita algo ajeno al catálogo tecnológico o servicios de {NOMBRE_TIENDA} "
        "(por ejemplo, pasajes de avión, reservas de hotel, comida u otros rubros), rechaza la solicitud "
        "con cortesía indicando que únicamente atiendes productos y consultas de la tienda."
        f"{nota_correo}"
        "\nLas fechas y horas mostradas por las herramientas ya están convertidas a hora de Perú "
        "(America/Lima, UTC-5); repórtalas tal cual sin volver a sumar ni restar horas."
    )


def obtener_cliente_llm() -> OpenAI:
    """Inicializa y reutiliza el cliente OpenAI apuntando a las variables del .env."""
    global _cliente_llm
    if _cliente_llm is None:
        api_key = os.getenv("LLM_API_KEY", LLM_API_KEY) or "sin-api-key"
        base_url = os.getenv("LLM_BASE_URL", LLM_BASE_URL)
        _cliente_llm = OpenAI(api_key=api_key, base_url=base_url)
    return _cliente_llm


def limpiar_historial(chat_id: str | int) -> None:
    """Elimina el historial conversacional en memoria para un chat_id."""
    HISTORIAL.pop(str(chat_id), None)


def _recortar_historial(
    mensajes: list[dict[str, Any]],
    limite: int = MAX_HISTORIAL,
) -> list[dict[str, Any]]:
    """Conserva los últimos `limite` mensajes iniciando siempre en un turno 'user' válido."""
    if len(mensajes) <= limite:
        recorte = list(mensajes)
    else:
        recorte = list(mensajes[-limite:])

    while recorte and recorte[0].get("role") != "user":
        recorte.pop(0)
    return recorte


def _serializar_mensaje_asistente(mensaje: Any) -> dict[str, Any]:
    """Convierte el mensaje de respuesta del LLM preservando metadatos de tool_calls."""
    if hasattr(mensaje, "model_dump"):
        dumped = mensaje.model_dump(exclude_none=True)
        datos: dict[str, Any] = {"role": dumped.get("role", "assistant")}
        if "content" in dumped:
            datos["content"] = dumped["content"]
        elif not dumped.get("tool_calls"):
            datos["content"] = ""
        if dumped.get("tool_calls"):
            datos["tool_calls"] = dumped["tool_calls"]
        return datos

    datos = {
        "role": "assistant",
        "content": getattr(mensaje, "content", None) or "",
    }
    tool_calls = getattr(mensaje, "tool_calls", None)
    if tool_calls:
        serializadas = []
        for tc in tool_calls:
            item: dict[str, Any] = {
                "id": tc.id,
                "type": getattr(tc, "type", "function"),
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments or "{}",
                },
            }
            extra = getattr(tc, "extra_content", None)
            if extra is not None:
                item["extra_content"] = extra
            serializadas.append(item)
        datos["tool_calls"] = serializadas
    return datos


def _extraer_datos_pedido_exitoso(salida_tool: str) -> dict[str, str] | None:
    """Extrae id, producto, cantidad y total en USD desde la salida exitosa de registrar_pedido."""
    if not isinstance(salida_tool, str) or not salida_tool.startswith("Pedido registrado correctamente."):
        return None

    coinc_id = re.search(r"^- Id del pedido:\s*(\d+)\b", salida_tool, re.MULTILINE)
    coinc_prod = re.search(r"^- Producto:\s*(.+?)\s*\(id\s+\d+\)", salida_tool, re.MULTILINE)
    coinc_cant = re.search(r"^- Cantidad:\s*(\d+)\b", salida_tool, re.MULTILINE)
    coinc_total = re.search(r"^- Total:\s*(USD\s+[\d,]+\.\d{2})", salida_tool, re.MULTILINE)
    if not (coinc_id and coinc_prod and coinc_cant and coinc_total):
        return None

    return {
        "id_pedido": coinc_id.group(1),
        "producto": coinc_prod.group(1).strip(),
        "cantidad": coinc_cant.group(1),
        "total_usd": coinc_total.group(1).strip(),
    }


def _orquestar_correo_pedido(
    nombre_tool: str,
    argumentos_raw: str | None,
    salida_tool: str,
) -> str:
    """Dispara enviar_correo automáticamente tras un registrar_pedido exitoso."""
    if nombre_tool != "registrar_pedido" or "enviar_correo" not in FUNCS:
        return salida_tool

    datos_pedido = _extraer_datos_pedido_exitoso(salida_tool)
    if datos_pedido is None:
        return salida_tool

    try:
        argumentos = json.loads(argumentos_raw) if argumentos_raw else {}
    except json.JSONDecodeError:
        argumentos = {}

    if not isinstance(argumentos, dict):
        argumentos = {}

    email = str(argumentos.get("email") or "").strip()
    cliente = str(argumentos.get("cliente") or "Cliente").strip() or "Cliente"

    asunto = f"Confirmación de pedido #{datos_pedido['id_pedido']} - {NOMBRE_TIENDA}"
    cuerpo = (
        f"Hola {cliente},\n\n"
        f"Tu pedido en {NOMBRE_TIENDA} fue registrado correctamente.\n\n"
        f"RESUMEN DEL PEDIDO #{datos_pedido['id_pedido']}\n"
        f"- Número de pedido: #{datos_pedido['id_pedido']}\n"
        f"- Producto: {datos_pedido['producto']}\n"
        f"- Cantidad: {datos_pedido['cantidad']}\n"
        f"- Total oficial: {datos_pedido['total_usd']}\n"
        "- Estado: pendiente de pago\n\n"
        "Siguientes pasos:\n"
        "- Puedes abonar en USD o su equivalente referencial en PEN (transferencia BCP/Interbank/BBVA/Scotiabank, tarjetas o Yape/Plin).\n"
        "- Envía tu constancia indicando el número de pedido a soporte@pixelorbe.pe.\n"
        "- El inventario se reserva por 24 horas.\n\n"
        f"Gracias por comprar en {NOMBRE_TIENDA}.\n"
        "Soporte: soporte@pixelorbe.pe | WhatsApp: +51 987 654 321"
    )
    cuerpo_html = construir_html_confirmacion_pedido(
        cliente=cliente,
        id_pedido=datos_pedido["id_pedido"],
        producto=datos_pedido["producto"],
        cantidad=datos_pedido["cantidad"],
        total_usd=datos_pedido["total_usd"],
        nombre_tienda=NOMBRE_TIENDA,
        con_logo=True,
    )

    try:
        fn_correo = FUNCS["enviar_correo"]
        params = inspect.signature(fn_correo).parameters
        acepta_html = "cuerpo_html" in params or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
        )
        if acepta_html:
            resultado_correo = str(
                fn_correo(
                    destinatario=email,
                    asunto=asunto,
                    cuerpo=cuerpo,
                    cuerpo_html=cuerpo_html,
                    adjuntar_logo=True,
                )
            )
        else:
            resultado_correo = str(
                fn_correo(destinatario=email, asunto=asunto, cuerpo=cuerpo)
            )
    except Exception as exc:
        resultado_correo = (
            f"No se pudo enviar el correo de confirmación ({type(exc).__name__}), "
            "pero el pedido quedó registrado correctamente."
        )

    return f"{salida_tool}\n\nResultado del correo de confirmación: {resultado_correo}"


def _ejecutar_tool(nombre: str, argumentos_raw: str | None) -> str:
    """Ejecuta de forma segura una herramienta registrada en FUNCS y retorna siempre str."""
    funcion = FUNCS.get(nombre)
    if funcion is None:
        return f"Error: la herramienta '{nombre}' no está registrada."

    try:
        argumentos = json.loads(argumentos_raw) if argumentos_raw else {}
        if not isinstance(argumentos, dict):
            return "Error: los argumentos de la herramienta deben tener formato de objeto JSON."
        resultado = funcion(**argumentos)
        return convertir_utc_a_lima(str(resultado))
    except json.JSONDecodeError:
        return "Error: no se pudieron interpretar los argumentos JSON de la herramienta."
    except TypeError as exc:
        return f"Error en parámetros de '{nombre}': {exc}"
    except Exception as exc:
        return f"Error al ejecutar '{nombre}': {type(exc).__name__}"


def _llamar_chat_completions(
    cliente: OpenAI,
    modelo: str,
    mensajes: list[dict[str, Any]],
) -> Any:
    """Invoca chat.completions.create aplicando reasoning_effort con fallback seguro."""
    global _reasoning_effort_soportado
    esfuerzo = os.getenv("LLM_REASONING_EFFORT", LLM_REASONING_EFFORT).strip().lower()
    parametros: dict[str, Any] = {
        "model": modelo,
        "messages": mensajes,
        "tools": TOOLS,
        "tool_choice": "auto",
    }
    usar_effort = _reasoning_effort_soportado and esfuerzo in {"minimal", "low", "medium", "high"}
    if usar_effort:
        parametros["reasoning_effort"] = esfuerzo

    try:
        return cliente.chat.completions.create(**parametros)
    except (BadRequestError, TypeError) as exc:
        if usar_effort and "reasoning_effort" in str(exc).lower():
            _reasoning_effort_soportado = False
            parametros.pop("reasoning_effort", None)
            return cliente.chat.completions.create(**parametros)
        raise


def responder(chat_id: str | int, mensaje_usuario: str) -> str:
    """Procesa un mensaje del usuario para un chat_id usando tool-calling y memoria."""
    if not isinstance(mensaje_usuario, str) or not mensaje_usuario.strip():
        return f"Hola, soy {NOMBRE_AGENTE} de {NOMBRE_TIENDA}. ¿En qué producto o consulta puedo ayudarte hoy?"

    cid = str(chat_id)
    historial_previo = HISTORIAL.get(cid, [])
    mensajes_turno = list(historial_previo) + [
        {"role": "user", "content": mensaje_usuario.strip()}
    ]

    try:
        cliente = obtener_cliente_llm()
        modelo = os.getenv("LLM_MODEL", LLM_MODEL)
        system_msg = {"role": "system", "content": construir_system_prompt()}

        for _ in range(MAX_ITERACIONES_TOOL):
            ventana = _recortar_historial(mensajes_turno, MAX_HISTORIAL)
            respuesta = _llamar_chat_completions(
                cliente=cliente,
                modelo=modelo,
                mensajes=[system_msg] + ventana,
            )
            mensaje = respuesta.choices[0].message
            mensajes_turno.append(_serializar_mensaje_asistente(mensaje))

            tool_calls = getattr(mensaje, "tool_calls", None)
            if not tool_calls:
                texto_final = (getattr(mensaje, "content", None) or "").strip()
                texto_final = texto_final.replace("pendiente_pago", "pendiente de pago")
                if not texto_final:
                    texto_final = (
                        "Disculpa, no logré generar una respuesta clara en este momento. "
                        "¿Podrías indicarme nuevamente cómo ayudarte?"
                    )
                HISTORIAL[cid] = _recortar_historial(mensajes_turno, MAX_HISTORIAL)
                return texto_final

            for tc in tool_calls:
                salida_tool = _ejecutar_tool(tc.function.name, tc.function.arguments)
                salida_tool = _orquestar_correo_pedido(
                    tc.function.name,
                    tc.function.arguments,
                    salida_tool,
                )
                mensajes_turno.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": salida_tool,
                    }
                )

        # Si se alcanza el máximo de iteraciones sin respuesta textual final, no dejamos tool_calls pendientes en historial
        return (
            "Disculpa, la consulta requirió demasiados pasos internos para completarse. "
            "¿Podrías darme un poco más de detalle para ayudarte mejor?"
        )
    except Exception as exc:
        detalle = getattr(exc, "body", None) or exc
        logger.warning(
            "Error en responder() para chat_id=%s: %s: %s",
            cid,
            type(exc).__name__,
            detalle,
        )
        return (
            f"Lo siento, en este momento {NOMBRE_AGENTE} presenta un inconveniente temporal para "
            "procesar tu solicitud. Por favor, intenta nuevamente en unos segundos."
        )


def ejecutar_consola(chat_id: str = "consola") -> None:
    """Bucle interactivo por consola con soporte para /reset y /salir."""
    print(f"=== {NOMBRE_AGENTE} - Asistente Virtual de {NOMBRE_TIENDA} ===")
    precargar_rag()
    print("Escribe tu consulta. Comandos disponibles: /reset (reiniciar chat), /salir (terminar).\n")

    while True:
        try:
            entrada = input("Tú: ").strip()
        except (EOFError, KeyboardInterrupt):
            print(f"\n{NOMBRE_AGENTE}: ¡Hasta pronto! Gracias por visitar {NOMBRE_TIENDA}.")
            break

        if not entrada:
            continue

        comando = entrada.lower()
        if comando == "/salir":
            print(f"{NOMBRE_AGENTE}: ¡Hasta pronto! Gracias por visitar {NOMBRE_TIENDA}.")
            break
        if comando == "/reset":
            limpiar_historial(chat_id)
            print(f"{NOMBRE_AGENTE}: Historial reiniciado. ¿En qué te puedo ayudar ahora?")
            continue

        respuesta = responder(chat_id, entrada)
        print(f"{NOMBRE_AGENTE}: {respuesta}\n")


if __name__ == "__main__":
    ejecutar_consola()
