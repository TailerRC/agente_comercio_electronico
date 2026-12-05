"""Pruebas unitarias con mocks para las herramientas externas de PixelOrbe (tools_ext.py)."""

import logging
import smtplib
from unittest.mock import MagicMock, patch

import pytest
import requests

import tools_ext


@pytest.fixture(autouse=True)
def _limpiar_cache_tipo_cambio():
    """Reinicia la caché en memoria de tipo de cambio antes y después de cada prueba."""
    for nombre_attr in ("_CACHE_TASA", "_CACHE_CAMBIO", "_cache_tasas"):
        cache = getattr(tools_ext, nombre_attr, None)
        if isinstance(cache, dict):
            cache.clear()
    yield
    for nombre_attr in ("_CACHE_TASA", "_CACHE_CAMBIO", "_cache_tasas"):
        cache = getattr(tools_ext, nombre_attr, None)
        if isinstance(cache, dict):
            cache.clear()


def _configurar_entorno_smtp(monkeypatch, enviar_real: str = "1") -> None:
    """Configura variables SMTP simuladas de prueba sin credenciales reales."""
    monkeypatch.setenv("SMTP_HOST", "smtp.ejemplo.test")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "tienda@pixelorbe.pe")
    monkeypatch.setenv("SMTP_PASSWORD", "clave-simulada-no-real")
    monkeypatch.setenv("ENVIAR_CORREO_REAL", enviar_real)


def test_tipo_de_cambio_exito_con_timeout_5():
    """Consulta la tasa USD->PEN con timeout=5 y devuelve una respuesta textual clara."""
    respuesta_mock = MagicMock()
    respuesta_mock.status_code = 200
    respuesta_mock.raise_for_status = MagicMock()
    respuesta_mock.json.return_value = {
        "result": "success",
        "base_code": "USD",
        "rates": {"PEN": 3.75, "EUR": 0.92},
    }

    with patch("requests.get", return_value=respuesta_mock) as mock_get:
        resultado = tools_ext.tipo_de_cambio()

    mock_get.assert_called_once_with(
        "https://open.er-api.com/v6/latest/USD",
        timeout=5,
    )
    assert isinstance(resultado, str)
    assert "PEN" in resultado
    assert "3.75" in resultado


def test_tipo_de_cambio_reutiliza_cache_ante_caida_posterior():
    """Reutiliza la tasa almacenada en caché si una consulta posterior ocurre o falla la red."""
    respuesta_ok = MagicMock()
    respuesta_ok.status_code = 200
    respuesta_ok.raise_for_status = MagicMock()
    respuesta_ok.json.return_value = {
        "result": "success",
        "base_code": "USD",
        "rates": {"PEN": 3.78},
    }

    with patch(
        "requests.get",
        side_effect=[respuesta_ok, requests.Timeout("Tiempo de espera agotado")],
    ) as mock_get:
        primera = tools_ext.tipo_de_cambio("PEN")
        segunda = tools_ext.tipo_de_cambio(" pen ")

    assert mock_get.call_count == 1
    assert isinstance(primera, str) and "3.78" in primera
    assert isinstance(segunda, str) and "3.78" in segunda
    assert "PEN" in segunda


def test_tipo_de_cambio_falla_sin_cache_retorna_mensaje_claro():
    """Cuando la API falla sin caché previa, captura la excepción y responde en español."""
    with patch("requests.get", side_effect=requests.Timeout("Timeout simulado")):
        resultado = tools_ext.tipo_de_cambio("PEN")

    assert isinstance(resultado, str)
    assert resultado.strip() != ""
    texto = resultado.lower()
    assert any(palabra in texto for palabra in ("no ", "error", "inconveniente", "disponible", "cambio"))


def test_tipo_de_cambio_moneda_inexistente_sin_excepcion():
    """Si la moneda destino no existe en la respuesta, retorna aviso amigable sin fallar."""
    respuesta_ok = MagicMock()
    respuesta_ok.status_code = 200
    respuesta_ok.raise_for_status = MagicMock()
    respuesta_ok.json.return_value = {
        "result": "success",
        "base_code": "USD",
        "rates": {"PEN": 3.75},
    }

    with patch("requests.get", return_value=respuesta_ok):
        resultado = tools_ext.tipo_de_cambio("XYZ")

    assert isinstance(resultado, str)
    assert "XYZ" in resultado
    assert any(palabra in resultado.lower() for palabra in ("no", "encontr", "disponible", "válid"))


