"""Herramientas externas de PixelOrbe: tipo de cambio (API) y envío de correo (SMTP)."""

from datetime import datetime
from email.message import EmailMessage
import logging
import os
import re
import smtplib
import time

from dotenv import load_dotenv
import requests

load_dotenv()

logger = logging.getLogger(__name__)

URL_TIPO_CAMBIO = "https://open.er-api.com/v6/latest/USD"
TIMEOUT_API_SEGUNDOS = 5
TIMEOUT_SMTP_SEGUNDOS = 10
CACHE_TTL_SEGUNDOS = 3600

_PATRON_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Caché en memoria: {moneda_destino: (tasa, instante_monotonic, hora_legible)}
_CACHE_TASA: dict[str, tuple[float, float, str]] = {}


def _formatear_respuesta_tasa(moneda: str, tasa: float, hora: str, desde_cache: bool) -> str:
    """Construye el mensaje en español para una tasa de cambio consultada o en caché."""
    origen = f" (valor desde caché de las {hora})" if desde_cache else f" (actualizado a las {hora})"
    return (
        f"Tipo de cambio referencial: 1 USD = {tasa:.4f} {moneda}{origen}. "
        "Nota: los precios oficiales de PixelOrbe se mantienen en USD."
    )


def _obtener_tasa_cache(moneda: str) -> tuple[float, float, str] | None:
    """Obtiene la entrada almacenada en caché para una moneda si existe."""
    return _CACHE_TASA.get(moneda)


def _guardar_tasa_cache(moneda: str, tasa: float) -> str:
    """Guarda en caché la tasa vigente junto a su marca temporal y hora legible."""
    hora = datetime.now().strftime("%H:%M:%S")
    _CACHE_TASA[moneda] = (tasa, time.monotonic(), hora)
    return hora


def tipo_de_cambio(moneda_destino: str = "PEN") -> str:
    """Consulta la tasa de cambio referencial desde USD hacia `moneda_destino`.

    Reutiliza caché en memoria dentro del TTL y también como respaldo ante fallos
    de la API externa. Captura toda excepción y retorna siempre `str`.
    """
    if not isinstance(moneda_destino, str) or not moneda_destino.strip():
        return "Por favor, indica un código de moneda válido (por ejemplo, PEN)."

    moneda = moneda_destino.strip().upper()
    entrada_cache = _obtener_tasa_cache(moneda)
    if entrada_cache is not None:
        tasa_cache, instante, hora_cache = entrada_cache
        if (time.monotonic() - instante) < CACHE_TTL_SEGUNDOS:
            return _formatear_respuesta_tasa(moneda, tasa_cache, hora_cache, desde_cache=True)

    try:
        respuesta = requests.get(URL_TIPO_CAMBIO, timeout=TIMEOUT_API_SEGUNDOS)
        respuesta.raise_for_status()
        datos = respuesta.json()
        tasas = datos.get("rates") if isinstance(datos, dict) else None
        if not isinstance(tasas, dict):
            raise ValueError("Formato de respuesta de tipo de cambio inválido.")

        if moneda not in tasas:
            return (
                f"No se encontró la moneda '{moneda}' en el servicio de tipo de cambio. "
                "Verifica el código ISO (por ejemplo, PEN o EUR)."
            )

        tasa = float(tasas[moneda])
        if tasa <= 0:
            raise ValueError("La tasa recibida no es un número positivo.")

        hora = _guardar_tasa_cache(moneda, tasa)
        return _formatear_respuesta_tasa(moneda, tasa, hora, desde_cache=False)
    except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
        logger.warning("No se pudo consultar el tipo de cambio para %s: %s", moneda, type(exc).__name__)
        if entrada_cache is not None:
            tasa_cache, _, hora_cache = entrada_cache
            return _formatear_respuesta_tasa(moneda, tasa_cache, hora_cache, desde_cache=True)
        return (
            f"No fue posible consultar el tipo de cambio hacia {moneda} en este momento. "
            "Los precios oficiales continúan expresados en USD."
        )
    except Exception as exc:
        logger.warning("Error inesperado al consultar tipo de cambio para %s: %s", moneda, type(exc).__name__)
        if entrada_cache is not None:
            tasa_cache, _, hora_cache = entrada_cache
            return _formatear_respuesta_tasa(moneda, tasa_cache, hora_cache, desde_cache=True)
        return (
            f"Ocurrió un inconveniente al obtener el tipo de cambio hacia {moneda}. "
            "Los precios oficiales continúan expresados en USD."
        )


