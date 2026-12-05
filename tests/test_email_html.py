"""Pruebas unitarias para el formato HTML corporativo del correo con logo embebido."""

from unittest.mock import patch

import tools_ext


def test_construir_html_confirmacion_pedido_incluye_datos_y_logo():
    """Verifica que la plantilla HTML contenga el resumen del pedido y referencia CID al logo."""
    html = tools_ext.construir_html_confirmacion_pedido(
        cliente="Lucía Mendoza",
        id_pedido=42,
        producto="Mouse Logitech M185",
        cantidad=2,
        total_usd="USD 29.00",
    )
    assert "cid:logo_pixelorbe" in html
    assert "#42" in html
    assert "Lucía Mendoza" in html
    assert "Mouse Logitech M185" in html
    assert "USD 29.00" in html
    assert "Pendiente de pago" in html


def test_enviar_correo_html_con_logo_embebido(monkeypatch):
    """Verifica que enviar_correo adjunte HTML y el logo JPEG como recurso inline."""
    monkeypatch.setenv("ENVIAR_CORREO_REAL", "1")
    monkeypatch.setenv("SMTP_HOST", "smtp.ejemplo.test")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "tienda@pixelorbe.pe")
    monkeypatch.setenv("SMTP_PASSWORD", "clave-simulada")

    html = tools_ext.construir_html_confirmacion_pedido(
        cliente="Carlos Ruiz",
        id_pedido=77,
        producto="Laptop Lenovo IdeaPad 15",
        cantidad=1,
        total_usd="USD 549.00",
    )

    with patch("smtplib.SMTP") as mock_smtp:
        servidor = mock_smtp.return_value
        mock_smtp.return_value.__enter__.return_value = servidor

        resultado = tools_ext.enviar_correo(
            "cliente@ejemplo.com",
            "Confirmación de pedido #77 - PixelOrbe",
            "Pedido #77 registrado.",
            cuerpo_html=html,
            adjuntar_logo=True,
        )

    assert "Correo enviado correctamente" in resultado
    mensaje = servidor.send_message.call_args.args[0]
    assert mensaje.get_content_type() == "multipart/alternative"

    tipos = [parte.get_content_type() for parte in mensaje.walk()]
    assert "text/plain" in tipos
    assert "text/html" in tipos
    assert "image/jpeg" in tipos
