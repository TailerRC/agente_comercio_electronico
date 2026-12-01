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
        "buscar_documentos",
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
    prompt = agent.construir_system_prompt()
    assert agent.NOMBRE_AGENTE in prompt
    assert agent.NOMBRE_TIENDA in prompt
    assert "PROHIBIDO inventar" in prompt
    assert "[Fuente:" in prompt
    assert "confirmación explícita" in prompt
    assert "precio unitario" in prompt
    assert "registrar_pedido" in prompt
    assert "NUNCA afirmes que se envió un correo" in prompt

    monkeypatch.setitem(agent.FUNCS, "enviar_correo", lambda **_kw: "ok")
    prompt_con_correo = agent.construir_system_prompt()
    assert "NUNCA afirmes que se envió un correo" not in prompt_con_correo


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
