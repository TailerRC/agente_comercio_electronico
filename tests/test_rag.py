"""Pruebas unitarias para ingest.py, rag.py, evaluar_rag.py y data/eval_preguntas.json."""

import hashlib
import math
import re
from pathlib import Path

import evaluar_rag
import ingest
import rag


def _embedding_determinista(textos: list[str], dim: int = 64) -> list[list[float]]:
    """Genera vectores normalizados deterministas por tokens para pruebas offline."""
    vectores: list[list[float]] = []
    for texto in textos:
        vec = [0.0] * dim
        tokens = re.findall(r"[a-z0-9áéíóúñ]+", texto.lower())
        for tok in tokens:
            idx = int(hashlib.sha256(tok.encode("utf-8")).hexdigest(), 16) % dim
            vec[idx] += 1.0
        norma = math.sqrt(sum(v * v for v in vec)) or 1.0
        vectores.append([v / norma for v in vec])
    return vectores


def test_fragmentar_markdown_por_secciones_y_metadatos():
    contenido = (
        "# Laptop Lenovo IdeaPad 15\n"
        "Categoría: laptops\n\n"
        "## Descripción\n"
        "Portátil equilibrada para estudio.\n\n"
        "## Especificaciones\n"
        "- RAM de 16 GB\n"
        "- SSD de 512 GB\n\n"
        "## Garantía referencial\n"
        "Consulte garantias.md.\n"
    )
    chunks = ingest.fragmentar_markdown(
        contenido,
        "ficha_laptop_lenovo_ideapad_15.md",
        modo="secciones",
        sin_garantia_ref=False,
    )
    assert len(chunks) == 3
    assert chunks[0]["metadata"] == {
        "fuente": "ficha_laptop_lenovo_ideapad_15.md",
        "categoria": "laptops",
        "seccion": "Descripción",
    }
    assert chunks[1]["metadata"]["seccion"] == "Especificaciones"
    assert "Laptop Lenovo IdeaPad 15" in chunks[1]["texto"]


def test_fragmentar_markdown_sin_garantia_ref_solo_filtra_fichas():
    ficha = (
        "# Mouse Logitech M185\n"
        "Categoría: accesorios\n\n"
        "## Descripción\n"
        "Mouse inalámbrico.\n\n"
        "## Garantía referencial\n"
        "Consulte garantias.md.\n"
    )
    chunks_ficha = ingest.fragmentar_markdown(
        ficha,
        "ficha_mouse_logitech_m185.md",
        modo="secciones",
        sin_garantia_ref=True,
    )
    assert [c["metadata"]["seccion"] for c in chunks_ficha] == ["Descripción"]

    politica = (
        "# Política de Garantías de PixelOrbe\n\n"
        "## Garantía referencial\n"
        "Texto de política general.\n"
    )
    chunks_pol = ingest.fragmentar_markdown(
        politica,
        "garantias.md",
        modo="secciones",
        sin_garantia_ref=True,
    )
    assert len(chunks_pol) == 1
    assert chunks_pol[0]["metadata"]["categoria"] == "politicas"


def test_fragmentar_markdown_modo_fijo_con_chunk_size():
    texto_largo = "# Política de Envíos\n\n## Cobertura\n" + ("Lima y provincias. " * 30)
    chunks = ingest.fragmentar_markdown(
        texto_largo,
        "envios_pagos.md",
        modo="fijo",
        chunk_size=180,
    )
    assert len(chunks) >= 2
    assert all(c["metadata"]["fuente"] == "envios_pagos.md" for c in chunks)
    assert chunks[0]["metadata"]["seccion"] == "Fragmento 1"


def test_cli_parse_args_colab():
    args = ingest.parse_args(["--chunk-size", "500", "--modo", "fijo", "--sin-garantia-ref"])
    assert args.chunk_size == 500
    assert args.modo == "fijo"
    assert args.sin_garantia_ref is True


