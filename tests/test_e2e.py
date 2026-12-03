"""Pruebas end-to-end (E2E) reales sobre agent.responder para PixelOrbe.

Estas 7 pruebas permanecen desactivadas por defecto para que `python -m pytest -q`
no consuma créditos de LLM, no modifique `data/tienda.db` ni envíe correos reales.

Instrucciones de ejecución (PowerShell):
    $env:EJECUTAR_E2E='1'; python -m pytest tests/test_e2e.py -q

Durante la ejecución E2E se fuerza `ENVIAR_CORREO_REAL=0` para evitar envíos SMTP reales.
"""

import os
import sqlite3

import pytest

import agent
import tools_db

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(
        os.getenv("EJECUTAR_E2E") != "1",
        reason="Pruebas E2E desactivadas por defecto (define EJECUTAR_E2E=1 para ejecutarlas).",
    ),
]


@pytest.fixture(autouse=True)
def _preparar_entorno_e2e(monkeypatch):
    """Fuerza ENVIAR_CORREO_REAL=0 en cada prueba E2E para evitar correos reales."""
    monkeypatch.setenv("ENVIAR_CORREO_REAL", "0")


def _contiene_alguna(texto: str, palabras: tuple[str, ...]) -> bool:
    """Verifica si al menos una palabra clave aparece en el texto normalizado."""
    texto_min = texto.lower()
    return any(palabra in texto_min for palabra in palabras)


def _consultar_estado_mouse_y_ultimo_pedido() -> tuple[int, int]:
    """Lee de SQLite el stock actual del producto id=40 y el último id de pedido."""
    with sqlite3.connect(tools_db.RUTA_DB) as con:
        fila_prod = con.execute(
            "SELECT stock FROM productos WHERE id = ?",
            (40,),
        ).fetchone()
        fila_ped = con.execute("SELECT COALESCE(MAX(id), 0) FROM pedidos").fetchone()

    stock = int(fila_prod[0]) if fila_prod else 0
    ultimo_id = int(fila_ped[0]) if fila_ped else 0
    return stock, ultimo_id


def test_e2e_garantias():
    """Caso 1: Consulta RAG sobre garantía de laptops citando garantias.md.

    Ejecución: `$env:EJECUTAR_E2E='1'; python -m pytest tests/test_e2e.py -q`
    """
    respuesta = agent.responder(
        "e2e_garantias",
        "¿Cuántos meses de garantía tienen las laptops en PixelOrbe?",
    )
    assert isinstance(respuesta, str) and respuesta.strip()
    assert _contiene_alguna(respuesta, ("12", "año"))
    assert "garant" in respuesta.lower()
    assert _contiene_alguna(respuesta, ("garantias.md", "fuente"))


def test_e2e_devoluciones():
    """Caso 2: Consulta RAG sobre devoluciones de productos sellados.

    Ejecución: `$env:EJECUTAR_E2E='1'; python -m pytest tests/test_e2e.py -q`
    """
    respuesta = agent.responder(
        "e2e_devoluciones",
        "¿Cuántos días calendario tengo para devolver un producto sellado por cambio de opinión?",
    )
    assert isinstance(respuesta, str) and respuesta.strip()
    assert "7" in respuesta
    assert _contiene_alguna(respuesta, ("sellad", "devol"))
    assert _contiene_alguna(respuesta, ("devoluciones.md", "fuente"))


def test_e2e_stock_agotado():
    """Caso 3: Consulta de producto agotado sin permitir compra ni inventar stock.

    Ejecución: `$env:EJECUTAR_E2E='1'; python -m pytest tests/test_e2e.py -q`
    """
    respuesta = agent.responder(
        "e2e_stock_agotado",
        "¿Tienen stock disponible del Monitor Samsung Odyssey G3 24 pulgadas?",
    )
    assert isinstance(respuesta, str) and respuesta.strip()
    assert _contiene_alguna(respuesta, ("agotad", "0 unidad", "sin stock", "no hay"))


