from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, JSONResponse
from contextlib import asynccontextmanager
import asyncio
from pathlib import Path
import io
import re
import shutil
import os
import tempfile
import zipfile
from typing import Optional, List, Dict
from pydantic import BaseModel

from app.fiche_generator import generate_complete_fiche
from app.output_formatter import format_fiche_module
from app.pdf_word_generator import generate_zip_bundle
from app.translator import translate_markdown
from app.md_pdf_generator import markdown_to_pdf_bytes
from app.document_to_md import document_file_to_markdown
from app.fiche_auditor import audit_fiche
from app.model_comparator import compare_fiches, compare_batch
from app.time_instrumenter import StageTimer


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        yield
    except (asyncio.CancelledError, KeyboardInterrupt):
        pass


app = FastAPI(title="SmartModuleGenerator API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)


def extract_subject_name(filename: str) -> str:
    """Extrait uniquement le nom de la matière en nettoyant les mentions de chapitres/parties."""
    stem = Path(filename).stem
    clean = stem.replace("_", " ").replace("-", " ")
    clean = re.sub(r"\b(?:chapitre|chap|ch|partie|part|section|slide|doc|cours)\b\s*\d*", "", clean, flags=re.IGNORECASE)
    clean = re.sub(r"^\d+\s*|\s*\d+$", "", clean).strip()
    if not clean:
        clean = stem.replace("_", " ").replace("-", " ").strip()
    return clean.title()


@app.get("/")
def root():
    return {"message": "SmartModuleGenerator API is running"}


@app.post("/generate")
async def generate_module(files: list[UploadFile] = File(...), subject_name: str = Form("")):
    temp_dir = tempfile.mkdtemp(dir=str(UPLOAD_DIR))
    try:
        for upload in files:
            destination = Path(temp_dir) / upload.filename
            with destination.open("wb") as buffer:
                shutil.copyfileobj(upload.file, buffer)

        # Use provided subject name or extract from filename as fallback
        if subject_name.strip():
            module_name = subject_name.strip()
        elif files:
            module_name = extract_subject_name(files[0].filename)

        metadata = {
            "module_name":        module_name,
            "last_update":        "",
            "code":               "",
            "he":                 "h",
            "hne":                "",
            "ects":               "",
            "responsable":        "",
            "enseignants":        " ",
                                
            "unite_pedagogique":  "",
            "unite_enseignement": "",
            "prerequis":          "",
            "niveaux":            "",
        }

        result = generate_complete_fiche(temp_dir, metadata)
        try:
            markdown_content = format_fiche_module(result)
        except Exception as e:
            print(f"[ERROR] Failed to format fiche module: {e}")
            markdown_content = ""

        return {
            "success": True,
            "result": result,
            "markdown": markdown_content
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


@app.post("/generate-download")
async def generate_download(files: list[UploadFile] = File(...), subject_name: str = Form("")):
    """
    Génère la fiche module complète et retourne un ZIP contenant
    à la fois le fichier PDF et le fichier DOCX.
    """
    temp_dir = tempfile.mkdtemp(dir=str(UPLOAD_DIR))
    try:
        for upload in files:
            destination = Path(temp_dir) / upload.filename
            with destination.open("wb") as buffer:
                shutil.copyfileobj(upload.file, buffer)

        # Use provided subject name or extract from filename as fallback
        if subject_name.strip():
            module_name = subject_name.strip()
            clean_name = subject_name.strip().lower()
            clean_name = re.sub(r"[^a-z0-9]+", "_", clean_name).strip("_")
            base_name = f"fiche_module_{clean_name}"
        elif files:
            module_name = extract_subject_name(files[0].filename)
            stem = Path(files[0].filename).stem
            clean_name = stem.lower().replace(" ", "_").replace("-", "_")
            clean_name = "".join(
                c for c in clean_name if c.isalnum() or c == "_"
            )
            base_name = f"fiche_module_{clean_name}"

        metadata = {
            "module_name":        module_name,
            "last_update":        "",
            "code":               "",
            "he":                 "",
            "hne":                "",
            "ects":               "",
            "responsable":        "",
            "enseignants":        "",
            "unite_pedagogique":  "",
            "unite_enseignement": "",
            "prerequis":          "",
            "niveaux":            "",
        }

        print(f"[INFO] Generating fiche module for download: {module_name}")
        result = generate_complete_fiche(temp_dir, metadata)

        print("[INFO] Generating PDF and DOCX files...")
        zip_bytes = generate_zip_bundle(result, base_name)
        print(f"[INFO] ZIP bundle ready: {len(zip_bytes):,} bytes")

        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{base_name}.zip"',
            },
        )

    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


# ═══════════════════════════════════════════════════════════════════════════════
# ENDPOINTS TRADUCTION FR → EN
# ═══════════════════════════════════════════════════════════════════════════════

