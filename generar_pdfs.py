"""Generador formal de documentos PDF de políticas y respaldo legal de PixelOrbe."""

from dataclasses import dataclass
from html import escape
from pathlib import Path
import re

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

BASE_DIR = Path(__file__).resolve().parent
RUTA_DOCS = BASE_DIR / "data" / "docs"
RUTA_PDFS = BASE_DIR / "data" / "pdf"
RUTA_LOGO = BASE_DIR / "assets" / "logo_pixelorbe.jpg"

COLOR_NAVY = colors.HexColor("#0D2545")
COLOR_CYAN = colors.HexColor("#00B4E6")
COLOR_FONDO_SUAVE = colors.HexColor("#EEF8FC")
COLOR_TEXTO = colors.HexColor("#1F2937")
COLOR_GRIS = colors.HexColor("#6B7280")
COLOR_BORDE = colors.HexColor("#CBD5E1")

_PATRON_NEGRITA = re.compile(r"\*\*(.+?)\*\*")
_PATRON_CODIGO = re.compile(r"`(.+?)`")
_PATRON_LISTA_NUM = re.compile(r"^(\d+)\.\s+(.+)$")


@dataclass(frozen=True)
class DocumentoLegalSpec:
    """Metadatos formales de cada documento PDF legal/comercial de PixelOrbe."""

    clave: str
    codigo: str
    archivo_md: str
    archivo_pdf: str
    titulo_corto: str
    subtitulo: str


DOCUMENTOS_LEGALES: tuple[DocumentoLegalSpec, ...] = (
    DocumentoLegalSpec(
        clave="garantias",
        codigo="DOC-POL-001",
        archivo_md="garantias.md",
        archivo_pdf="PixelOrbe_Politica_Garantias.pdf",
        titulo_corto="Política de Garantías",
        subtitulo="Cobertura, plazos por categoría y marco legal (Ley N° 29571 / Indecopi)",
    ),
    DocumentoLegalSpec(
        clave="devoluciones",
        codigo="DOC-POL-002",
        archivo_md="devoluciones.md",
        archivo_pdf="PixelOrbe_Politica_Cambios_y_Devoluciones.pdf",
        titulo_corto="Cambios y Devoluciones",
        subtitulo="Condiciones para productos sellados, abiertos y fallas de fábrica",
    ),
    DocumentoLegalSpec(
        clave="envios_pagos",
        codigo="DOC-POL-003",
        archivo_md="envios_pagos.md",
        archivo_pdf="PixelOrbe_Politica_Envios_y_Pagos.pdf",
        titulo_corto="Envíos y Métodos de Pago",
        subtitulo="Cobertura logística, tarifas referenciales y medios de pago (USD / PEN)",
    ),
    DocumentoLegalSpec(
        clave="faq",
        codigo="DOC-POL-004",
        archivo_md="faq.md",
        archivo_pdf="PixelOrbe_FAQ_Comprobantes_y_Reclamaciones.pdf",
        titulo_corto="FAQ, SUNAT y Reclamaciones",
        subtitulo="Atención PixAI, comprobantes electrónicos SUNAT y Libro de Reclamaciones",
    ),
)


def _formatear_inline_xml(texto: str) -> str:
    """Convierte negritas y código Markdown a etiquetas XML seguras para ReportLab."""
    seguro = escape(texto.strip())
    seguro = _PATRON_NEGRITA.sub(r"<b>\1</b>", seguro)
    seguro = _PATRON_CODIGO.sub(r'<font name="Courier" color="#0D2545">\1</font>', seguro)
    return seguro


def _crear_estilos() -> dict[str, ParagraphStyle]:
    """Construye los estilos tipográficos formales para los PDFs de PixelOrbe."""
    base = getSampleStyleSheet()
    return {
        "titulo_doc": ParagraphStyle(
            "TituloDoc",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=17,
            leading=21,
            textColor=COLOR_NAVY,
            alignment=TA_LEFT,
            spaceAfter=4,
        ),
        "subtitulo_doc": ParagraphStyle(
            "SubtituloDoc",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            textColor=COLOR_GRIS,
            alignment=TA_LEFT,
            spaceAfter=6,
        ),
        "seccion": ParagraphStyle(
            "Seccion",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=16,
            textColor=COLOR_NAVY,
            spaceBefore=12,
            spaceAfter=5,
            keepWithNext=True,
        ),
        "cuerpo": ParagraphStyle(
            "Cuerpo",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.8,
            leading=14.2,
            textColor=COLOR_TEXTO,
            alignment=TA_JUSTIFY,
            spaceAfter=6,
        ),
        "lista": ParagraphStyle(
            "Lista",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.6,
            leading=13.8,
            textColor=COLOR_TEXTO,
            alignment=TA_JUSTIFY,
            leftIndent=16,
            firstLineIndent=-10,
            spaceAfter=4,
        ),
        "sublista": ParagraphStyle(
            "Sublista",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.3,
            leading=13.2,
            textColor=COLOR_TEXTO,
            alignment=TA_JUSTIFY,
            leftIndent=32,
            firstLineIndent=-10,
            spaceAfter=3.5,
        ),
        "meta_box": ParagraphStyle(
            "MetaBox",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.8,
            leading=12.5,
            textColor=COLOR_NAVY,
            alignment=TA_LEFT,
        ),
    }


