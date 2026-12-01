"""Evaluación cuantitativa del sistema RAG con métricas Hit@1, Hit@3, Hit@4 y MRR."""

import json
from pathlib import Path
from typing import Callable

from rag import buscar_fuentes

BASE_DIR = Path(__file__).resolve().parent
RUTA_DATASET = BASE_DIR / "data" / "eval_preguntas.json"


def cargar_preguntas(ruta_dataset: Path | str = RUTA_DATASET) -> list[dict]:
    """Carga y valida el dataset JSON de preguntas etiquetadas para evaluación RAG."""
    ruta = Path(ruta_dataset)
    if not ruta.exists():
        raise FileNotFoundError(f"No se encontró el dataset de evaluación: {ruta}")

    datos = json.loads(ruta.read_text(encoding="utf-8"))
    if not isinstance(datos, list) or not datos:
        raise ValueError("El dataset de evaluación debe ser una lista JSON no vacía.")
    return datos


def calcular_metricas(
    preguntas: list[dict],
    recuperador: Callable[[str, int], list[str]] | None = None,
    k_max: int = 4,
) -> dict:
    """Calcula Hit@1, Hit@3, Hit@4 y MRR sobre una lista de preguntas etiquetadas."""
    if not preguntas:
        return {
            "total": 0,
            "hit_1": 0.0,
            "hit_3": 0.0,
            "hit_4": 0.0,
            "mrr": 0.0,
            "detalles": [],
        }

    fn_recuperar = recuperador or buscar_fuentes
    aciertos_1 = 0
    aciertos_3 = 0
    aciertos_4 = 0
    suma_rr = 0.0
    detalles: list[dict] = []

    for item in preguntas:
        pregunta = str(item["pregunta"])
        esperada = str(item["fuente_esperada"])
        recuperadas = list(fn_recuperar(pregunta, k_max))

        if esperada in recuperadas[:1]:
            aciertos_1 += 1
        if esperada in recuperadas[:3]:
            aciertos_3 += 1
        if esperada in recuperadas[:4]:
            aciertos_4 += 1

        rango = next(
            (pos for pos, fuente in enumerate(recuperadas[:k_max], start=1) if fuente == esperada),
            None,
        )
        rr = 1.0 / rango if rango is not None else 0.0
        suma_rr += rr

        detalles.append(
            {
                "pregunta": pregunta,
                "fuente_esperada": esperada,
                "fuentes_recuperadas": recuperadas[:k_max],
                "rango": rango,
                "rr": rr,
            }
        )

    total = len(preguntas)
    return {
        "total": total,
        "hit_1": aciertos_1 / total,
        "hit_3": aciertos_3 / total,
        "hit_4": aciertos_4 / total,
        "mrr": suma_rr / total,
        "detalles": detalles,
    }


def main() -> None:
    """Ejecuta la evaluación completa del RAG e imprime las métricas en consola."""
    preguntas = cargar_preguntas()
    resultados = calcular_metricas(preguntas)

    print("=== Evaluación Cuantitativa RAG - PixelOrbe ===")
    print(f"Total de preguntas evaluadas: {resultados['total']}\n")

    for idx, detalle in enumerate(resultados["detalles"], start=1):
        estado = f"OK (rank {detalle['rango']})" if detalle["rango"] else "FALLO"
        print(
            f"[{idx:02d}] {estado} | esperada={detalle['fuente_esperada']} "
            f"| recuperadas={detalle['fuentes_recuperadas']}"
        )

    print("\n--- Resumen de Métricas ---")
    print(f"Hit@1 : {resultados['hit_1']:.4f} ({resultados['hit_1'] * 100:.1f}%)")
    print(f"Hit@3 : {resultados['hit_3']:.4f} ({resultados['hit_3'] * 100:.1f}%)")
    print(f"Hit@4 : {resultados['hit_4']:.4f} ({resultados['hit_4'] * 100:.1f}%)")
    print(f"MRR   : {resultados['mrr']:.4f}")


if __name__ == "__main__":
    main()
