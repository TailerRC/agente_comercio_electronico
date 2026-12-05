"""Pruebas unitarias de estructura y flujo de agent.py sin consumir créditos de API."""

from types import SimpleNamespace

import agent


def _respuesta_texto(contenido: str):
    """Construye una respuesta simulada de OpenAI Chat Completions con texto."""
    msg = SimpleNamespace(content=contenido, tool_calls=None)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def _respuesta_tool(call_id: str, nombre: str, argumentos_json: str):
    """Construye una respuesta simulada de OpenAI solicitando una llamada a tool."""
    tc = SimpleNamespace(
        id=call_id,
        type="function",
        function=SimpleNamespace(name=nombre, arguments=argumentos_json),
    )
    msg = SimpleNamespace(content="", tool_calls=[tc])
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def _cliente_falso(secuencia_respuestas):
    """Crea un cliente LLM simulado que entrega respuestas en secuencia y registra llamadas."""
    llamadas = []
    iterador = iter(secuencia_respuestas)

    def _create(**kwargs):
        llamadas.append(kwargs)
        siguiente = next(iterador)
        if isinstance(siguiente, Exception):
            raise siguiente
        return siguiente

    chat = SimpleNamespace(completions=SimpleNamespace(create=_create))
    return SimpleNamespace(chat=chat, llamadas=llamadas)


def test_estructura_tools_y_funcs_centralizada():
    nombres_tools = [t["function"]["name"] for t in agent.TOOLS]
    esperados = {
        "consultar_stock",
        "consultar_precio",
        "registrar_pedido",
        "listar_pedidos",
        "registrar_pago",
        "consultar_estado_pedido",
        "cancelar_pedido",
        "listar_categorias",
        "productos_por_categoria",
        "buscar_documentos",
        "tipo_de_cambio",
        "enviar_correo",
    }
    assert set(nombres_tools) == esperados
    assert set(agent.FUNCS.keys()) == esperados
    for nombre in esperados:
        assert callable(agent.FUNCS[nombre])

    esquema_pedido = next(
        t["function"] for t in agent.TOOLS if t["function"]["name"] == "registrar_pedido"
    )
    props = esquema_pedido["parameters"]["properties"]
    assert set(esquema_pedido["parameters"]["required"]) == {
        "cliente",
        "email",
        "producto_id",
        "cantidad",
    }
    assert props["producto_id"]["type"] == "integer"
    assert props["cantidad"]["type"] == "integer"


def test_system_prompt_cumple_reglas_fase_2(monkeypatch):
    prompt_con_correo = agent.construir_system_prompt()
    assert agent.NOMBRE_AGENTE in prompt_con_correo
    assert agent.NOMBRE_TIENDA in prompt_con_correo
    assert "PROHIBIDO inventar" in prompt_con_correo
    assert "[Fuente:" not in prompt_con_correo
    assert "según la información de PixelOrbe" in prompt_con_correo
    assert "PROHIBIDO usar Markdown visible" in prompt_con_correo
    assert "no utilices **, *, `" in prompt_con_correo
    assert "IDs internos de productos" in prompt_con_correo
    assert "confirmación explícita" in prompt_con_correo
    assert "precio unitario" in prompt_con_correo
    for etiqueta in ("Producto", "Cantidad", "Precio unitario", "Total", "Cliente"):
        assert etiqueta in prompt_con_correo
    assert "registrar_pedido" in prompt_con_correo
    assert "NUNCA afirmes que se envió un correo" not in prompt_con_correo
    assert "pendiente de pago" in prompt_con_correo
    assert "pendiente_pago" not in prompt_con_correo
    assert "tipo_de_cambio" in prompt_con_correo
    assert "1 USD = X PEN" in prompt_con_correo
    assert "S/" in prompt_con_correo
    assert "referencial" in prompt_con_correo

    monkeypatch.delitem(agent.FUNCS, "enviar_correo", raising=False)
    prompt_sin_correo = agent.construir_system_prompt()
    assert "NUNCA afirmes que se envió un correo" in prompt_sin_correo


