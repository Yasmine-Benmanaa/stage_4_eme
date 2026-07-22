from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pathlib import Path
import re
import shutil
import os
import tempfile
from app.fiche_generator import generate_complete_fiche
from app.output_formatter import format_fiche_module
from app.pdf_word_generator import generate_zip_bundle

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