def test_enviar_correo_email_invalido_no_abre_smtp(monkeypatch):
    """Un destinatario con formato inválido se rechaza sin abrir conexión SMTP."""
    _configurar_entorno_smtp(monkeypatch, enviar_real="1")

    with patch("smtplib.SMTP") as mock_smtp:
        res_invalido = tools_ext.enviar_correo(
            "correo-sin-arroba",
            "Confirmación de pedido",
            "Resumen de compra",
        )
        res_vacio = tools_ext.enviar_correo("", "Asunto", "Cuerpo")

    mock_smtp.assert_not_called()
    assert isinstance(res_invalido, str) and "correo" in res_invalido.lower()
    assert isinstance(res_vacio, str) and res_vacio.strip() != ""


def test_enviar_correo_starttls_login_y_send_message_con_mocks(monkeypatch):
    """Envía el correo usando SMTP STARTTLS, login con variables .env y send_message."""
    _configurar_entorno_smtp(monkeypatch, enviar_real="1")

    with patch("smtplib.SMTP") as mock_smtp:
        servidor = mock_smtp.return_value
        mock_smtp.return_value.__enter__.return_value = servidor

        resultado = tools_ext.enviar_correo(
            "cliente@ejemplo.com",
            "Confirmación de pedido #101 - PixelOrbe",
            "Estado: pendiente_pago\nTotal: USD 120.00",
        )

    mock_smtp.assert_called_once()
    args, _kwargs = mock_smtp.call_args
    assert args[0] == "smtp.ejemplo.test"
    assert int(args[1]) == 587
    servidor.starttls.assert_called_once()
    servidor.login.assert_called_once_with("tienda@pixelorbe.pe", "clave-simulada-no-real")
    servidor.send_message.assert_called_once()

    mensaje_enviado = servidor.send_message.call_args.args[0]
    assert mensaje_enviado["To"] == "cliente@ejemplo.com"
    assert "pendiente_pago" in mensaje_enviado.get_content()
    assert isinstance(resultado, str)
    assert "clave-simulada-no-real" not in resultado
    assert "cliente@ejemplo.com" in resultado or "envi" in resultado.lower()


def test_enviar_correo_captura_smtp_exception_sin_exponer_claves(monkeypatch, caplog):
    """Captura SMTPException devolviendo str claro y nunca expone SMTP_PASSWORD en logs."""
    _configurar_entorno_smtp(monkeypatch, enviar_real="1")
    caplog.set_level(logging.DEBUG)

    with patch("smtplib.SMTP") as mock_smtp:
        servidor = mock_smtp.return_value
        mock_smtp.return_value.__enter__.return_value = servidor
        servidor.login.side_effect = smtplib.SMTPAuthenticationError(
            535, b"Fallo de autenticacion"
        )

        resultado = tools_ext.enviar_correo(
            "cliente@ejemplo.com",
            "Confirmación de pedido #102",
            "Estado: pendiente_pago | Total: USD 85.00",
        )

    assert isinstance(resultado, str)
    assert resultado.strip() != ""
    assert "clave-simulada-no-real" not in resultado
    assert "clave-simulada-no-real" not in caplog.text
    assert any(palabra in resultado.lower() for palabra in ("error", "no ", "pudo", "correo"))


def test_enviar_correo_desactivado_en_colab_sin_envio_real(monkeypatch):
    """Con ENVIAR_CORREO_REAL=0 no abre conexión SMTP y retorna confirmación simulada."""
    _configurar_entorno_smtp(monkeypatch, enviar_real="0")

    with patch("smtplib.SMTP") as mock_smtp:
        resultado = tools_ext.enviar_correo(
            "cliente@ejemplo.com",
            "Confirmación de pedido #103",
            "Estado: pendiente_pago\nTotal: USD 210.00",
        )

    mock_smtp.assert_not_called()
    assert isinstance(resultado, str)
    assert resultado.strip() != ""
    assert "clave-simulada-no-real" not in resultado
    assert any(palabra in resultado.lower() for palabra in ("simul", "desactiv", "omit", "modo"))
