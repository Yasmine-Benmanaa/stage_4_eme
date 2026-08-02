"""
Traducteur PDF en place — FR → EN.

Stratégie :
  1. Convertir le PDF en DOCX via la bibliothèque `pdf2docx`
     (préserve le layout : tableaux, colonnes, polices, couleurs…).
  2. Appliquer le traducteur DOCX en place (app.docx_translator).
  3. Retourner les bytes du DOCX traduit.

Pourquoi retourner un DOCX et non un PDF ?
  - La re-conversion DOCX → PDF (via LibreOffice ou WeasyPrint) peut
    introduire des artefacts supplémentaires.
  - Les fiches modules sont des documents Word à l'origine ; fournir
    le DOCX traduit permet à l'utilisateur de modifier/compléter
    facilement les champs vides.
  - Le frontend peut proposer le DOCX en téléchargement direct.

Note sur `pdf2docx` :
  - pip install pdf2docx
  - La conversion n'est pas parfaite à 100 % pour tous les PDFs,
    mais elle est très bonne pour les documents structurés comme les
    fiches modules ESPRIT (tableaux, texte formaté).
  - Si pdf2docx n'est pas installé, une ImportError claire est levée.
"""

import io
import tempfile
from pathlib import Path
from typing import Optional

from .docx_translator import translate_docx_bytes


def _convert_pdf_to_docx_bytes(pdf_bytes: bytes, filename: str = "document.pdf") -> bytes:
    """
    Convertit un PDF (bytes) en DOCX (bytes) en utilisant pdf2docx.

    Raises:
        ImportError : si pdf2docx n'est pas installé
        RuntimeError : si la conversion échoue
    """
    try:
        from pdf2docx import Converter
    except ImportError as exc:
        raise ImportError(
            "La bibliothèque pdf2docx est requise pour la traduction de PDF "
            "avec préservation de mise en page.\n"
            "Installez-la avec : pip install pdf2docx"
        ) from exc

    # pdf2docx nécessite des fichiers sur disque (pas de support bytes natif)
    suffix_pdf = Path(filename).suffix.lower() or ".pdf"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix_pdf) as f_pdf:
        f_pdf.write(pdf_bytes)
        tmp_pdf_path = f_pdf.name

    tmp_docx_path = tmp_pdf_path.replace(suffix_pdf, "_converted.docx")

    try:
        cv = Converter(tmp_pdf_path)
        cv.convert(tmp_docx_path)
        cv.close()

        docx_bytes = Path(tmp_docx_path).read_bytes()
        return docx_bytes
    except Exception as exc:
        raise RuntimeError(f"Échec de conversion PDF → DOCX : {exc}") from exc
    finally:
        try:
            Path(tmp_pdf_path).unlink(missing_ok=True)
        except Exception:
            pass
        try:
            Path(tmp_docx_path).unlink(missing_ok=True)
        except Exception:
            pass


def translate_pdf_to_docx_bytes(pdf_bytes: bytes, filename: str = "document.pdf") -> bytes:
    """
    Traduit un fichier PDF (bytes) FR → EN en préservant la mise en page.

    Pipeline :
      PDF bytes → conversion pdf2docx → DOCX bytes → traduction in-place → DOCX EN bytes

    Args:
        pdf_bytes : contenu binaire du PDF source (français)
        filename  : nom du fichier original (pour les messages de log)

    Returns:
        bytes du DOCX traduit (même mise en page que le PDF original)

    Raises:
        ImportError  : si pdf2docx n'est pas installé
        RuntimeError : si la conversion ou la traduction échoue
    """
    print(f"[pdf_translator] Conversion PDF → DOCX : {filename} ({len(pdf_bytes):,} bytes)")
    docx_bytes = _convert_pdf_to_docx_bytes(pdf_bytes, filename)
    print(f"[pdf_translator] DOCX intermédiaire : {len(docx_bytes):,} bytes — traduction en cours...")

    translated_bytes = translate_docx_bytes(docx_bytes)
    print(f"[pdf_translator] DOCX traduit : {len(translated_bytes):,} bytes")

    return translated_bytes


