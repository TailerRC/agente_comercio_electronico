"""Bot de Telegram para PixelOrbe conectado al agente conversacional PixAI."""

import asyncio
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re

from dotenv import load_dotenv
from telegram import BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import agent
from generar_pdfs import DOCUMENTOS_LEGALES, RUTA_PDFS, generar_pdf_documento
from tools_db import listar_pedidos

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
RUTA_LOGS = BASE_DIR / "logs"
ARCHIVO_LOG = RUTA_LOGS / "bot.log"

MAX_LONGITUD_MENSAJE = 4096
MAX_BYTES_LOG = 1_048_576
BACKUPS_LOG = 3

_PATRON_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PATRON_TOKEN_URL = re.compile(r"(https?://api\.telegram\.org/bot)[^/\s]+", re.IGNORECASE)

logger = logging.getLogger("pixelorbe.bot")


def _sanitizar_secretos(texto: str) -> str:
    """Oculta tokens, contraseñas y claves sensibles dentro de cualquier texto de log."""
    limpio = _PATRON_TOKEN_URL.sub(r"\1[OCULTO]", texto)
    for clave in ("TELEGRAM_TOKEN", "SMTP_PASSWORD", "LLM_API_KEY"):
        valor = os.getenv(clave, "")
        if valor and valor in limpio:
            limpio = limpio.replace(valor, "[OCULTO]")
    return limpio


class _FormatterSinSecretos(logging.Formatter):
    """Formateador de logs que sanitiza mensaje y traza completa contra fuga de secretos."""

    def format(self, record: logging.LogRecord) -> str:
        """Formatea el registro y oculta cualquier credencial en mensaje o excepción."""
        salida = super().format(record)
        return _sanitizar_secretos(salida)