class TranslateRequest(BaseModel):
    content: str
    filename: Optional[str] = ""
    model: Optional[str] = None
    validate_structure: Optional[bool] = True


class TranslateDownloadRequest(BaseModel):
    content: str
    filename: Optional[str] = "fiche_module"
    model: Optional[str] = None
    validate_structure: Optional[bool] = True


OUTPUT_TRANSLATIONS_DIR = Path("outputs") / "translations"
try:
    if OUTPUT_TRANSLATIONS_DIR.exists() and not OUTPUT_TRANSLATIONS_DIR.is_dir():
        OUTPUT_TRANSLATIONS_DIR.rename(str(OUTPUT_TRANSLATIONS_DIR) + "_conflict")
    OUTPUT_TRANSLATIONS_DIR.mkdir(parents=True, exist_ok=True)
except Exception as _e:
    OUTPUT_TRANSLATIONS_DIR = Path("outputs")
    try:
        OUTPUT_TRANSLATIONS_DIR.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass


@app.post("/translate")
async def translate_endpoint(req: TranslateRequest):
    """
    Traduit un contenu Markdown pédagogique du français vers l'anglais.

    - Préserve la structure Markdown (titres, tableaux, codes AA, etc.)
    - Respecte les équivalents officiels des verbes de Bloom
    - Retourne le Markdown traduit + métadonnées de validation
    """
    if not req.content or not req.content.strip():
        raise HTTPException(status_code=400, detail="Contenu vide à traduire.")

    print(f"[INFO] Demande de traduction : {len(req.content)} caractères"
          + (f" (fichier: {req.filename})" if req.filename else ""))

    try:
        result = translate_markdown(
            content=req.content,
            model=req.model,
            validate=bool(req.validate_structure),
        )
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Erreur de traduction : {exc}") from exc

    # Sauvegarde locale côté serveur pour audit
    try:
        base = "translated"
        if req.filename:
            base = Path(req.filename).stem
        safe_base = re.sub(r"[^A-Za-z0-9_\-]+", "_", base).strip("_") or "translated"
        out_md = OUTPUT_TRANSLATIONS_DIR / f"{safe_base}_en.md"
        out_md.write_text(result["translated"], encoding="utf-8")
        print(f"[INFO] Traduction sauvegardée : {out_md}")
    except Exception:
        pass

    return {
        "success": True,
        "translated": result["translated"],
        "warnings": result.get("warnings", []),
        "retries": result.get("retries", 0),
        "valid": result.get("valid", False),
    }


@app.post("/translate-download-pdf")
async def translate_download_pdf_endpoint(req: TranslateDownloadRequest):
    """
    Traduit un contenu Markdown pédagogique FR→EN puis retourne
    directement le PDF téléchargeable de la version anglaise.
    """
    if not req.content or not req.content.strip():
        raise HTTPException(status_code=400, detail="Contenu vide à traduire.")

    print(f"[INFO] Demande traduction + PDF : {len(req.content)} caractères")

    # ── 1. Traduction ──────────────────────────────────────────────────────
    try:
        result = translate_markdown(
            content=req.content,
            model=req.model,
            validate=bool(req.validate_structure),
        )
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500, detail=f"Erreur lors de la traduction : {exc}"
        ) from exc

    translated = result["translated"]
    if not translated or not translated.strip():
        raise HTTPException(
            status_code=500, detail="La traduction a retourné un contenu vide."
        )

    # ── 2. Génération du PDF ───────────────────────────────────────────────
    try:
        pdf_bytes = markdown_to_pdf_bytes(translated)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500, detail=f"Erreur lors de la génération du PDF : {exc}"
        ) from exc

    # ── 3. Nom de fichier téléchargé ───────────────────────────────────────
    base = "fiche_module"
    if req.filename:
        base = Path(req.filename).stem
    safe_base = re.sub(r"[^A-Za-z0-9_\-]+", "_", base).strip("_") or "fiche_module"
    download_name = f"{safe_base}_EN.pdf"

    # Sauvegarde côté serveur
    try:
        out_md = OUTPUT_TRANSLATIONS_DIR / f"{safe_base}_en.md"
        out_pdf = OUTPUT_TRANSLATIONS_DIR / f"{safe_base}_EN.pdf"
        out_md.write_text(translated, encoding="utf-8")
        out_pdf.write_bytes(pdf_bytes)
        print(f"[INFO] Sorties sauvegardées : {out_md} / {out_pdf} ({len(pdf_bytes):,} bytes)")
    except Exception:
        pass

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{download_name}"',
        },
    )