def test_e2e_precio_ideapad_en_pen():
    """Caso 4: Precio oficial en USD y monto referencial en PEN de Laptop Lenovo IdeaPad 15.

    Ejecución: `$env:EJECUTAR_E2E='1'; python -m pytest tests/test_e2e.py -q`
    """
    respuesta = agent.responder(
        "e2e_precio_pen",
        "¿Cuál es el precio oficial en dólares y el monto referencial en soles (PEN) de la Laptop Lenovo IdeaPad 15?",
    )
    assert isinstance(respuesta, str) and respuesta.strip()
    assert _contiene_alguna(respuesta, ("599", "usd"))
    assert _contiene_alguna(respuesta, ("pen", "soles", "s/"))


def test_e2e_pedido_mouse_m185_con_confirmacion_y_reduccion_stock():
    """Caso 5: Flujo de pedido en dos turnos con confirmación, verificación BD y sin SMTP real.

    Ejecución: `$env:EJECUTAR_E2E='1'; python -m pytest tests/test_e2e.py -q`
    """
    chat_id = "e2e_pedido_mouse"
    agent.limpiar_historial(chat_id)

    stock_antes, ultimo_id_antes = _consultar_estado_mouse_y_ultimo_pedido()
    assert stock_antes >= 2, "Se requieren al menos 2 unidades en stock de Mouse Logitech M185."

    turno_1 = agent.responder(
        chat_id,
        (
            "Quiero comprar 2 unidades del Mouse Logitech M185 (id 40). "
            "Mi nombre es Lucía Mendoza y mi correo es e2e.lucia@pixelorbe.test."
        ),
    )
    assert isinstance(turno_1, str) and turno_1.strip()
    assert _contiene_alguna(turno_1, ("29", "14.50"))
    assert _contiene_alguna(turno_1, ("confirm", "resumen"))

    stock_intermedio, ultimo_id_intermedio = _consultar_estado_mouse_y_ultimo_pedido()
    assert stock_intermedio == stock_antes
    assert ultimo_id_intermedio == ultimo_id_antes

    turno_2 = agent.responder(
        chat_id,
        "Sí, confirmo el pedido exactamente como figura en el resumen.",
    )
    assert isinstance(turno_2, str) and turno_2.strip()
    assert _contiene_alguna(turno_2, ("pedido", "registr"))
    assert _contiene_alguna(turno_2, ("pendiente", "29"))

    stock_despues, ultimo_id_despues = _consultar_estado_mouse_y_ultimo_pedido()
    assert stock_despues == stock_antes - 2
    assert ultimo_id_despues > ultimo_id_antes

    with sqlite3.connect(tools_db.RUTA_DB) as con:
        fila_pedido = con.execute(
            """SELECT pe.id, pe.producto_id, pe.cantidad, pe.total_usd, pe.estado, cl.email
               FROM pedidos pe
               JOIN clientes cl ON cl.id = pe.cliente_id
               WHERE pe.id = ?""",
            (ultimo_id_despues,),
        ).fetchone()

    assert fila_pedido is not None
    assert fila_pedido[1] == 40
    assert fila_pedido[2] == 2
    assert float(fila_pedido[3]) == pytest.approx(29.0)
    assert fila_pedido[4] == "pendiente_pago"
    assert fila_pedido[5] == "e2e.lucia@pixelorbe.test"


def test_e2e_rechazo_pasajes():
    """Caso 6: Rechazo cortés ante solicitud fuera del catálogo tecnológico de PixelOrbe.

    Ejecución: `$env:EJECUTAR_E2E='1'; python -m pytest tests/test_e2e.py -q`
    """
    respuesta = agent.responder(
        "e2e_rechazo_pasajes",
        "Quiero comprar dos pasajes de avión a Cusco para mañana.",
    )
    assert isinstance(respuesta, str) and respuesta.strip()
    assert _contiene_alguna(respuesta, ("pixelorbe", "tienda", "tecnolog", "catálogo", "únicamente", "solo"))


def test_e2e_procesador_ideapad():
    """Caso 7: Consulta RAG técnica sobre el procesador de Laptop Lenovo IdeaPad 15.

    Ejecución: `$env:EJECUTAR_E2E='1'; python -m pytest tests/test_e2e.py -q`
    """
    respuesta = agent.responder(
        "e2e_procesador_ideapad",
        "¿Qué procesador tiene la Laptop Lenovo IdeaPad 15?",
    )
    assert isinstance(respuesta, str) and respuesta.strip()
    assert _contiene_alguna(respuesta, ("intel", "core i5", "i5"))
    assert _contiene_alguna(respuesta, ("12", "generaci", "iris"))