def _parsear_markdown_a_flowables(
    contenido_md: str,
    spec: DocumentoLegalSpec,
    estilos: dict[str, ParagraphStyle],
) -> list:
    """Convierte el contenido Markdown de una política en elementos ReportLab formales."""
    lineas = contenido_md.splitlines()
    titulo_principal = spec.titulo_corto
    indice_inicio = 0

    for idx, linea in enumerate(lineas):
        limpia = linea.strip()
        if limpia.startswith("# "):
            titulo_principal = limpia[2:].strip()
            indice_inicio = idx + 1
            break

    elementos: list = [
        Paragraph(escape(titulo_principal.upper()), estilos["titulo_doc"]),
        Paragraph(escape(spec.subtitulo), estilos["subtitulo_doc"]),
    ]

    ficha_meta = Table(
        [
            [
                Paragraph(
                    f"<b>Código:</b> {escape(spec.codigo)} &nbsp;|&nbsp; "
                    "<b>Versión:</b> 1.0 &nbsp;|&nbsp; "
                    "<b>Ámbito:</b> República del Perú &nbsp;|&nbsp; "
                    "<b>Contacto:</b> soporte@pixelorbe.pe",
                    estilos["meta_box"],
                )
            ]
        ],
        colWidths=[17.0 * cm],
    )
    ficha_meta.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), COLOR_FONDO_SUAVE),
                ("BOX", (0, 0), (-1, -1), 0.7, COLOR_CYAN),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elementos.extend([ficha_meta, Spacer(1, 8)])

    numero_seccion = 0
    buffer_parrafo: list[str] = []

    def _vaciar_parrafo() -> None:
        if not buffer_parrafo:
            return
        texto = " ".join(buffer_parrafo)
        elementos.append(Paragraph(_formatear_inline_xml(texto), estilos["cuerpo"]))
        buffer_parrafo.clear()

    for linea in lineas[indice_inicio:]:
        cruda = linea.rstrip()
        limpia = cruda.strip()

        if not limpia:
            _vaciar_parrafo()
            continue

        if limpia.startswith("## "):
            _vaciar_parrafo()
            numero_seccion += 1
            encabezado = f"{numero_seccion}. {limpia[3:].strip()}"
            elementos.append(Paragraph(escape(encabezado), estilos["seccion"]))
            elementos.append(
                HRFlowable(
                    width="100%",
                    thickness=0.8,
                    color=COLOR_CYAN,
                    spaceBefore=0,
                    spaceAfter=6,
                )
            )
            continue

        if cruda.startswith("  - ") or cruda.startswith("    - "):
            _vaciar_parrafo()
            cuerpo_item = limpia[2:].strip()
            elementos.append(
                Paragraph(f"&ndash; {_formatear_inline_xml(cuerpo_item)}", estilos["sublista"])
            )
            continue

        if limpia.startswith("- "):
            _vaciar_parrafo()
            cuerpo_item = limpia[2:].strip()
            elementos.append(
                Paragraph(f"&bull; {_formatear_inline_xml(cuerpo_item)}", estilos["lista"])
            )
            continue

        coinc_num = _PATRON_LISTA_NUM.match(limpia)
        if coinc_num:
            _vaciar_parrafo()
            num, cuerpo_item = coinc_num.groups()
            elementos.append(
                Paragraph(f"<b>{num}.</b> {_formatear_inline_xml(cuerpo_item)}", estilos["lista"])
            )
            continue

        buffer_parrafo.append(limpia)

    _vaciar_parrafo()
    return elementos