@app.post("/markdown-to-pdf")
async def markdown_to_pdf_endpoint(
    content: str = Body(..., embed=True),
    filename: str = Body("document", embed=True),
):
    """
    Convertit un Markdown (déjà traduit ou non) en PDF téléchargeable.
    Endpoint utilitaire pour les clients qui veulent générer le PDF
    sans repasser par une nouvelle traduction.
    """
    if not content or not content.strip():
        raise HTTPException(status_code=400, detail="Contenu Markdown vide.")

    try:
        pdf_bytes = markdown_to_pdf_bytes(content)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500, detail=f"Erreur de génération PDF : {exc}"
        ) from exc

    safe_base = re.sub(r"[^A-Za-z0-9_\-]+", "_", Path(filename).stem).strip("_") or "document"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_base}.pdf"',
        },
    )


SUPPORTED_TRANSLATE_EXT = {
    ".pdf", ".docx", ".doc", ".pptx", ".ppt",
    ".txt", ".md", ".markdown",
}


def _safe_base_from_filename(filename: str, fallback: str) -> str:
    base = Path(filename).stem if filename else fallback
    return re.sub(r"[^A-Za-z0-9_\-]+", "_", base).strip("_") or fallback


@app.post("/translate-file")
async def translate_file_endpoint(
    file: UploadFile = File(...),
    model: Optional[str] = Form(None),
    validate_structure: bool = Form(True),
):
    """
    Upload d'un fichier pédagogique (PDF / DOCX / PPTX / DOC / PPT / TXT / MD)
    → Extraction + structuration en Markdown → Traduction FR→EN.

    Retourne :
      { success, original_md, translated, warnings, retries, valid, extraction_meta }
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="Nom de fichier manquant.")

    ext = Path(file.filename).suffix.lower()
    if ext not in SUPPORTED_TRANSLATE_EXT:
        raise HTTPException(
            status_code=400,
            detail=f"Format de fichier non supporté ({ext}). "
                   f"Formats supportés : {', '.join(sorted(SUPPORTED_TRANSLATE_EXT))}",
        )

    try:
        raw_bytes = await file.read()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Échec de lecture du fichier : {exc}") from exc

    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Fichier vide.")

    # ── 1. Extraction + Markdown structuré ─────────────────────────────────
    try:
        original_md, extraction_meta = document_file_to_markdown(
            file_path=file.filename,
            file_bytes=raw_bytes,
        )
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de l'extraction du texte : {exc}",
        ) from exc

    if not original_md or not original_md.strip():
        raise HTTPException(
            status_code=422,
            detail="Aucun texte exploitable n'a pu être extrait de ce fichier.",
        )

    print(f"[INFO] Traduction de fichier : {file.filename} "
          f"({len(raw_bytes):,} bytes, {extraction_meta['chars_md']:,} caractères MD)")

    # ── 2. Traduction ──────────────────────────────────────────────────────
    try:
        result = translate_markdown(
            content=original_md,
            model=model,
            validate=bool(validate_structure),
        )
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500, detail=f"Erreur de traduction : {exc}"
        ) from exc

    # ── 3. Sauvegarde audit ────────────────────────────────────────────────
    try:
        safe_base = _safe_base_from_filename(file.filename, "translated_file")
        out_orig = OUTPUT_TRANSLATIONS_DIR / f"{safe_base}_FR.md"
        out_en = OUTPUT_TRANSLATIONS_DIR / f"{safe_base}_EN.md"
        out_orig.write_text(original_md, encoding="utf-8")
        out_en.write_text(result["translated"], encoding="utf-8")
        print(f"[INFO] Sauvegarde audit : {out_orig} / {out_en}")
    except Exception:
        pass

    return {
        "success": True,
        "filename": file.filename,
        "original_md": original_md,
        "translated": result["translated"],
        "warnings": result.get("warnings", []),
        "retries": result.get("retries", 0),
        "valid": result.get("valid", False),
        "extraction_meta": extraction_meta,
    }


@app.post("/translate-file-download-pdf")
async def translate_file_download_pdf_endpoint(
    file: UploadFile = File(...),
    model: Optional[str] = Form(None),
    validate_structure: bool = Form(True),
):
    """
    Upload d'un fichier pédagogique → Extraction → Traduction → PDF EN téléchargeable.
    Retourne directement le binaire PDF.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="Nom de fichier manquant.")

    ext = Path(file.filename).suffix.lower()
    if ext not in SUPPORTED_TRANSLATE_EXT:
        raise HTTPException(
            status_code=400,
            detail=f"Format non supporté ({ext}). "
                   f"Formats acceptés : {', '.join(sorted(SUPPORTED_TRANSLATE_EXT))}",
        )

    try:
        raw_bytes = await file.read()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Échec de lecture du fichier : {exc}") from exc

    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Fichier vide.")

    # ── 1. Extraction ──────────────────────────────────────────────────────
    try:
        original_md, extraction_meta = document_file_to_markdown(
            file_path=file.filename,
            file_bytes=raw_bytes,
        )
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Erreur d'extraction du document : {exc}",
        ) from exc

    if not original_md or not original_md.strip():
        raise HTTPException(
            status_code=422,
            detail="Aucun texte exploitable extrait du fichier.",
        )

    print(f"[INFO] Traduction fichier + PDF : {file.filename} "
          f"({extraction_meta['chars_md']:,} caractères MD)")

    # ── 2. Traduction ──────────────────────────────────────────────────────
    try:
        result = translate_markdown(
            content=original_md,
            model=model,
            validate=bool(validate_structure),
        )
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500, detail=f"Erreur de traduction : {exc}"
        ) from exc

    translated = result["translated"]
    if not translated or not translated.strip():
        raise HTTPException(
            status_code=500, detail="La traduction a retourné un contenu vide."
        )

    # ── 3. Génération du PDF ───────────────────────────────────────────────
    try:
        pdf_bytes = markdown_to_pdf_bytes(translated)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500, detail=f"Erreur de génération du PDF : {exc}"
        ) from exc

    # ── 4. Nom & sauvegardes ───────────────────────────────────────────────
    safe_base = _safe_base_from_filename(file.filename, "translated_file")
    download_name = f"{safe_base}_EN.pdf"

    try:
        out_orig = OUTPUT_TRANSLATIONS_DIR / f"{safe_base}_FR.md"
        out_md = OUTPUT_TRANSLATIONS_DIR / f"{safe_base}_EN.md"
        out_pdf = OUTPUT_TRANSLATIONS_DIR / download_name
        out_orig.write_text(original_md, encoding="utf-8")
        out_md.write_text(translated, encoding="utf-8")
        out_pdf.write_bytes(pdf_bytes)
        print(f"[INFO] Sorties : {out_orig} / {out_md} / {out_pdf} ({len(pdf_bytes):,} bytes)")
    except Exception:
        pass

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{download_name}"',
        },
    )