def test_ingesta_y_busqueda_rag_en_chroma_temporal(tmp_path, monkeypatch):
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    (docs_dir / "garantias.md").write_text(
        "# Política de Garantías\n\n"
        "## Plazos de garantía\n"
        "Las laptops cuentan con garantía comercial de 12 meses contra defectos de fábrica.\n",
        encoding="utf-8",
    )
    (docs_dir / "ficha_monitor_demo.md").write_text(
        "# Monitor Gamer Demo\n"
        "Categoría: gaming\n\n"
        "## Especificaciones\n"
        "Panel IPS de 144 Hz y tiempo de respuesta de 1 ms para juegos competitivos.\n",
        encoding="utf-8",
    )

    chroma_dir = tmp_path / "chroma_test"
    monkeypatch.setattr(rag, "RUTA_CHROMA", chroma_dir)
    monkeypatch.setattr(rag, "generar_embeddings", _embedding_determinista)

    resumen = ingest.ingestar_documentos(
        ruta_docs=docs_dir,
        ruta_chroma=chroma_dir,
        modo="secciones",
    )
    assert resumen["archivos"] == 2
    assert resumen["fragmentos"] == 2

    respuesta = rag.buscar_documentos("garantía laptops meses", k=2)
    assert "[Fuente: garantias.md" in respuesta
    assert "12 meses" in respuesta

    fuentes = rag.buscar_fuentes("monitor 144 Hz juegos", k=2)
    assert len(fuentes) == 2
    assert fuentes[0] == "ficha_monitor_demo.md"


def test_rag_resiliente_sin_indice_y_consulta_vacia(tmp_path, monkeypatch):
    monkeypatch.setattr(rag, "RUTA_CHROMA", tmp_path / "no_existe")

    assert "indica" in rag.buscar_documentos("   ").lower()
    assert rag.buscar_fuentes("") == []

    sin_indice = rag.buscar_documentos("garantía")
    assert isinstance(sin_indice, str)
    assert "no encontré" in sin_indice.lower()
    assert rag.buscar_fuentes("garantía") == []

    def _fallar(_pregunta, **_kwargs):
        raise RuntimeError("Fallo simulado")

    monkeypatch.setattr(rag, "_consultar_coleccion", _fallar)
    res_error = rag.buscar_documentos("hola")
    assert isinstance(res_error, str)
    assert "inconveniente" in res_error.lower()
    assert rag.buscar_fuentes("hola") == []


def test_dataset_eval_preguntas_valido():
    preguntas = evaluar_rag.cargar_preguntas()
    assert len(preguntas) >= 20
    docs_dir = Path(__file__).resolve().parent.parent / "data" / "docs"
    for item in preguntas:
        assert isinstance(item.get("pregunta"), str) and item["pregunta"].strip()
        fuente = item.get("fuente_esperada")
        assert isinstance(fuente, str) and (docs_dir / fuente).is_file()


def test_evaluar_rag_calculo_metricas():
    preguntas = [
        {"pregunta": "P1", "fuente_esperada": "a.md"},
        {"pregunta": "P2", "fuente_esperada": "b.md"},
        {"pregunta": "P3", "fuente_esperada": "c.md"},
        {"pregunta": "P4", "fuente_esperada": "d.md"},
    ]
    mapa = {
        "P1": ["a.md", "x.md", "y.md", "z.md"],  # rank 1 -> rr = 1.0
        "P2": ["x.md", "b.md", "y.md", "z.md"],  # rank 2 -> rr = 0.5
        "P3": ["x.md", "y.md", "z.md", "c.md"],  # rank 4 -> rr = 0.25
        "P4": ["x.md", "y.md", "z.md", "w.md"],  # miss   -> rr = 0.0
    }
    res = evaluar_rag.calcular_metricas(preguntas, recuperador=lambda q, _k: mapa[q], k_max=4)
    assert res["total"] == 4
    assert res["hit_1"] == 0.25
    assert res["hit_3"] == 0.50
    assert res["hit_4"] == 0.75
    assert abs(res["mrr"] - ((1.0 + 0.5 + 0.25 + 0.0) / 4)) < 1e-9