def convert_docx_bytes_to_pdf_bytes(docx_bytes: bytes) -> Optional[bytes]:
    """
    Convertit un fichier DOCX (bytes) en PDF (bytes) en utilisant win32com (MS Word),
    docx2pdf, ou soffice/libreoffice en fallback.
    Retourne les bytes du PDF ou None en cas d'échec.
    """
    with tempfile.NamedTemporaryFile(delete=False, suffix=".docx") as f_docx:
        f_docx.write(docx_bytes)
        tmp_docx_path = f_docx.name

    tmp_pdf_path = tmp_docx_path.replace(".docx", ".pdf")
    abs_docx = str(Path(tmp_docx_path).resolve())
    abs_pdf = str(Path(tmp_pdf_path).resolve())

    try:
        # Strategy 1: Direct Windows MS Word COM API (win32com)
        try:
            import win32com.client
            import pythoncom
            pythoncom.CoInitialize()
            word = win32com.client.DispatchEx("Word.Application")
            word.Visible = False
            word.DisplayAlerts = 0
            doc = word.Documents.Open(abs_docx)
            doc.SaveAs(abs_pdf, FileFormat=17)  # 17 = wdFormatPDF
            doc.Close(False)
            word.Quit()
            pythoncom.CoUninitialize()
            if Path(abs_pdf).exists() and Path(abs_pdf).stat().st_size > 0:
                print(f"[pdf_translator] Conversion PDF via MS Word COM réussie ({Path(abs_pdf).stat().st_size:,} bytes)")
                return Path(abs_pdf).read_bytes()
        except Exception as e:
            print(f"[pdf_translator] MS Word COM conversion failed: {e}")

        # Strategy 2: docx2pdf
        try:
            from docx2pdf import convert
            convert(abs_docx, abs_pdf)
            if Path(abs_pdf).exists() and Path(abs_pdf).stat().st_size > 0:
                print(f"[pdf_translator] docx2pdf conversion successful")
                return Path(abs_pdf).read_bytes()
        except Exception as e:
            print(f"[pdf_translator] docx2pdf conversion failed: {e}")

        # Strategy 3: LibreOffice (soffice)
        try:
            import subprocess
            cmd = ["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(Path(tmp_docx_path).parent), abs_docx]
            subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=30)
            if Path(abs_pdf).exists() and Path(abs_pdf).stat().st_size > 0:
                return Path(abs_pdf).read_bytes()
        except Exception as e:
            print(f"[pdf_translator] LibreOffice conversion failed: {e}")

        # Strategy 4: Pure Python ReportLab Fallback (Guarantees PDF output without external software)
        try:
            import docx
            from .md_pdf_generator import convert_md_to_pdf
            
            doc_obj = docx.Document(io.BytesIO(docx_bytes))
            md_lines = []
            for p in doc_obj.paragraphs:
                txt = p.text.strip()
                if txt:
                    if p.style and "Heading 1" in p.style.name:
                        md_lines.append(f"# {txt}")
                    elif p.style and "Heading 2" in p.style.name:
                        md_lines.append(f"## {txt}")
                    elif p.style and "Heading 3" in p.style.name:
                        md_lines.append(f"### {txt}")
                    else:
                        md_lines.append(txt)

            for t in doc_obj.tables:
                table_md = []
                for row_idx, r in enumerate(t.rows):
                    cells = [c.text.strip().replace("\n", " ") for c in r.cells]
                    table_md.append("| " + " | ".join(cells) + " |")
                    if row_idx == 0:
                        table_md.append("| " + " | ".join(["---"] * len(cells)) + " |")
                md_lines.extend(table_md)
                md_lines.append("")

            md_content = "\n\n".join(md_lines)
            pdf_bytes = convert_md_to_pdf(md_content)
            if pdf_bytes and len(pdf_bytes) > 0:
                print(f"[pdf_translator] Conversion PDF via ReportLab fallback réussie ({len(pdf_bytes):,} bytes)")
                return pdf_bytes
        except Exception as exc:
            print(f"[pdf_translator] ReportLab fallback conversion failed: {exc}")

        return None
    finally:
        try:
            Path(tmp_docx_path).unlink(missing_ok=True)
        except Exception:
            pass
        try:
            Path(tmp_pdf_path).unlink(missing_ok=True)
        except Exception:
            pass


def is_pdf2docx_available() -> bool:
    """Vérifie si pdf2docx est installé (pour afficher un avertissement dans l'UI)."""
    try:
        import pdf2docx  # noqa: F401
        return True
    except ImportError:
        return False


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("Usage : python -m app.pdf_translator <input.pdf> <output_EN.docx>")
        sys.exit(1)
    input_bytes = Path(sys.argv[1]).read_bytes()
    output_bytes = translate_pdf_to_docx_bytes(input_bytes, filename=sys.argv[1])
    Path(sys.argv[2]).write_bytes(output_bytes)
    print(f"Terminé → {sys.argv[2]}")
