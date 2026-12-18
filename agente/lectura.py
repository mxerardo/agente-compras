"""PDF a texto, o a imágenes si está escaneado."""
import io
from dataclasses import dataclass

import pdfplumber
import pypdfium2 as pdfium

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGINAS = 10


def _sin_giro(objeto) -> bool:
    """Descarta letras giradas (marcas de agua y sellos en diagonal) que se mezclan con el texto."""
    return objeto.get("object_type") != "char" or abs(objeto["matrix"][1]) < 0.01


class ErrorLectura(Exception):
    pass


@dataclass
class Documento:
    texto: str | None
    imagenes: list[bytes]
    paginas: int


def leer_pdf(datos: bytes) -> Documento:
    if len(datos) > MAX_BYTES:
        raise ErrorLectura("El archivo pesa más de 5 MB")
    try:
        with pdfplumber.open(io.BytesIO(datos)) as pdf:
            if len(pdf.pages) > MAX_PAGINAS:
                raise ErrorLectura(f"Tiene más de {MAX_PAGINAS} páginas")
            textos = [(p.filter(_sin_giro).extract_text() or "").strip() for p in pdf.pages]
        if textos and all(len(t) >= 50 for t in textos):
            return Documento("\n\n".join(textos), [], len(textos))
        imagenes = []
        for pagina in pdfium.PdfDocument(datos):
            buf = io.BytesIO()
            pagina.render(scale=2).to_pil().save(buf, format="PNG")
            imagenes.append(buf.getvalue())
        if not imagenes:
            raise ErrorLectura("El PDF no tiene páginas")
        return Documento(None, imagenes, len(imagenes))
    except ErrorLectura:
        raise
    except Exception as e:
        raise ErrorLectura(f"PDF ilegible o dañado ({type(e).__name__})") from e