class _CanvasNumerado(canvas.Canvas):
    """Canvas de doble pasada para dibujar encabezado con logo y pie con 'Página X de Y'."""

    def __init__(self, *args, spec: DocumentoLegalSpec, ruta_logo: Path, **kwargs):
        super().__init__(*args, **kwargs)
        self._estados_pagina: list[dict] = []
        self._spec = spec
        self._ruta_logo = ruta_logo
        self._logo_ratio = self._calcular_ratio_logo(ruta_logo)

    @staticmethod
    def _calcular_ratio_logo(ruta_logo: Path) -> float:
        if not ruta_logo.exists():
            return 1.8
        with PILImage.open(ruta_logo) as img:
            ancho, alto = img.size
            return ancho / max(1, alto)

    def showPage(self) -> None:
        self._estados_pagina.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_paginas = len(self._estados_pagina)
        for estado in self._estados_pagina:
            self.__dict__.update(estado)
            self._dibujar_marco(total_paginas)
            super().showPage()
        super().save()

    def _dibujar_marco(self, total_paginas: int) -> None:
        ancho_pag, alto_pag = A4
        margen = 2.0 * cm

        # Encabezado superior con logo
        if self._ruta_logo.exists():
            alto_logo = 1.25 * cm
            ancho_logo = alto_logo * self._logo_ratio
            self.drawImage(
                str(self._ruta_logo),
                margen,
                alto_pag - 1.75 * cm,
                width=ancho_logo,
                height=alto_logo,
                preserveAspectRatio=True,
                mask="auto",
            )

        self.setFont("Helvetica-Bold", 8.5)
        self.setFillColor(COLOR_NAVY)
        self.drawRightString(ancho_pag - margen, alto_pag - 1.05 * cm, "DOCUMENTO OFICIAL | PIXELORBE")

        self.setFont("Helvetica", 8.0)
        self.setFillColor(COLOR_GRIS)
        self.drawRightString(
            ancho_pag - margen,
            alto_pag - 1.42 * cm,
            f"{self._spec.codigo} · {self._spec.titulo_corto}",
        )

        self.setStrokeColor(COLOR_NAVY)
        self.setLineWidth(1.2)
        self.line(margen, alto_pag - 1.92 * cm, ancho_pag - margen, alto_pag - 1.92 * cm)

        # Pie de página
        self.setStrokeColor(COLOR_BORDE)
        self.setLineWidth(0.6)
        self.line(margen, 1.55 * cm, ancho_pag - margen, 1.55 * cm)

        self.setFont("Helvetica", 8.0)
        self.setFillColor(COLOR_GRIS)
        self.drawString(
            margen,
            1.15 * cm,
            "PixelOrbe — Comercio Electrónico de Tecnología | soporte@pixelorbe.pe",
        )
        self.drawRightString(
            ancho_pag - margen,
            1.15 * cm,
            f"Página {self._pageNumber} de {total_paginas}",
        )


def generar_pdf_documento(
    spec: DocumentoLegalSpec,
    ruta_docs: Path = RUTA_DOCS,
    ruta_pdfs: Path = RUTA_PDFS,
    ruta_logo: Path = RUTA_LOGO,
) -> Path:
    """Genera un PDF formal individual a partir de su archivo Markdown en data/docs/."""
    ruta_md = ruta_docs / spec.archivo_md
    if not ruta_md.exists():
        raise FileNotFoundError(f"No se encontró el archivo fuente: {ruta_md}")

    ruta_pdfs.mkdir(parents=True, exist_ok=True)
    ruta_salida = ruta_pdfs / spec.archivo_pdf
    contenido_md = ruta_md.read_text(encoding="utf-8")

    estilos = _crear_estilos()
    flowables = _parsear_markdown_a_flowables(contenido_md, spec, estilos)

    doc = SimpleDocTemplate(
        str(ruta_salida),
        pagesize=A4,
        leftMargin=2.0 * cm,
        rightMargin=2.0 * cm,
        topMargin=2.35 * cm,
        bottomMargin=2.0 * cm,
        title=f"PixelOrbe - {spec.titulo_corto}",
        author="PixelOrbe",
    )
    doc.build(
        flowables,
        canvasmaker=lambda *args, **kwargs: _CanvasNumerado(
            *args, spec=spec, ruta_logo=ruta_logo, **kwargs
        ),
    )
    return ruta_salida


def generar_todos_los_pdfs(
    ruta_docs: Path = RUTA_DOCS,
    ruta_pdfs: Path = RUTA_PDFS,
    ruta_logo: Path = RUTA_LOGO,
) -> list[Path]:
    """Genera los 4 documentos PDF legales/comerciales de PixelOrbe en data/pdf/."""
    return [
        generar_pdf_documento(spec, ruta_docs=ruta_docs, ruta_pdfs=ruta_pdfs, ruta_logo=ruta_logo)
        for spec in DOCUMENTOS_LEGALES
    ]


if __name__ == "__main__":
    generados = generar_todos_los_pdfs()
    print(f"Se generaron {len(generados)} PDFs formales en '{RUTA_PDFS}':")
    for ruta in generados:
        print(f" - {ruta.name} ({ruta.stat().st_size} bytes)")