def test_responder_y_aislamiento_por_chat_id(monkeypatch):
    agent.HISTORIAL.clear()
    cliente = _cliente_falso(
        [
            _respuesta_texto("Hola, soy PixAI. ¿En qué producto te ayudo?"),
            _respuesta_texto("Tu segundo chat sigue independiente."),
        ]
    )
    monkeypatch.setattr(agent, "obtener_cliente_llm", lambda: cliente)

    r1 = agent.responder("usuario_1", "Hola")
    r2 = agent.responder(202, "Buenas tardes")

    assert "PixAI" in r1
    assert "independiente" in r2
    assert "usuario_1" in agent.HISTORIAL
    assert "202" in agent.HISTORIAL
    assert len(agent.HISTORIAL["usuario_1"]) == 2
    assert len(agent.HISTORIAL["202"]) == 2
    assert agent.HISTORIAL["usuario_1"][0]["content"] == "Hola"
    assert agent.HISTORIAL["202"][0]["content"] == "Buenas tardes"


def test_ventana_deslizante_16_mensajes_preserva_system_y_sin_tool_huerfano(monkeypatch):
    agent.HISTORIAL.clear()
    respuestas = [_respuesta_texto(f"Respuesta {i}") for i in range(12)]
    cliente = _cliente_falso(respuestas)
    monkeypatch.setattr(agent, "obtener_cliente_llm", lambda: cliente)

    for i in range(12):
        agent.responder("chat_largo", f"Pregunta {i}")

    assert len(agent.HISTORIAL["chat_largo"]) == 16
    ultima_llamada = cliente.llamadas[-1]["messages"]
    assert ultima_llamada[0]["role"] == "system"
    assert ultima_llamada[1]["role"] == "user"
    assert len(ultima_llamada) <= 17  # 1 system + máximo 16 de ventana

    # Verifica que el recorte siempre inicie en un turno 'user' (sin tool ni assistant/tool_calls huérfanos)
    mensajes_con_huerfano = [
        {"role": "user", "content": "u0"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "1"}]},
        {"role": "tool", "tool_call_id": "1", "content": "ok"},
        {"role": "assistant", "content": "respuesta previa"},
    ] + [{"role": "user", "content": f"u{i}"} for i in range(1, 15)]
    recortado = agent._recortar_historial(mensajes_con_huerfano, limite=16)
    assert len(recortado) <= 16
    assert recortado[0]["role"] == "user"


def test_bucle_tool_calling_encadena_herramientas(monkeypatch):
    agent.HISTORIAL.clear()
    monkeypatch.setitem(agent.FUNCS, "consultar_stock", lambda producto: f"Stock de {producto}: 12")
    monkeypatch.setitem(
        agent.FUNCS,
        "buscar_documentos",
        lambda pregunta, k=4: "[Fuente: garantias.md]\n12 meses de garantía.",
    )

    cliente = _cliente_falso(
        [
            _respuesta_tool("call_1", "consultar_stock", '{"producto": "ideapad"}'),
            _respuesta_tool("call_2", "buscar_documentos", '{"pregunta": "garantia laptop"}'),
            _respuesta_texto("La IdeaPad tiene 12 unidades y 12 meses de garantía [Fuente: garantias.md]."),
        ]
    )
    monkeypatch.setattr(agent, "obtener_cliente_llm", lambda: cliente)

    salida = agent.responder("chat_tools", "¿Tienen IdeaPad y qué garantía tiene?")
    assert "12 unidades" in salida
    assert "[Fuente: garantias.md]" in salida
    assert len(cliente.llamadas) == 3


def test_bucle_tool_calling_respeta_limite_5_iteraciones(monkeypatch):
    agent.HISTORIAL.clear()
    monkeypatch.setitem(agent.FUNCS, "consultar_stock", lambda producto: "ok")
    cliente = _cliente_falso(
        [_respuesta_tool(f"c{i}", "consultar_stock", '{"producto": "x"}') for i in range(6)]
    )
    monkeypatch.setattr(agent, "obtener_cliente_llm", lambda: cliente)

    salida = agent.responder("chat_tope", "Consulta compleja")
    assert len(cliente.llamadas) == agent.MAX_ITERACIONES_TOOL
    assert isinstance(salida, str)
    assert "demasiados pasos" in salida.lower()