# ═══════════════════════════════════════════════════════════════════════════════
# ENDPOINTS TRADUCTION AVEC PRÉSERVATION DE MISE EN PAGE (in-place)
# ═══════════════════════════════════════════════════════════════════════════════

SUPPORTED_INPLACE_EXT = {".docx", ".doc", ".pdf"}


@app.post("/translate-file-inplace")
async def translate_file_inplace_endpoint(
    file: UploadFile = File(...),
):
    """
    Traduit un fichier pédagogique (DOCX ou PDF) FR → EN en préservant
    INTÉGRALEMENT la mise en page originale (tableaux, polices, couleurs,
    logos, espacements, bordures, etc.).

    - DOCX : traduction directe en parcourant le XML des runs.
    - PDF  : conversion PDF → DOCX via pdf2docx, puis traduction DOCX in-place.

    Retourne le fichier DOCX traduit en téléchargement direct.
    Le document résultant est visuellement identique à l'original :
    seul le texte a changé de langue.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="Nom de fichier manquant.")

    ext = Path(file.filename).suffix.lower()
    if ext not in SUPPORTED_INPLACE_EXT:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Format non supporté pour la traduction in-place ({ext}). "
                f"Formats supportés : {', '.join(sorted(SUPPORTED_INPLACE_EXT))}"
            ),
        )

    try:
        raw_bytes = await file.read()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Échec de lecture du fichier : {exc}") from exc

    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Fichier vide.")

    safe_base = _safe_base_from_filename(file.filename, "fiche_module")

    # ── Traduction in-place ────────────────────────────────────────────────
    if ext == ".docx" or ext == ".doc":
        try:
            from app.docx_translator import translate_docx_bytes
        except ImportError as exc:
            raise HTTPException(
                status_code=500,
                detail=f"Module docx_translator non disponible : {exc}",
            ) from exc

        print(f"[INFO] Traduction DOCX in-place : {file.filename} ({len(raw_bytes):,} bytes)")
        try:
            translated_docx_bytes = translate_docx_bytes(raw_bytes)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            raise HTTPException(
                status_code=500,
                detail=f"Erreur lors de la traduction DOCX : {exc}",
            ) from exc

    elif ext == ".pdf":
        try:
            from app.pdf_translator import translate_pdf_to_docx_bytes, is_pdf2docx_available
        except ImportError as exc:
            raise HTTPException(
                status_code=500,
                detail=f"Module pdf_translator non disponible : {exc}",
            ) from exc

        if not is_pdf2docx_available():
            raise HTTPException(
                status_code=501,
                detail=(
                    "La bibliothèque pdf2docx est requise pour traduire des PDFs avec "
                    "préservation de mise en page. "
                    "Installez-la avec : pip install pdf2docx"
                ),
            )

        print(f"[INFO] Traduction PDF in-place (PDF→DOCX→traduit) : {file.filename} ({len(raw_bytes):,} bytes)")
        try:
            translated_docx_bytes = translate_pdf_to_docx_bytes(raw_bytes, filename=file.filename)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            raise HTTPException(
                status_code=500,
                detail=f"Erreur lors de la traduction PDF : {exc}",
            ) from exc

    # ── Convertir le DOCX traduit en version PDF correspondante ───────────
    from app.pdf_translator import convert_docx_bytes_to_pdf_bytes
    translated_pdf_bytes = convert_docx_bytes_to_pdf_bytes(translated_docx_bytes)

    # ── Emballer les 2 versions (.docx et .pdf) dans un unique fichier ZIP ─
    import zipfile
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        # 1. Version Word (.docx)
        zf.writestr(f"{safe_base}_EN.docx", translated_docx_bytes)
        # 2. Version PDF (.pdf) si la conversion a réussi
        if translated_pdf_bytes:
            zf.writestr(f"{safe_base}_EN.pdf", translated_pdf_bytes)

    zip_bytes = zip_buffer.getvalue()
    download_zip_name = f"{safe_base}_EN_pack.zip"

    # ── Sauvegarde audit ───────────────────────────────────────────────────
    try:
        (OUTPUT_TRANSLATIONS_DIR / f"{safe_base}_EN.docx").write_bytes(translated_docx_bytes)
        if translated_pdf_bytes:
            (OUTPUT_TRANSLATIONS_DIR / f"{safe_base}_EN.pdf").write_bytes(translated_pdf_bytes)
        print(f"[INFO] Pack ZIP (DOCX + PDF) sauvegardé ({len(zip_bytes):,} bytes)")
    except Exception:
        pass

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{download_zip_name}"',
        },
    )


@app.get("/translate-inplace-available")
async def translate_inplace_available():
    """
    Retourne les capacités de traduction in-place disponibles sur ce serveur.
    Utilisé par le frontend pour afficher ou masquer l'option.
    """
    try:
        from app.pdf_translator import is_pdf2docx_available
        pdf_ok = is_pdf2docx_available()
    except Exception:
        pdf_ok = False

    try:
        from app.docx_translator import translate_docx_bytes  # noqa: F401
        docx_ok = True
    except Exception:
        docx_ok = False

    return {
        "docx_inplace": docx_ok,
        "pdf_inplace": pdf_ok,
        "supported_formats": (
            [".docx", ".pdf"] if docx_ok and pdf_ok
            else ([".docx"] if docx_ok else ([".pdf"] if pdf_ok else []))
        ),
    }


# ═══════════════════════════════════════════════════════════════════════════════
# ENDPOINT TRADUCTION AVEC TEMPLATE OFFICIEL ANGLAIS
# ═══════════════════════════════════════════════════════════════════════════════

SUPPORTED_TEMPLATE_EXT = {".pdf", ".docx", ".doc", ".pptx", ".ppt", ".txt", ".md"}


@app.post("/translate-file-template")
async def translate_file_template_endpoint(
    file: UploadFile = File(...),
):
    """
    Traduit une fiche module pédagogique FR → EN en utilisant le template
    HTML officiel anglais.

    Pipeline :
      1. Extraction du texte brut (PDF / DOCX / PPTX / TXT / MD)
      2. Parsing des données structurées (métadonnées, objectif, acquis,
         séances, évaluation, références)
      3. Traduction FR → EN des champs textuels via LLM (batch)
      4. Injection dans le template HTML Jinja2 officiel
      5. Génération du PDF via WeasyPrint

    Toutes les fiches traduites auront exactement la même présentation,
    les mêmes tableaux, les mêmes sections et les mêmes styles.
    Seul le contenu change d'une matière à l'autre.

    Retourne : PDF téléchargeable de la fiche en anglais.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="Nom de fichier manquant.")

    ext = Path(file.filename).suffix.lower()
    if ext not in SUPPORTED_TEMPLATE_EXT:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Format non supporté ({ext}). "
                f"Formats acceptés : {', '.join(sorted(SUPPORTED_TEMPLATE_EXT))}"
            ),
        )

    try:
        raw_bytes = await file.read()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Échec de lecture du fichier : {exc}") from exc

    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Fichier vide.")

    # ── 1. Extraction du texte brut ────────────────────────────────────────
    tmp_path: Optional[str] = None
    if ext in {".txt", ".md"}:
        raw_text = raw_bytes.decode("utf-8", errors="replace")
    else:
        try:
            from app.document_reader import extract_text as _extract_text
            import tempfile

            suffix = ext or ".bin"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tf:
                tf.write(raw_bytes)
                tmp_path = tf.name
            
            # so coordinate-based evaluation extraction can re-open it.
            raw_text = _extract_text(tmp_path)
        except Exception as exc:
            # Clean up if extraction itself fails
            if tmp_path:
                try:
                    Path(tmp_path).unlink(missing_ok=True)
                except Exception:
                    pass
            import traceback
            traceback.print_exc()
            raise HTTPException(
                status_code=500,
                detail=f"Erreur lors de l'extraction du texte : {exc}",
            ) from exc

    if not raw_text or not raw_text.strip():
        if tmp_path:
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except Exception:
                pass
        raise HTTPException(
            status_code=422,
            detail="Aucun texte exploitable n'a pu être extrait de ce fichier.",
        )

    print(f"[INFO] Traduction template : {file.filename} "
          f"({len(raw_bytes):,} bytes, {len(raw_text):,} chars extraits)")

    # ── 2–4. Extraction + Traduction + Rendu PDF/DOCX ───────────────────────
    try:
        from app.template_renderer import render_translated_fiche_pdf, render_translated_fiche_docx
        print(f"[INFO] Generating PDF...")
        pdf_bytes = render_translated_fiche_pdf(raw_text, tmp_path)
        print(f"[INFO] PDF generated: {len(pdf_bytes):,} bytes, starts with {pdf_bytes[:10]}")
        if not pdf_bytes:
            raise ValueError("PDF generation returned empty bytes")
        
        print(f"[INFO] Generating DOCX...")
        docx_bytes = render_translated_fiche_docx(raw_text, tmp_path)
        print(f"[INFO] DOCX generated: {len(docx_bytes):,} bytes, starts with {docx_bytes[:10]}")
        if not docx_bytes:
            raise ValueError("DOCX generation returned empty bytes")
    except ImportError as exc:
        raise HTTPException(
            status_code=501,
            detail=(
                f"Moteur de rendu non disponible : {exc}. "
                "Installez les dépendances requises."
            ),
        ) from exc
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Erreur lors de la génération des fichiers : {exc}",
        ) from exc
    finally:
        # Always clean up the temp file after rendering is complete
        if tmp_path:
            try:
                Path(tmp_path).unlink(missing_ok=True)
            except Exception:
                pass

    # ── 5. Nom du fichier et sauvegarde audit ──────────────────────────────
    safe_base = _safe_base_from_filename(file.filename, "fiche_module")
    download_name = f"{safe_base}_EN_official"

    try:
        out_pdf = OUTPUT_TRANSLATIONS_DIR / f"{download_name}.pdf"
        out_docx = OUTPUT_TRANSLATIONS_DIR / f"{download_name}.docx"
        out_pdf.write_bytes(pdf_bytes)
        out_docx.write_bytes(docx_bytes)
        print(f"[INFO] Fichiers officiels sauvegardés : {out_pdf} ({len(pdf_bytes):,} bytes), {out_docx} ({len(docx_bytes):,} bytes)")
    except Exception:
        pass

    # ── 6. Retourner un ZIP PDF + DOCX ───────────────────────────────────
    print(f"[INFO] Creating ZIP with PDF ({len(pdf_bytes):,} bytes) and DOCX ({len(docx_bytes):,} bytes)...")
    import zipfile
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        pdf_filename = f"{download_name}.pdf"
        docx_filename = f"{download_name}.docx"
        
        zf.writestr(pdf_filename, pdf_bytes)
        print(f"[INFO] Added to ZIP: {pdf_filename}")
        
        zf.writestr(docx_filename, docx_bytes)
        print(f"[INFO] Added to ZIP: {docx_filename}")

    zip_bytes = zip_buf.getvalue()
    print(f"[INFO] ZIP created successfully: {len(zip_bytes):,} bytes, contains {len(zip_buf.getvalue()) > 0}")
    
    # Verify ZIP contents
    try:
        import zipfile as zf
        with zf.ZipFile(io.BytesIO(zip_bytes), 'r') as test_zip:
            files_in_zip = test_zip.namelist()
            print(f"[INFO] ZIP verification: {len(files_in_zip)} files - {files_in_zip}")
    except Exception as e:
        print(f"[WARN] ZIP verification failed: {e}")

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{download_name}.zip"',
        },
    )


