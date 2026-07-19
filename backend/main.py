from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
import shutil
import os
import tempfile
from app.fiche_generator import generate_complete_fiche
from app.output_formatter import format_fiche_module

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


@app.get("/")
def root():
    return {"message": "SmartModuleGenerator API is running"}


@app.post("/generate")
async def generate_module(files: list[UploadFile] = File(...)):
    temp_dir = tempfile.mkdtemp(dir=str(UPLOAD_DIR))
    try:
        for upload in files:
            destination = Path(temp_dir) / upload.filename
            with destination.open("wb") as buffer:
                shutil.copyfileobj(upload.file, buffer)

        # Infer module name from the first uploaded file if possible
        module_name = "Module Généré"
        if files:
            stem = Path(files[0].filename).stem
            module_name = stem.replace("_", " ").replace("-", " ").title()

        metadata = {
            "module_name":        module_name,
            "last_update":        "Septembre 2025",
            "code":               "INFABD-01",
            "he":                 "42h",
            "hne":                "",
            "ects":               "",
            "responsable":        "Rim Bouhaouel (rim.bouhaouel@esprit.tn)",
            "enseignants":        "Rim Bouhaouel, Manel Khamessi, Nesrine Bouazizi, Mariem Glaa, "
                                  "Lilia Gossa, Noura Abddaoui, Med Amine Bouzouita, Jihene Jebri, "
                                  "Marouan Raddaoui",
            "unite_pedagogique":  "GL-BD",
            "unite_enseignement": "Informatique Décisionnelle",
            "prerequis":          "Base de données, Python, Java",
            "niveaux":            "4ème ERP-BI, 4ème DS, 4ème SAE, 4ème TWIN",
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
