"""
SmartModuleGenerator — Point d'entrée principal
================================================
Génère automatiquement une fiche module pédagogique complète
à partir de supports de cours (PDF / DOCX / PPTX).

Usage :
    python -m app.main
    -- ou --
    python app/main.py

La fiche générée est sauvegardée dans outputs/
"""

import sys
from pathlib import Path

# S'assure que la racine du projet est dans sys.path
project_root = Path(__file__).resolve().parents[1]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from app.fiche_generator import generate_complete_fiche
from app.output_formatter import format_fiche_module


# ══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION — Renseigner les métadonnées institutionnelles du module
# (Ces informations ne peuvent pas être extraites automatiquement des cours)
# ══════════════════════════════════════════════════════════════════════════════

MODULE_METADATA = {
    "module_name":        "Advanced BigData",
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

# Dossier source contenant les PDFs du module
SOURCE_PATH = "data/big_data"

# Fichier de sortie
OUTPUT_PATH = "outputs/fiche_module_bigdata.md"


# ══════════════════════════════════════════════════════════════════════════════

def main():
    print("=" * 62)
    print("  SmartModuleGenerator — Génération de Fiche Module")
    print("=" * 62)
    print()

    # ── Génération via LLM ────────────────────────────────────────────────────
    fiche_data = generate_complete_fiche(SOURCE_PATH, MODULE_METADATA)

    # ── Formatage Markdown ────────────────────────────────────────────────────
    print("[INFO] Formatage de la fiche module...")
    fiche_md = format_fiche_module(fiche_data)

    # ── Sauvegarde ────────────────────────────────────────────────────────────
    output = Path(OUTPUT_PATH)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(fiche_md, encoding="utf-8")

    print(f"\n[OK] Fiche module sauvegardee : {output.resolve()}")
    print(f"   {len(fiche_data['classified_outcomes'])} acquis d'apprentissage classifies.")
    print(f"   {fiche_data['documents_count']} document(s) source traite(s).")
    print()
    print("=" * 62)
    print("  Aperçu — 800 premiers caractères")
    print("=" * 62)
    print(fiche_md[:800])


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"\n[ERREUR] lors de l'execution : {e}")