def test_manejo_resiliente_de_errores_y_json_invalido(monkeypatch):
    agent.HISTORIAL.clear()
    res_json_malo = agent._ejecutar_tool("consultar_stock", "{no-valido")
    assert "json" in res_json_malo.lower()

    res_inexistente = agent._ejecutar_tool("tool_fantasma", "{}")
    assert "no está registrada" in res_inexistente.lower()

    cliente_error = _cliente_falso([RuntimeError("Timeout simulado")])
    monkeypatch.setattr(agent, "obtener_cliente_llm", lambda: cliente_error)
    salida = agent.responder("chat_err", "Hola")
    assert isinstance(salida, str)
    assert "inconveniente" in salida.lower()


def test_consola_reset_y_salir(monkeypatch, capsys):
    agent.HISTORIAL["consola"] = [{"role": "user", "content": "previo"}]
    entradas = iter(["/reset", "/salir"])
    monkeypatch.setattr(agent, "precargar_rag", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(entradas))

    agent.ejecutar_consola("consola")
    salida = capsys.readouterr().out
    assert "consola" not in agent.HISTORIAL
    assert "reiniciado" in salida.lower()
    assert "hasta pronto" in salida.lower()


def test_conversion_fechas_utc_a_lima():
    texto_utc = "- Pedido #1: Mouse x2 — USD 29.00 — pendiente de pago — 2026-12-01 18:13:26"
    convertido = agent.convertir_utc_a_lima(texto_utc)
    assert "2026-12-01 13:13:26 (UTC-5)" in convertido
    # Idempotente si ya está convertida
    assert agent.convertir_utc_a_lima(convertido) == convertido

    # Integración automática en _ejecutar_tool
    original = agent.FUNCS["listar_pedidos"]
    try:
        agent.FUNCS["listar_pedidos"] = lambda email: f"Pedidos de {email}:\n{texto_utc}"
        salida = agent._ejecutar_tool("listar_pedidos", '{"email": "a@b.com"}')
        assert "2026-12-01 13:13:26 (UTC-5)" in salida
    finally:
        agent.FUNCS["listar_pedidos"] = original


def test_reasoning_effort_fallback_seguro(monkeypatch):
    llamadas = []

    def _create(**kwargs):
        llamadas.append(kwargs)
        if "reasoning_effort" in kwargs:
            raise TypeError("unexpected keyword argument 'reasoning_effort'")
        return _respuesta_texto("Respuesta sin reasoning_effort")

    cliente = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_create)))
    monkeypatch.setattr(agent, "_reasoning_effort_soportado", True)
    monkeypatch.setenv("LLM_REASONING_EFFORT", "low")

    resp = agent._llamar_chat_completions(
        cliente=cliente,
        modelo="modelo-demo",
        mensajes=[{"role": "user", "content": "hola"}],
    )
    assert resp.choices[0].message.content == "Respuesta sin reasoning_effort"
    assert len(llamadas) == 2
    assert "reasoning_effort" in llamadas[0]
    assert "reasoning_effort" not in llamadas[1]


def test_precargar_rag_resiliente(monkeypatch):
    monkeypatch.setattr(agent.rag, "obtener_modelo", lambda: object())
    monkeypatch.setattr(agent.rag, "obtener_coleccion", lambda crear=False: None)
    assert agent.precargar_rag() is True

    def _fallar():
        raise RuntimeError("Sin red")

    monkeypatch.setattr(agent.rag, "obtener_modelo", _fallar)
    assert agent.precargar_rag() is False


