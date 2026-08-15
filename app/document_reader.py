import os
import io
import fitz  # PyMuPDF

try:
    import pytesseract
    # Configuration de Tesseract
    pytesseract.pytesseract.tesseract_cmd = (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    )
except Exception:
    pytesseract = None

from PIL import Image
from docx import Document
from pptx import Presentation


def _ocr_from_image(image):
    """
    Extrait du texte d'une image PIL via Tesseract.
    """
    if pytesseract is None:
        return ""

    try:
        text = pytesseract.image_to_string(
            image,
            lang="fra+eng"
        )

        return text.strip()

    except Exception as e:
        print(f"[OCR] Erreur : {e}")
        return ""


# ---------------------------------------------------------
# PDF
# ---------------------------------------------------------

def read_pdf(file_path):
    """
    Lecture intelligente d'un PDF.

    - Extraction du texte natif.
    - Si la page contient peu ou pas de texte :
        OCR sur toute la page.
    - OCR également sur les images intégrées.
    """

    document = fitz.open(file_path)

    output = []

    for page_number, page in enumerate(document):

        page_text = page.get_text().strip()

        # -------------------------
        # Cas 1 : texte normal
        # -------------------------

        if len(page_text) > 30:

            output.append(
                f"[Page {page_number+1}]\n{page_text}"
            )

        else:

            # -------------------------
            # Cas 2 : OCR sur la page entière
            # -------------------------

            pix = page.get_pixmap(dpi=300)

            image = Image.open(
                io.BytesIO(
                    pix.tobytes("png")
                )
            )

            ocr = _ocr_from_image(image)

            if ocr:

                output.append(
                    f"[OCR Page {page_number+1}]\n{ocr}"
                )

        # -------------------------
        # OCR des images intégrées
        # -------------------------

        images = page.get_images(full=True)

        for img in images:

            xref = img[0]

            base_image = document.extract_image(xref)

            image_bytes = base_image["image"]

            image = Image.open(
                io.BytesIO(image_bytes)
            )

            ocr = _ocr_from_image(image)

            if ocr:

                output.append(
                    f"[OCR Image Page {page_number+1}]\n{ocr}"
                )

    document.close()

    return "\n\n".join(output)


# ---------------------------------------------------------
# WORD
# ---------------------------------------------------------

def read_word(file_path):
    """
    Lecture d'un document Word.
    """

    document = Document(file_path)

    text = []

    for paragraph in document.paragraphs:

        if paragraph.text.strip():

            text.append(paragraph.text)

    return "\n".join(text)


# ---------------------------------------------------------
# POWERPOINT
# ---------------------------------------------------------

def read_powerpoint(file_path):
    """
    Lecture d'un PowerPoint.
    """

    presentation = Presentation(file_path)

    text = []

    for slide in presentation.slides:

        for shape in slide.shapes:

            if hasattr(shape, "text"):

                if shape.text.strip():

                    text.append(shape.text)

    return "\n".join(text)


# ---------------------------------------------------------
# IMAGE
# ---------------------------------------------------------

def read_image(file_path):
    """
    OCR direct sur une image.
    """

    try:

        image = Image.open(file_path)

        return _ocr_from_image(image)

    except Exception as e:

        print(f"[OCR] Impossible de lire l'image : {e}")

        return ""


# ---------------------------------------------------------
# FONCTION PRINCIPALE
# ---------------------------------------------------------

def extract_text(file_path):
    """
    Détecte automatiquement le type de document.
    """

    extension = os.path.splitext(file_path)[1].lower()

    if extension == ".pdf":

        return read_pdf(file_path)

    elif extension == ".docx":

        return read_word(file_path)

    elif extension == ".pptx":

        return read_powerpoint(file_path)

    elif extension in [".txt", ".md", ".markdown"]:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()

    elif extension in [
        ".png",
        ".jpg",
        ".jpeg",
        ".bmp",
        ".tiff",
        ".tif"
    ]:

        return read_image(file_path)

    else:

        raise ValueError(
            f"Format non supporté : {extension}"
        )


# ---------------------------------------------------------
# TEST
# ---------------------------------------------------------

if __name__ == "__main__":

    file_path = "data/big_data/ch2_hadoop.pdf"

    text = extract_text(file_path)

    print("=" * 60)
    print("Nombre de caractères :", len(text))
    print("=" * 60)

    print(text[:2000])