# ═══════════════════════════════════════════════════════════════════════════════
# MODULE 1 — ENDPOINT AUDIT D'UNE ANCIENNE FICHE MODULE
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/api/audit-fiche")
async def audit_fiche_endpoint(file: UploadFile = File(...)):
    """
    Analyse automatiquement une fiche module importée (PDF/DOCX/TXT/MD),
    détecte les erreurs/incohérences pédagogiques et produit un rapport de diagnostic complet.
    """
    temp_dir = tempfile.mkdtemp(dir=str(UPLOAD_DIR))
    temp_file = Path(temp_dir) / file.filename
    try:
        with temp_file.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        timer = StageTimer()
        timer.start_stage("evaluation_time_ms")
        report = audit_fiche(str(temp_file))
        timer.stop_stage("evaluation_time_ms")
        
        report["execution_metrics"] = timer.get_summary()
        return JSONResponse(content=report)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erreur lors de l'audit de la fiche : {exc}") from exc
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


# ═══════════════════════════════════════════════════════════════════════════════
# MODULE 2 — ENDPOINTS COMPARAISON MISTRAL VS QWEN2.5 (QUALITÉ PÉDAGOGIQUE)
# ═══════════════════════════════════════════════════════════════════════════════

@app.post("/api/compare-models")
async def compare_models_endpoint(
    mistral_file: UploadFile = File(...),
    qwen_file: UploadFile = File(...),
    course_supports: Optional[list[UploadFile]] = File(None),
    mistral_time_ms: Optional[float] = Form(None),
    qwen_time_ms: Optional[float] = Form(None)
):
    """
    Compare deux fiches modules générées par Mistral et Qwen2.5 pour la même matière.
    Évalue la qualité pédagogique sur 6 critères /100 et recommande le meilleur résultat.
    Le temps d'exécution (Module 3) est transmis à titre indicatif et exclu du calcul de qualité.
    """
    temp_dir = tempfile.mkdtemp(dir=str(UPLOAD_DIR))
    try:
        mistral_path = Path(temp_dir) / f"mistral_{mistral_file.filename}"
        with mistral_path.open("wb") as b:
            shutil.copyfileobj(mistral_file.file, b)

        qwen_path = Path(temp_dir) / f"qwen_{qwen_file.filename}"
        with qwen_path.open("wb") as b:
            shutil.copyfileobj(qwen_file.file, b)

        support_paths = []
        if course_supports:
            for idx, sup in enumerate(course_supports):
                spath = Path(temp_dir) / f"support_{idx}_{sup.filename}"
                with spath.open("wb") as b:
                    shutil.copyfileobj(sup.file, b)
                support_paths.append(str(spath))

        timer = StageTimer()
        timer.start_stage("evaluation_time_ms")
        result = compare_fiches(
            mistral_input=str(mistral_path),
            qwen_input=str(qwen_path),
            course_support_input=support_paths if support_paths else None,
            mistral_time_ms=mistral_time_ms,
            qwen_time_ms=qwen_time_ms
        )
        timer.stop_stage("evaluation_time_ms")
        result["comparison_execution_metrics"] = timer.get_summary()

        return JSONResponse(content=result)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erreur lors de la comparaison des modèles : {exc}") from exc
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