def test_serializacion_preserva_extra_content_en_tool_calls():
    class MensajeConDump:
        def model_dump(self, exclude_none=True):
            return {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "buscar_documentos", "arguments": "{}"},
                        "extra_content": {"google": {"thought_signature": "sig_abc"}},
                    }
                ],
            }

    serializado = agent._serializar_mensaje_asistente(MensajeConDump())
    assert serializado["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "sig_abc"

    tc_simple = SimpleNamespace(
        id="call_2",
        type="function",
        function=SimpleNamespace(name="consultar_stock", arguments='{"producto": "mouse"}'),
        extra_content={"google": {"thought_signature": "sig_xyz"}},
    )
    msg_simple = SimpleNamespace(content=None, tool_calls=[tc_simple])
    serializado_simple = agent._serializar_mensaje_asistente(msg_simple)
    assert serializado_simple["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "sig_xyz"


def test_orquestacion_correo_automatico_tras_pedido_exitoso(monkeypatch):
    """Tras un registrar_pedido exitoso intenta enviar correo con los datos del pedido."""
    agent.HISTORIAL.clear()
    correos_enviados = []

    def _registrar_mock(cliente, email, producto_id, cantidad):
        return (
            "Pedido registrado correctamente.\n"
            "- Id del pedido: 42\n"
            "- Producto: Mouse Logitech M185 (id 40)\n"
            f"- Cantidad: {cantidad}\n"
            "- Precio unitario: USD 14.50\n"
            "- Total: USD 29.00\n"
            "- Estado: pendiente de pago\n"
            "Para completar la compra falta registrar el pago."
        )

    def _correo_mock(destinatario, asunto, cuerpo):
        correos_enviados.append(
            {"destinatario": destinatario, "asunto": asunto, "cuerpo": cuerpo}
        )
        return f"Envío de correo simulado para {destinatario}."

    monkeypatch.setitem(agent.FUNCS, "registrar_pedido", _registrar_mock)
    monkeypatch.setitem(agent.FUNCS, "enviar_correo", _correo_mock)

    cliente = _cliente_falso(
        [
            _respuesta_tool(
                "call_pedido",
                "registrar_pedido",
                '{"cliente": "Ana Torres", "email": "ana@ejemplo.com", "producto_id": 40, "cantidad": 2}',
            ),
            _respuesta_texto(
                "Pedido #42 registrado en estado pendiente_pago por USD 29.00. Correo simulado."
            ),
        ]
    )
    monkeypatch.setattr(agent, "obtener_cliente_llm", lambda: cliente)

    salida = agent.responder("chat_correo", "Sí, confirmo el pedido.")
    assert "42" in salida
    assert len(correos_enviados) == 1
    correo = correos_enviados[0]
    assert correo["destinatario"] == "ana@ejemplo.com"
    assert "42" in correo["asunto"]
    assert "PixelOrbe" in correo["asunto"] or "PixelOrbe" in correo["cuerpo"]
    assert "Mouse Logitech M185" in correo["cuerpo"]
    assert "2" in correo["cuerpo"]
    assert "USD 29.00" in correo["cuerpo"]
    assert "Estado: pendiente de pago" in correo["cuerpo"]
    assert "pendiente_pago" not in correo["cuerpo"]
    assert "pendiente de pago" in salida
    assert "pendiente_pago" not in salida

    mensajes_segunda_llamada = cliente.llamadas[1]["messages"]
    tool_msg = next(m for m in mensajes_segunda_llamada if m["role"] == "tool")
    assert "Resultado del correo de confirmación" in tool_msg["content"]
    assert "Envío de correo simulado" in tool_msg["content"]


def test_orquestacion_correo_fallido_mantiene_pedido_registrado(monkeypatch):
    """Si enviar_correo falla tras un pedido exitoso, informa el fallo sin perder el pedido."""
    agent.HISTORIAL.clear()

    monkeypatch.setitem(
        agent.FUNCS,
        "registrar_pedido",
        lambda **_kw: (
            "Pedido registrado correctamente.\n"
            "- Id del pedido: 55\n"
            "- Producto: Teclado Redragon (id 12)\n"
            "- Cantidad: 1\n"
            "- Precio unitario: USD 45.00\n"
            "- Total: USD 45.00\n"
            "- Estado: pendiente de pago"
        ),
    )
    monkeypatch.setitem(
        agent.FUNCS,
        "enviar_correo",
        lambda **_kw: "No se pudo enviar el correo electrónico por un error del servidor SMTP.",
    )

    cliente = _cliente_falso(
        [
            _respuesta_tool(
                "call_pedido_err",
                "registrar_pedido",
                '{"cliente": "Luis Paz", "email": "luis@ejemplo.com", "producto_id": 12, "cantidad": 1}',
            ),
            _respuesta_texto(
                "Tu pedido #55 quedó registrado (pendiente_pago, USD 45.00), aunque el correo falló."
            ),
        ]
    )
    monkeypatch.setattr(agent, "obtener_cliente_llm", lambda: cliente)

    salida = agent.responder("chat_correo_err", "Confirmo la compra.")
    assert "55" in salida
    tool_msg = next(m for m in cliente.llamadas[1]["messages"] if m["role"] == "tool")
    assert "Pedido registrado correctamente." in tool_msg["content"]
    assert "No se pudo enviar el correo electrónico" in tool_msg["content"]