def configurar_logging() -> logging.Logger:
    """Configura logs rotativos en logs/bot.log sin registrar credenciales sensibles."""
    RUTA_LOGS.mkdir(parents=True, exist_ok=True)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if not any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        formato = _FormatterSinSecretos("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

        handler_archivo = RotatingFileHandler(
            ARCHIVO_LOG,
            maxBytes=MAX_BYTES_LOG,
            backupCount=BACKUPS_LOG,
            encoding="utf-8",
        )
        handler_archivo.setLevel(logging.INFO)
        handler_archivo.setFormatter(formato)
        logger.addHandler(handler_archivo)

        handler_consola = logging.StreamHandler()
        handler_consola.setLevel(logging.INFO)
        handler_consola.setFormatter(formato)
        logger.addHandler(handler_consola)

    # Evita que librerías HTTP registren URLs con el token del bot en nivel INFO
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    return logger


def dividir_mensaje(texto: str, limite: int = MAX_LONGITUD_MENSAJE) -> list[str]:
    """Divide textos largos en fragmentos de máximo `limite` caracteres.

    Procura cortar por salto de línea o espacio para no truncar palabras.
    """
    if not isinstance(texto, str):
        texto = str(texto)

    contenido = texto.strip()
    if not contenido:
        return ["No se generó contenido para mostrar."]

    if limite <= 0 or len(contenido) <= limite:
        return [contenido]

    fragmentos: list[str] = []
    restante = contenido

    while len(restante) > limite:
        corte = restante.rfind("\n", 0, limite + 1)
        if corte <= limite // 3:
            corte = restante.rfind(" ", 0, limite + 1)
        if corte <= limite // 3:
            corte = limite

        trozo = restante[:corte].rstrip()
        if not trozo:
            trozo = restante[:limite]
            corte = limite

        fragmentos.append(trozo)
        restante = restante[corte:].lstrip(" \n")

    if restante:
        fragmentos.append(restante)

    return fragmentos


async def _enviar_respuesta_larga(update: Update, texto: str) -> None:
    """Envía una respuesta al chat respetando el límite de 4096 caracteres por mensaje."""
    mensaje_obj = update.effective_message
    if mensaje_obj is None:
        return

    for fragmento in dividir_mensaje(texto, MAX_LONGITUD_MENSAJE):
        await mensaje_obj.reply_text(fragmento)


async def _responder_error_seguro(update: Update, texto_usuario: str) -> None:
    """Envía un mensaje de error claro al usuario sin propagar nuevas excepciones."""
    try:
        if isinstance(update, Update) and update.effective_message is not None:
            await update.effective_message.reply_text(texto_usuario)
    except Exception as exc:
        logger.warning("No se pudo enviar aviso de error al chat: %s", type(exc).__name__)


async def comando_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Limpia el historial del chat actual y presenta al asistente PixAI."""
    try:
        if update.effective_chat is None:
            return
        chat_id = update.effective_chat.id
        agent.limpiar_historial(chat_id)
        logger.info("Sesión reiniciada con /start para chat_id=%s", chat_id)

        bienvenida = (
            f"¡Hola! Soy {agent.NOMBRE_AGENTE}, el asistente virtual de {agent.NOMBRE_TIENDA}.\n\n"
            "Puedo ayudarte a consultar stock, precios oficiales en USD (con referencia en soles PEN), "
            "especificaciones técnicas, políticas de garantía o envío y registrar pedidos.\n\n"
            "Usa /ayuda para ver ejemplos, /legal para descargar nuestras políticas en PDF "
            "o /pedidos <correo> para revisar tus compras."
        )
        await _enviar_respuesta_larga(update, bienvenida)
    except Exception as exc:
        logger.exception("Error en comando /start: %s", type(exc).__name__)
        await _responder_error_seguro(
            update,
            "Disculpa, tuve un inconveniente al iniciar tu sesión. Por favor, intenta nuevamente.",
        )


async def comando_ayuda(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Explica las funciones disponibles de PixAI y muestra ejemplos de consulta."""
    try:
        ayuda = (
            f"Guía rápida de {agent.NOMBRE_AGENTE} ({agent.NOMBRE_TIENDA}):\n\n"
            "Comandos disponibles:\n"
            "- /start : Reinicia la conversación actual.\n"
            "- /ayuda : Muestra esta guía de uso.\n"
            "- /legal : Descarga nuestros documentos legales y políticas en PDF.\n"
            "- /pedidos <correo> : Consulta tu historial de pedidos.\n\n"
            "Ejemplos de consultas que puedes escribirme:\n"
            "• \"¿Tienen stock de la Laptop Lenovo IdeaPad 15?\"\n"
            "• \"¿Cuál es el precio del Mouse Logitech M185 en soles?\"\n"
            "• \"¿Cuánta garantía tienen las laptops y qué excluye?\"\n"
            "• \"Quiero comprar 1 Mouse Logitech M185\"\n"
            "• \"/pedidos cliente@ejemplo.com\""
        )
        await _enviar_respuesta_larga(update, ayuda)
    except Exception as exc:
        logger.exception("Error en comando /ayuda: %s", type(exc).__name__)
        await _responder_error_seguro(
            update,
            "Disculpa, no pude mostrar la ayuda en este momento. Intenta de nuevo en unos segundos.",
        )


async def comando_pedidos(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Valida el correo indicado en /pedidos <correo> y consulta listar_pedidos sin bloquear."""
    try:
        if update.effective_chat is None:
            return
        chat_id = update.effective_chat.id

        correo = " ".join(context.args).strip() if getattr(context, "args", None) else ""
        if not correo or not _PATRON_EMAIL.match(correo):
            await _enviar_respuesta_larga(
                update,
                "Por favor, indica un correo válido junto al comando.\n"
                "Ejemplo: /pedidos cliente@ejemplo.com",
            )
            return

        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        resultado = await asyncio.to_thread(listar_pedidos, correo)
        resultado_lima = agent.convertir_utc_a_lima(resultado)
        await _enviar_respuesta_larga(update, resultado_lima)
    except Exception as exc:
        logger.exception("Error en comando /pedidos: %s", type(exc).__name__)
        await _responder_error_seguro(
            update,
            "Lo siento, ocurrió un inconveniente al consultar tus pedidos. Intenta nuevamente en unos segundos.",
        )


async def manejar_mensaje_texto(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Procesa mensajes de texto enviando TYPING y ejecutando agent.responder en hilo separado."""
    try:
        if update.effective_chat is None or update.effective_message is None:
            return

        chat_id = update.effective_chat.id
        texto = (update.effective_message.text or "").strip()
        if not texto:
            await _enviar_respuesta_larga(
                update,
                f"Hola, soy {agent.NOMBRE_AGENTE}. Escríbeme tu consulta sobre productos o pedidos de {agent.NOMBRE_TIENDA}.",
            )
            return

        await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        respuesta = await asyncio.to_thread(agent.responder, chat_id, texto)
        await _enviar_respuesta_larga(update, respuesta)
    except Exception as exc:
        logger.exception("Error procesando mensaje de texto: %s", type(exc).__name__)
        await _responder_error_seguro(
            update,
            f"Disculpa, {agent.NOMBRE_AGENTE} tuvo un inconveniente temporal al procesar tu mensaje. "
            "Por favor, intenta nuevamente en unos segundos.",
        )


async def manejar_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Manejador global de errores de Telegram: registra en log y responde siempre al usuario."""
    error = getattr(context, "error", None)
    nombre_error = type(error).__name__ if error is not None else "ErrorDesconocido"
    logger.error("Excepción no controlada en Telegram (%s)", nombre_error, exc_info=error)

    if isinstance(update, Update):
        await _responder_error_seguro(
            update,
            "Lo siento, ocurrió un error inesperado al atender tu solicitud. "
            "Por favor, intenta nuevamente en unos momentos.",
        )


async def comando_legal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Muestra los documentos legales y políticas disponibles en PDF mediante botones."""
    try:
        if update.effective_message is None:
            return

        botones = [
            [InlineKeyboardButton(spec.titulo_corto, callback_data=f"legal:{spec.clave}")]
            for spec in DOCUMENTOS_LEGALES
        ]
        botones.append(
            [InlineKeyboardButton("Descargar los 4 documentos PDF", callback_data="legal:todos")]
        )
        await update.effective_message.reply_text(
            "Documentos oficiales y respaldo legal de PixelOrbe (PDF):\n"
            "Selecciona el documento que deseas descargar:",
            reply_markup=InlineKeyboardMarkup(botones),
        )
    except Exception as exc:
        logger.exception("Error en comando /legal: %s", type(exc).__name__)
        await _responder_error_seguro(
            update,
            "Disculpa, no pude mostrar los documentos legales en este momento.",
        )


async def manejar_callback_legal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Envía el o los PDFs legales seleccionados desde los botones de /legal."""
    query = update.callback_query
    if query is None:
        return

    try:
        await query.answer()
        mensaje = query.message
        if mensaje is None:
            return

        datos = (query.data or "").removeprefix("legal:")
        seleccionados = (
            list(DOCUMENTOS_LEGALES)
            if datos == "todos"
            else [spec for spec in DOCUMENTOS_LEGALES if spec.clave == datos]
        )
        if not seleccionados:
            await mensaje.reply_text("No encontré el documento solicitado. Usa /legal nuevamente.")
            return

        if update.effective_chat is not None:
            await context.bot.send_chat_action(
                chat_id=update.effective_chat.id,
                action=ChatAction.UPLOAD_DOCUMENT,
            )

        for spec in seleccionados:
            ruta_pdf = RUTA_PDFS / spec.archivo_pdf
            if not ruta_pdf.exists():
                ruta_pdf = await asyncio.to_thread(generar_pdf_documento, spec)
            with ruta_pdf.open("rb") as archivo_pdf:
                await mensaje.reply_document(
                    document=archivo_pdf,
                    filename=spec.archivo_pdf,
                    caption=f"{spec.titulo_corto} ({spec.codigo}) — PixelOrbe",
                )
    except Exception as exc:
        logger.exception("Error enviando PDF legal: %s", type(exc).__name__)
        await _responder_error_seguro(
            update,
            "Ocurrió un inconveniente al enviar el documento PDF. Intenta nuevamente.",
        )


async def _registrar_comandos_menu(aplicacion: Application) -> None:
    """Registra los comandos visibles en el menú '/' de Telegram al iniciar el bot."""
    try:
        await aplicacion.bot.set_my_commands(
            [
                BotCommand("start", "Reinicia la conversación y presenta a PixAI"),
                BotCommand("ayuda", "Muestra la guía de uso y ejemplos"),
                BotCommand("legal", "Descarga políticas y respaldo legal en PDF"),
                BotCommand("pedidos", "Consulta tus pedidos por correo"),
            ]
        )
    except Exception as exc:
        logger.warning("No se pudo registrar el menú de comandos en Telegram: %s", type(exc).__name__)


def construir_aplicacion(token: str | None = None) -> Application:
    """Construye y configura la instancia Application de python-telegram-bot v20+."""
    configurar_logging()
    token_final = (token if token is not None else os.getenv("TELEGRAM_TOKEN", "")).strip()
    if not token_final:
        raise ValueError("Falta configurar TELEGRAM_TOKEN en el archivo .env.")

    aplicacion = (
        Application.builder()
        .token(token_final)
        .post_init(_registrar_comandos_menu)
        .build()
    )
    aplicacion.add_handler(CommandHandler("start", comando_start))
    aplicacion.add_handler(CommandHandler("ayuda", comando_ayuda))
    aplicacion.add_handler(CommandHandler("legal", comando_legal))
    aplicacion.add_handler(CommandHandler("politicas", comando_legal))
    aplicacion.add_handler(CommandHandler("pedidos", comando_pedidos))
    aplicacion.add_handler(CallbackQueryHandler(manejar_callback_legal, pattern=r"^legal:"))
    aplicacion.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, manejar_mensaje_texto))
    aplicacion.add_error_handler(manejar_error)
    return aplicacion


def main() -> None:
    """Punto de entrada principal para iniciar el bot de Telegram de PixelOrbe."""
    configurar_logging()
    token = os.getenv("TELEGRAM_TOKEN", "").strip()
    if not token:
        mensaje = (
            "Error de configuración: falta la variable TELEGRAM_TOKEN en el archivo .env. "
            "Agrega un token válido de @BotFather antes de iniciar el bot."
        )
        logger.error(mensaje)
        print(mensaje)
        return

    agent.precargar_rag()
    logger.info("Iniciando bot de Telegram de %s (%s).", agent.NOMBRE_TIENDA, agent.NOMBRE_AGENTE)

    try:
        aplicacion = construir_aplicacion(token=token)
        aplicacion.run_polling(allowed_updates=Update.ALL_TYPES)
    except Exception as exc:
        logger.exception("El bot de Telegram se detuvo por un error: %s", type(exc).__name__)
        print(f"No se pudo iniciar el bot de Telegram ({type(exc).__name__}). Revisa logs/bot.log.")


if __name__ == "__main__":
    main()