@app.post("/api/compare-models/batch")
async def compare_models_batch_endpoint(
    files: List[UploadFile] = File(...)
):
    """
    Comparaison batch sur plusieurs matières.
    Accepte une liste de fichiers où les paires sont identifiées par leur nom (ex: matiere_mistral.txt vs matiere_qwen.txt).
    """
    temp_dir = tempfile.mkdtemp(dir=str(UPLOAD_DIR))
    try:
        saved_files: Dict[str, Dict[str, str]] = {}
        
        for upload in files:
            fname = upload.filename
            dest = Path(temp_dir) / fname
            with dest.open("wb") as b:
                shutil.copyfileobj(upload.file, b)
                
            # Identifier la matière et le modèle depuis le nom de fichier
            lname = fname.lower()
            subject_key = re.sub(r"(mistral|qwen2?\.?5?|fiche|_|-|\.pdf|\.docx|\.txt)", "", lname, flags=re.I).strip("_ -")
            if not subject_key:
                subject_key = "Matière_" + str(len(saved_files) + 1)
                
            if subject_key not in saved_files:
                saved_files[subject_key] = {}
                
            if "mistral" in lname:
                saved_files[subject_key]["mistral"] = str(dest)
            elif "qwen" in lname:
                saved_files[subject_key]["qwen"] = str(dest)
            elif "support" in lname or "cours" in lname:
                saved_files[subject_key]["support"] = str(dest)
            else:
                if "mistral" not in saved_files[subject_key]:
                    saved_files[subject_key]["mistral"] = str(dest)
                elif "qwen" not in saved_files[subject_key]:
                    saved_files[subject_key]["qwen"] = str(dest)

        pairs = []
        for subj, fdict in saved_files.items():
            if "mistral" in fdict and "qwen" in fdict:
                pairs.append({
                    "subject": subj.title().replace("_", " "),
                    "mistral_file": fdict["mistral"],
                    "qwen_file": fdict["qwen"],
                    "support_file": fdict.get("support")
                })
                
        if not pairs:
            raise HTTPException(
                status_code=400,
                detail="Impossible de coupler les fichiers par paire Mistral / Qwen. Assurez-vous d'inclure 'mistral' et 'qwen' dans les noms de fichiers."
            )
            
        batch_result = compare_batch(pairs)
        return JSONResponse(content=batch_result)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erreur lors de la comparaison batch : {exc}") from exc
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


