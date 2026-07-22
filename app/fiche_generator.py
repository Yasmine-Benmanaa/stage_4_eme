# app/fiche_generator.py
"""
Orchestrateur principal de génération de fiche module complète.
Coordonne la lecture des cours, les appels LLM (Ollama/Mistral)
et la classification Bloom pour produire toutes les sections
de la fiche module pédagogique.
"""

from typing import Dict
import re

from .module_generator import collect_course_documents, prepare_course_text_for_llm
from .prompt_manager import (
    module_objective_prompt,
    learning_outcomes_prompt,
    chapters_prompt,
    evaluation_table_prompt,
    references_prompt,
    validate_prompt_genericity,
    extract_chapter_title_prompt,
)
from .ollama_service import ask_ollama
from .bloom_classifier import classify_learning_outcomes, generate_aa_table
from .aa_refiner import refine_learning_outcomes_raw, apply_refined_content


def _format_classified_for_prompt(classified: Dict) -> str:
    lines = []
    for aa_id in sorted(classified, key=lambda k: int(re.search(r"\d+", k).group()) if re.search(r"\d+", k) else 9999):
        info = classified[aa_id]
        niveau = info.get("niveau", "?")
        content = info.get("content", "")
        lines.append(f"{aa_id} (niveau {niveau}) : {content}")
    return "\n".join(lines)


def generate_complete_fiche(source_path: str, metadata: Dict) -> Dict:
    """
    Génère une fiche module complète à partir de supports de cours.

    Args:
        source_path : Chemin vers un dossier ou un fichier de cours (PDF/DOCX/PPTX)
        metadata    : Dictionnaire des métadonnées de l'entête institutionnel

    Returns:
        Dictionnaire contenant toutes les sections générées de la fiche module
    """

    # ── 1. Lecture et préparation des supports ───────────────────────────────
    print(f"[INFO] Lecture des supports depuis : {source_path}")
    documents = collect_course_documents(source_path)

    if not documents:
        raise ValueError(f"Aucun support de cours trouvé dans : {source_path}")

    merged = prepare_course_text_for_llm(source_path)
    print(f"   OK : {len(documents)} document(s) charge(s)")
    print(f"   OK : {len(merged):,} caracteres prepares pour le LLM\n")

    # ── 2. Appels LLM séquentiels ─────────────────────────────────────────────

    objective_prompt = module_objective_prompt(merged)
    objective_validation = validate_prompt_genericity(objective_prompt)
    if not objective_validation["is_generic"]:
        print("[WARN] Prompt d'objectif contient encore des termes trop spécifiques :")
        for issue in objective_validation["issues"]:
            print(f"   - {issue}")
    else:
        print("[INFO] Prompt d'objectif vérifié : générique.")

    print("[1/6] Generation de l'objectif du module...")
    objective = ask_ollama(objective_prompt)
    print("   OK : Objectif genere.\n")

    aa_prompt = learning_outcomes_prompt(merged)
    aa_validation = validate_prompt_genericity(aa_prompt)
    if not aa_validation["is_generic"]:
        print("[WARN] Prompt d'acquis contient encore des termes trop spécifiques :")
        for issue in aa_validation["issues"]:
            print(f"   - {issue}")
    else:
        print("[INFO] Prompt d'acquis vérifié : générique.")

    print("[2/6] Generation des acquis d'apprentissage (AA)...")
    aa_raw = ask_ollama(aa_prompt)
    aa_raw = refine_learning_outcomes_raw(aa_raw.strip())
    print("   OK : Acquis generes.\n")

    print("[3/6] Classification Bloom des acquis...")
    classified = classify_learning_outcomes(aa_raw)
    classified = apply_refined_content(classified)
    aa_table_md = generate_aa_table(classified)
    print(f"   OK : {len(classified)} acquis classifies selon la taxonomie de Bloom.\n")

    from pathlib import Path
    chapter_titles = []
    for doc in documents:
        file_name, content = doc
        title_prompt = extract_chapter_title_prompt(file_name, content)
        print(f"[INFO] Extraction du titre pédagogique pour {file_name}...")
        extracted_title = ask_ollama(title_prompt).strip()
        # Nettoyer les guillemets et préfixes possibles
        extracted_title = extracted_title.strip('"\'')
        if not extracted_title or "erreur ollama" in extracted_title.lower():
            extracted_title = Path(file_name).stem.replace("_", " ").replace("-", " ")
        print(f"   Vrai titre extrait : {extracted_title}")
        chapter_titles.append(extracted_title)

    chapters_prompt_text = chapters_prompt(merged, num_chapters=len(documents), chapter_titles=chapter_titles)
    chapters_validation = validate_prompt_genericity(chapters_prompt_text)
    if not chapters_validation["is_generic"]:
        print("[WARN] Prompt de séances contient encore des termes trop spécifiques :")
        for issue in chapters_validation["issues"]:
            print(f"   - {issue}")
    else:
        print("[INFO] Prompt de séances vérifié : générique.")

    print("[4/6] Generation du contenu detaille par chapitre...")
    chapters_raw = ask_ollama(chapters_prompt_text)
    print("   OK : Chapitres generes.\n")

    print("[5/6] Generation du tableau d'evaluation...")
    eval_raw = ask_ollama(evaluation_table_prompt(_format_classified_for_prompt(classified)))
    print("   OK : Tableau d'evaluation genere.\n")

    refs_prompt_text = references_prompt(merged)
    refs_validation = validate_prompt_genericity(refs_prompt_text)
    if not refs_validation["is_generic"]:
        print("[WARN] Prompt de références contient encore des termes trop spécifiques :")
        for issue in refs_validation["issues"]:
            print(f"   - {issue}")
    else:
        print("[INFO] Prompt de références vérifié : générique.")

    print("[6/6] Extraction des references bibliographiques...")
    refs_raw = ask_ollama(refs_prompt_text)
    print("   OK : References extraites.\n")

    # ── 3. Retour du résultat structuré ──────────────────────────────────────
    return {
        "metadata":             metadata,
        "source_path":          source_path,
        "documents_count":      len(documents),
        "chars_total":          len(merged),
        "objective":            objective.strip(),
        "learning_outcomes_raw": aa_raw.strip(),
        "classified_outcomes":  classified,
        "aa_table_md":          aa_table_md,
        "chapters_raw":         chapters_raw.strip(),
        "eval_raw":             eval_raw.strip(),
        "references_raw":       refs_raw.strip(),
    }
