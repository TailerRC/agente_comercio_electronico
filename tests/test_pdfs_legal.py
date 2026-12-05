"""Pruebas unitarias para la generación de PDFs legales y el comando /legal en bot.py."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import bot
from generar_pdfs import DOCUMENTOS_LEGALES, generar_todos_los_pdfs


def test_generar_todos_los_pdfs_en_tmp(tmp_path):
    """Genera los 4 PDFs formales y verifica que sean archivos PDF válidos no vacíos."""
    generados = generar_todos_los_pdfs(ruta_pdfs=tmp_path)
    assert len(generados) == len(DOCUMENTOS_LEGALES) == 4
    for ruta in generados:
        assert ruta.exists()
        contenido = ruta.read_bytes()
        assert contenido.startswith(b"%PDF-")
        assert len(contenido) > 10_000


def test_comando_legal_muestra_botones():
    """Verifica que /legal muestre los botones de los 4 PDFs y la opción 'todos'."""
    mensaje = SimpleNamespace(reply_text=AsyncMock())
    update = SimpleNamespace(effective_message=mensaje)
    context = SimpleNamespace()

    asyncio.run(bot.comando_legal(update, context))

    mensaje.reply_text.assert_awaited_once()
    _, kwargs = mensaje.reply_text.call_args
    teclado = kwargs["reply_markup"].inline_keyboard
    callbacks = [fila[0].callback_data for fila in teclado]
    assert callbacks == [
        "legal:garantias",
        "legal:devoluciones",
        "legal:envios_pagos",
        "legal:faq",
        "legal:todos",
    ]


def test_manejar_callback_legal_envia_pdf(tmp_path, monkeypatch):
    """Verifica que al pulsar un botón de /legal se envíe el PDF correspondiente."""
    generar_todos_los_pdfs(ruta_pdfs=tmp_path)
    monkeypatch.setattr(bot, "RUTA_PDFS", tmp_path)

    mensaje = SimpleNamespace(reply_document=AsyncMock(), reply_text=AsyncMock())
    query = SimpleNamespace(
        data="legal:garantias",
        answer=AsyncMock(),
        message=mensaje,
    )
    update = SimpleNamespace(
        callback_query=query,
        effective_chat=SimpleNamespace(id=12345),
    )
    context = SimpleNamespace(bot=SimpleNamespace(send_chat_action=AsyncMock()))

    asyncio.run(bot.manejar_callback_legal(update, context))

    query.answer.assert_awaited_once()
    mensaje.reply_document.assert_awaited_once()
    _, kwargs = mensaje.reply_document.call_args
    assert kwargs["filename"] == "PixelOrbe_Politica_Garantias.pdf"