# ═══════════════════════════════════════════════════════════════════════════════
# MODULE RAG — CHATBOT PÉDAGOGIQUE (upload + questions + chat libre FR/EN)
# ═══════════════════════════════════════════════════════════════════════════════

from app.rag_service import (
    get_or_create_session,
    get_session,
    delete_session,
    rag_answer,
    rag_stream,
    PREDEFINED_QUESTIONS,
)
from fastapi.responses import StreamingResponse


SUPPORTED_RAG_EXT = {
    ".pdf", ".docx", ".doc", ".pptx", ".ppt", ".txt", ".md", ".markdown",
}


@app.post("/api/rag/upload")
async def rag_upload_endpoint(
    files: List[UploadFile] = File(...),
    session_id: Optional[str] = Form(None),
):
    """
    Upload de fichiers dans la session RAG (fiches modules, supports de cours).

    - Crée une nouvelle session si session_id est absent ou inconnu.
    - Ajoute les fichiers à une session existante pour enrichir le contexte.
    - Accepte : PDF, DOCX, PPTX, TXT, MD.
    - Retourne le session_id à conserver côté client pour les appels /api/rag/chat.
    """
    store = get_or_create_session(session_id)
    results = []
    errors = []

    for upload in files:
        fname = upload.filename or "fichier_inconnu"
        ext = Path(fname).suffix.lower()

        if ext not in SUPPORTED_RAG_EXT:
            errors.append({
                "filename": fname,
                "error": f"Format non supporté ({ext}). Acceptés : {', '.join(sorted(SUPPORTED_RAG_EXT))}",
            })
            continue

        try:
            raw_bytes = await upload.read()
        except Exception as exc:
            errors.append({"filename": fname, "error": f"Erreur de lecture : {exc}"})
            continue

        if not raw_bytes:
            errors.append({"filename": fname, "error": "Fichier vide."})
            continue

        try:
            n_chunks = store.add_file(fname, raw_bytes)
            results.append({"filename": fname, "chunks": n_chunks, "status": "ok"})
            print(f"[RAG] Uploaded: {fname} → {n_chunks} chunks (session {store.session_id})")
        except Exception as exc:
            import traceback
            traceback.print_exc()
            errors.append({"filename": fname, "error": str(exc)})

    return JSONResponse({
        "session_id": store.session_id,
        "files_processed": len(results),
        "files_failed": len(errors),
        "results": results,
        "errors": errors,
        "store_info": store.info(),
    })


