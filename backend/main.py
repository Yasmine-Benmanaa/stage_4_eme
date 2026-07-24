from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pathlib import Path
import re
import shutil
import os
import tempfile
from app.fiche_generator import generate_complete_fiche
from app.output_formatter import format_fiche_module
from app.pdf_word_generator import generate_zip_bundle, generate_pdf, generate_docx
from app.translator import translate_file, translate_text, generate_translation_pdf, translate_fiche_data, generate_translation_zip

app = FastAPI(title="SmartModuleGenerator API")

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


SUPPORTED_TRANSLATION_EXTENSIONS = {".pdf", ".docx", ".pptx", ".txt", ".md"}


import json


@app.post("/translate")
async def translate_course(file: UploadFile = File(...)):
    """Traduit un support de cours FR → EN via LLM (traduction pédagogique)."""
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in SUPPORTED_TRANSLATION_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Format non supporté : {suffix or 'inconnu'}",
        )

    temp_dir = tempfile.mkdtemp(dir=str(UPLOAD_DIR))
    temp_path = Path(temp_dir) / (file.filename or f"upload{suffix}")

    try:
        with temp_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        if suffix in {".txt", ".md"}:
            raw = temp_path.read_text(encoding="utf-8", errors="replace")
            translated = translate_text(raw)
        else:
            translated = translate_file(str(temp_path))

        is_fiche = isinstance(translated, dict)
        return {
            "success": True, 
            "translated": json.dumps(translated) if is_fiche else translated,
            "is_fiche": is_fiche
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


@app.post("/translate-download-pdf")
async def translate_download_pdf(
    text: str = Form(...), 
    filename: str = Form(""),
    is_fiche: bool = Form(False)
):
    """Génère un PDF à partir du texte traduit OU d'un fiche_data JSON."""
    if not text.strip():
        raise HTTPException(status_code=400, detail="Aucun texte traduit à exporter.")

    stem = Path(filename or "cours").stem or "cours"
    title = stem.replace("_", " ").replace("-", " ")
    
    if is_fiche:
        try:
            input_data = json.loads(text)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid fiche JSON: {e}")
    else:
        input_data = text

    pdf_bytes = generate_translation_pdf(input_data, title=f"{title} (EN)")

    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", stem).strip("_") or "cours"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}_en.pdf"',
        },
    )


@app.post("/translate-download-zip")
async def translate_download_zip(
    text: str = Form(...), 
    filename: str = Form(""),
    is_fiche: bool = Form(False)
):
    """Génère un ZIP contenant le PDF et le DOCX à partir du texte traduit OU d'un fiche_data JSON."""
    if not text.strip():
        raise HTTPException(status_code=400, detail="Aucun texte traduit à exporter.")

    stem = Path(filename or "cours").stem or "cours"
    title = stem.replace("_", " ").replace("-", " ")
    
    if is_fiche:
        try:
            input_data = json.loads(text)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid fiche JSON: {e}")
    else:
        input_data = text
        
    zip_bytes = generate_translation_zip(input_data, title=f"{title} (EN)")

    safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", stem).strip("_") or "cours"
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}_en.zip"',
        },
    )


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


@app.post("/translate-fiche")
async def translate_fiche_endpoint(fiche_data: dict = Body(...)):
    """Translate fiche data to English and return translated data + markdown."""
    try:
        translated_fiche = translate_fiche_data(fiche_data)
        translated_markdown = format_fiche_module(translated_fiche, language="en")
        return {
            "success": True,
            "result": translated_fiche,
            "markdown": translated_markdown
        }
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/translate-fiche-download-pdf")
async def translate_fiche_download_pdf(request_body: dict = Body(...)):
    """Translate fiche data and return English PDF. Request body: {"fiche_data": ..., "base_name": "fiche_module"}."""
    try:
        fiche_data = request_body.get("fiche_data")
        base_name = request_body.get("base_name", "fiche_module")
        if not fiche_data:
            raise HTTPException(status_code=400, detail="Missing fiche_data in request body")
        translated_fiche = translate_fiche_data(fiche_data)
        pdf_bytes = generate_pdf(translated_fiche, language="en")
        safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", base_name).strip("_") or "fiche_module"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{safe_name}_en.pdf"',
            },
        )
    except HTTPException:
        raise
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/translate-fiche-download-docx")
async def translate_fiche_download_docx(request_body: dict = Body(...)):
    """Translate fiche data and return English DOCX. Request body: {"fiche_data": ..., "base_name": "fiche_module"}."""
    try:
        fiche_data = request_body.get("fiche_data")
        base_name = request_body.get("base_name", "fiche_module")
        if not fiche_data:
            raise HTTPException(status_code=400, detail="Missing fiche_data in request body")
        translated_fiche = translate_fiche_data(fiche_data)
        docx_bytes = generate_docx(translated_fiche, language="en")
        safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", base_name).strip("_") or "fiche_module"
        return Response(
            content=docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={
                "Content-Disposition": f'attachment; filename="{safe_name}_en.docx"',
            },
        )
    except HTTPException:
        raise
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/translate-fiche-download-zip")
async def translate_fiche_download_zip(request_body: dict = Body(...)):
    """Translate fiche data and return English ZIP (PDF+DOCX). Request body: {"fiche_data": ..., "base_name": "fiche_module"}."""
    try:
        fiche_data = request_body.get("fiche_data")
        base_name = request_body.get("base_name", "fiche_module")
        if not fiche_data:
            raise HTTPException(status_code=400, detail="Missing fiche_data in request body")
        translated_fiche = translate_fiche_data(fiche_data)
        zip_bytes = generate_zip_bundle(translated_fiche, base_name=base_name, language="en")
        safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", base_name).strip("_") or "fiche_module"
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{safe_name}_en.zip"',
            },
        )
    except HTTPException:
        raise
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(exc)) from exc
