"""Herramientas externas de PixelOrbe: tipo de cambio (API) y envío de correo (SMTP)."""

from datetime import datetime
from email.message import EmailMessage
from html import escape
import logging
import os
from pathlib import Path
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
RUTA_LOGO = Path(__file__).resolve().parent / "assets" / "logo_pixelorbe.jpg"
CID_LOGO = "logo_pixelorbe"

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


def construir_html_confirmacion_pedido(
    cliente: str,
    id_pedido: str | int,
    producto: str,
    cantidad: str | int,
    total_usd: str,
    nombre_tienda: str = "PixelOrbe",
    con_logo: bool = True,
) -> str:
    """Genera una plantilla HTML corporativa para la confirmación de pedido de PixelOrbe."""
    bloque_logo = (
        f'<img src="cid:{CID_LOGO}" alt="{escape(nombre_tienda)}" '
        'width="190" style="display:block;max-width:190px;height:auto;border:0;" />'
        if con_logo
        else f'<span style="font-size:22px;font-weight:700;color:#0D2545;">{escape(nombre_tienda)}</span>'
    )

    return f"""\
<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Confirmación de pedido #{escape(str(id_pedido))} - {escape(nombre_tienda)}</title>
</head>
<body style="margin:0;padding:0;background-color:#F1F5F9;font-family:Arial,Helvetica,sans-serif;color:#1F2937;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#F1F5F9;padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellspacing="0" cellpadding="0" border="0" style="max-width:600px;width:100%;background-color:#FFFFFF;border-radius:10px;overflow:hidden;border:1px solid #E2E8F0;">
          <!-- Encabezado con logo -->
          <tr>
            <td style="background-color:#FFFFFF;padding:20px 28px;border-bottom:3px solid #00B4E6;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                <tr>
                  <td align="left" valign="middle">{bloque_logo}</td>
                  <td align="right" valign="middle" style="font-size:12px;color:#0D2545;font-weight:700;letter-spacing:0.6px;">
                    ORDEN #{escape(str(id_pedido))}<br />
                    <span style="font-weight:400;color:#64748B;">Comercio Electrónico</span>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Banner de estado -->
          <tr>
            <td style="background-color:#0D2545;padding:18px 28px;color:#FFFFFF;">
              <h1 style="margin:0;font-size:20px;line-height:1.3;font-weight:700;color:#FFFFFF;">
                ¡Gracias por tu pedido, {escape(cliente)}!
              </h1>
              <p style="margin:6px 0 0 0;font-size:13px;line-height:1.5;color:#CBD5E1;">
                Hemos registrado tu solicitud en {escape(nombre_tienda)} y reservado temporalmente tu stock.
              </p>
            </td>
          </tr>

          <!-- Detalle del pedido -->
          <tr>
            <td style="padding:24px 28px 16px 28px;">
              <p style="margin:0 0 12px 0;font-size:14px;font-weight:700;color:#0D2545;text-transform:uppercase;letter-spacing:0.4px;">
                Resumen del pedido
              </p>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="border-collapse:collapse;border:1px solid #CBD5E1;border-radius:6px;">
                <tr style="background-color:#EEF8FC;">
                  <td style="padding:10px 14px;font-size:13px;color:#0D2545;font-weight:700;border-bottom:1px solid #CBD5E1;">Número de pedido</td>
                  <td align="right" style="padding:10px 14px;font-size:13px;color:#0D2545;font-weight:700;border-bottom:1px solid #CBD5E1;">#{escape(str(id_pedido))}</td>
                </tr>
                <tr>
                  <td style="padding:10px 14px;font-size:13px;color:#475569;border-bottom:1px solid #E2E8F0;">Producto</td>
                  <td align="right" style="padding:10px 14px;font-size:13px;color:#1F2937;font-weight:600;border-bottom:1px solid #E2E8F0;">{escape(str(producto))}</td>
                </tr>
                <tr>
                  <td style="padding:10px 14px;font-size:13px;color:#475569;border-bottom:1px solid #E2E8F0;">Cantidad</td>
                  <td align="right" style="padding:10px 14px;font-size:13px;color:#1F2937;font-weight:600;border-bottom:1px solid #E2E8F0;">{escape(str(cantidad))} unidad(es)</td>
                </tr>
                <tr>
                  <td style="padding:10px 14px;font-size:13px;color:#475569;border-bottom:1px solid #E2E8F0;">Total oficial</td>
                  <td align="right" style="padding:10px 14px;font-size:15px;color:#0D2545;font-weight:700;border-bottom:1px solid #E2E8F0;">{escape(str(total_usd))}</td>
                </tr>
                <tr>
                  <td style="padding:10px 14px;font-size:13px;color:#475569;">Estado actual</td>
                  <td align="right" style="padding:10px 14px;font-size:13px;">
                    <span style="display:inline-block;padding:3px 10px;background-color:#FEF3C7;color:#92400E;border-radius:12px;font-weight:700;font-size:12px;">
                      Pendiente de pago
                    </span>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Instrucciones de pago -->
          <tr>
            <td style="padding:8px 28px 22px 28px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#EEF8FC;border-left:4px solid #00B4E6;border-radius:4px;">
                <tr>
                  <td style="padding:14px 16px;font-size:13px;line-height:1.55;color:#1F2937;">
                    <strong style="color:#0D2545;">Siguientes pasos para completar tu compra:</strong><br />
                    • Puedes abonar en <strong>USD</strong> o su equivalente en <strong>PEN</strong> al tipo de cambio referencial del día.<br />
                    • Medios disponibles: transferencia bancaria (<strong>BCP, Interbank, BBVA, Scotiabank</strong>), tarjetas (<strong>Visa, Mastercard, Amex</strong>) o <strong>Yape / Plin</strong>.<br />
                    • Envía tu constancia de pago indicando el número de orden <strong>#{escape(str(id_pedido))}</strong> a <a href="mailto:soporte@pixelorbe.pe" style="color:#0D2545;font-weight:700;text-decoration:none;">soporte@pixelorbe.pe</a>.<br />
                    • El stock se reserva durante <strong>24 horas</strong> desde el registro de la orden.
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Pie corporativo -->
          <tr>
            <td style="background-color:#F8FAFC;padding:16px 28px;border-top:1px solid #E2E8F0;font-size:11.5px;line-height:1.5;color:#64748B;text-align:center;">
              <strong style="color:#0D2545;">{escape(nombre_tienda)}</strong> · Tecnología y Electrónica en Perú<br />
              Soporte y garantías: soporte@pixelorbe.pe · WhatsApp: +51 987 654 321<br />
              Este correo es una constancia automática de tu registro de orden.
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def _construir_mensaje_correo(
    remitente: str,
    destinatario: str,
    asunto: str,
    cuerpo: str,
    cuerpo_html: str | None = None,
    ruta_logo: Path | None = None,
) -> EmailMessage:
    """Construye un objeto EmailMessage en UTF-8 (texto plano o HTML con logo embebido)."""
    mensaje = EmailMessage()
    mensaje["From"] = remitente
    mensaje["To"] = destinatario
    mensaje["Subject"] = asunto
    mensaje.set_content(cuerpo, charset="utf-8")

    if cuerpo_html:
        mensaje.add_alternative(cuerpo_html, subtype="html", charset="utf-8")
        if ruta_logo is not None and ruta_logo.exists():
            parte_html = mensaje.get_payload()[-1]
            parte_html.add_related(
                ruta_logo.read_bytes(),
                maintype="image",
                subtype="jpeg",
                cid=f"<{CID_LOGO}>",
                filename=ruta_logo.name,
            )

    return mensaje


def enviar_correo(
    destinatario: str,
    asunto: str,
    cuerpo: str,
    cuerpo_html: str | None = None,
    adjuntar_logo: bool = False,
) -> str:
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

    ruta_logo = RUTA_LOGO if adjuntar_logo else None
    mensaje = _construir_mensaje_correo(
        smtp_user,
        destino_limpio,
        asunto_limpio,
        cuerpo_limpio,
        cuerpo_html=cuerpo_html,
        ruta_logo=ruta_logo,
    )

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