class RagChatRequest(BaseModel):
    session_id: str
    question: str
    model: Optional[str] = None
    stream: Optional[bool] = False


@app.post("/api/rag/chat")
async def rag_chat_endpoint(req: RagChatRequest):
    """
    Pose une question au chatbot RAG.

    - Répond uniquement à partir des documents uploadés dans la session.
    - Détecte automatiquement la langue (FR ou EN) et répond dans la même langue.
    - Si stream=false : retourne { answer, session_id, sources }
    - Si stream=true  : retourne un flux SSE text/event-stream
    """
    if not req.question or not req.question.strip():
        raise HTTPException(status_code=400, detail="Question vide.")

    store = get_session(req.session_id)
    if store is None:
        raise HTTPException(
            status_code=404,
            detail=f"Session RAG '{req.session_id}' introuvable. Uploadez d'abord vos fichiers.",
        )

    # ── Mode streaming SSE ────────────────────────────────────────────────
    if req.stream:
        def _generate():
            try:
                for token in rag_stream(store, req.question.strip(), model=req.model):
                    # Format SSE : "data: <token>\n\n"
                    safe_token = token.replace("\n", "\\n")
                    yield f"data: {safe_token}\n\n"
                yield "data: [DONE]\n\n"
            except Exception as exc:
                yield f"data: [ERROR] {exc}\n\n"

        return StreamingResponse(
            _generate(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    # ── Mode non-streaming ────────────────────────────────────────────────
    try:
        answer = rag_answer(store, req.question.strip(), model=req.model)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Erreur RAG : {exc}") from exc

    # Sources utilisées
    top_chunks = store.search(req.question.strip())
    sources = list(dict.fromkeys(c.source for c in top_chunks))  # dédupliqué, ordre conservé

    return JSONResponse({
        "answer": answer,
        "session_id": req.session_id,
        "sources": sources,
    })


@app.get("/api/rag/questions")
async def rag_predefined_questions():
    """
    Retourne la liste complète des questions prédéfinies (FR + EN),
    organisées par catégorie : structure, bloom, content.
    """
    return JSONResponse({"questions": PREDEFINED_QUESTIONS})


@app.get("/api/rag/session/{session_id}")
async def rag_session_info(session_id: str):
    """
    Retourne les informations de la session RAG :
    fichiers chargés, nombre de chunks, horodatages.
    """
    store = get_session(session_id)
    if store is None:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' introuvable.")
    return JSONResponse(store.info())


@app.delete("/api/rag/session/{session_id}")
async def rag_delete_session(session_id: str):
    """Supprime une session RAG et libère la mémoire."""
    deleted = delete_session(session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' introuvable.")
    return JSONResponse({"deleted": True, "session_id": session_id})