def _construir_mensaje_correo(remitente: str, destinatario: str, asunto: str, cuerpo: str) -> EmailMessage:
    """Construye un objeto EmailMessage en UTF-8 listo para enviarse vía SMTP."""
    mensaje = EmailMessage()
    mensaje["From"] = remitente
    mensaje["To"] = destinatario
    mensaje["Subject"] = asunto
    mensaje.set_content(cuerpo, charset="utf-8")
    return mensaje


def enviar_correo(destinatario: str, asunto: str, cuerpo: str) -> str:
    """Envía un correo electrónico por SMTP STARTTLS usando variables de entorno.

    Respeta `ENVIAR_CORREO_REAL=0` para simular envíos sin abrir conexión SMTP,
    valida el correo destinatario antes de conectar y nunca expone credenciales.
    """
    if not isinstance(destinatario, str) or not _PATRON_EMAIL.match(destinatario.strip()):
        return "El correo electrónico del destinatario no es válido. Verifica la dirección e intenta nuevamente."

    if not isinstance(asunto, str) or not asunto.strip():
        return "El asunto del correo no puede estar vacío."

    if not isinstance(cuerpo, str) or not cuerpo.strip():
        return "El cuerpo del correo no puede estar vacío."

    destino_limpio = destinatario.strip()
    asunto_limpio = asunto.strip()
    cuerpo_limpio = cuerpo.strip()

    if os.getenv("ENVIAR_CORREO_REAL", "1").strip() == "0":
        logger.info("Envío de correo simulado (ENVIAR_CORREO_REAL=0) hacia %s.", destino_limpio)
        return (
            f"Envío de correo simulado (modo ENVIAR_CORREO_REAL=0) para {destino_limpio} "
            f"con asunto «{asunto_limpio}»."
        )

    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port_raw = os.getenv("SMTP_PORT", "").strip()
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "")

    if not smtp_host or not smtp_port_raw or not smtp_user or not smtp_password:
        return (
            "La configuración SMTP está incompleta en el entorno. "
            "No fue posible enviar el correo electrónico en este momento."
        )

    try:
        smtp_port = int(smtp_port_raw)
        if smtp_port <= 0:
            raise ValueError("Puerto SMTP inválido.")
    except ValueError:
        return "El puerto SMTP configurado no es válido. No se pudo enviar el correo electrónico."

    mensaje = _construir_mensaje_correo(smtp_user, destino_limpio, asunto_limpio, cuerpo_limpio)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=TIMEOUT_SMTP_SEGUNDOS) as servidor:
            servidor.ehlo()
            servidor.starttls()
            servidor.ehlo()
            servidor.login(smtp_user, smtp_password)
            servidor.send_message(mensaje)
        logger.info("Correo enviado correctamente hacia %s.", destino_limpio)
        return f"Correo enviado correctamente a {destino_limpio}."
    except smtplib.SMTPException as exc:
        logger.warning("Error SMTP al enviar correo a %s: %s", destino_limpio, type(exc).__name__)
        return (
            f"No se pudo enviar el correo electrónico a {destino_limpio} "
            f"por un error del servidor SMTP ({type(exc).__name__})."
        )
    except (OSError, ValueError) as exc:
        logger.warning("Error de conexión al enviar correo a %s: %s", destino_limpio, type(exc).__name__)
        return (
            f"No se pudo establecer conexión con el servidor de correo ({type(exc).__name__})."
        )
    except Exception as exc:
        logger.warning("Error inesperado al enviar correo a %s: %s", destino_limpio, type(exc).__name__)
        return (
            f"Ocurrió un inconveniente inesperado al enviar el correo ({type(exc).__name__})."
        )
