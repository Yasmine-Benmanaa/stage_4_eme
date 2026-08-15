# app/fiche_generator.py
"""
Orchestrateur principal de génération de fiche module complète.
Coordonne la lecture des cours, les appels LLM (Ollama/Mistral)
et la classification Bloom pour produire toutes les sections
de la fiche module pédagogique.
"""
from typing import Dict
import re
import time
import logging
from pathlib import Path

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
from .time_instrumenter import StageTimer

logger = logging.getLogger(__name__)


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
    t_global_start = time.perf_counter()
    timer = StageTimer()

    # ── 1a. Lecture brute des supports (extraction de texte pure) ────────────
    # Cette étape ne fait QUE lire et extraire le texte des fichiers
    # (PyMuPDF/python-docx/python-pptx). Aucun appel LLM ici.
    print(f"[INFO] Lecture des supports depuis : {source_path}")
    timer.start_stage("raw_extraction_ms")
    documents = collect_course_documents(source_path)

    if not documents:
        raise ValueError(f"Aucun support de cours trouvé dans : {source_path}")

    raw_extraction_ms = timer.stop_stage("raw_extraction_ms")
    total_raw_chars = sum(len(text) for _, text in documents)
    print(f"   OK : {len(documents)} document(s) charge(s), "
          f"{total_raw_chars:,} caracteres bruts extraits ({raw_extraction_ms / 1000:.2f}s)\n")

    # ── 1b. Résumé + consolidation LLM des supports ──────────────────────────
    # Étape distincte de l'extraction brute : ici, si les documents dépassent
    # MAX_DOC_CHARS, un appel LLM de résumé est fait PAR document, plus un
    # appel de consolidation globale. C'est une étape de génération LLM, pas
    # d'extraction — elle est chronométrée séparément pour ne plus fausser le
    # diagnostic de performance (elle était auparavant comptée à tort comme de
    # l'"extraction" dans le récapitulatif de temps).
    print(f"[INFO] Préparation du texte consolidé pour le LLM...")
    timer.start_stage("summarization_consolidation_ms")
    # Les documents ont déjà été collectés ci-dessus : on les transmet
    # directement pour éviter une seconde extraction complète du disque.
    merged = prepare_course_text_for_llm(source_path, documents=documents)
    summarization_ms = timer.stop_stage("summarization_consolidation_ms")
    print(f"   OK : {len(merged):,} caracteres prepares pour le LLM ({summarization_ms / 1000:.2f}s)\n")

    # ── 2. Appels LLM séquentiels ─────────────────────────────────────────────

    # P1 : Objectif du module
    objective_prompt = module_objective_prompt(merged)
    objective_validation = validate_prompt_genericity(objective_prompt)
    if not objective_validation["is_generic"]:
        print("[WARN] Prompt d'objectif contient encore des termes trop spécifiques :")
        for issue in objective_validation["issues"]:
            print(f"   - {issue}")

    print("[1/6] Generation de l'objectif du module (P1)...")
    timer.start_stage("p1_objective_ms")
    objective = ask_ollama(objective_prompt)
    p1_ms = timer.stop_stage("p1_objective_ms")
    print(f"   OK : Objectif genere en {p1_ms / 1000:.2f}s.\n")

    # P2 : Acquis d'apprentissage
    aa_prompt = learning_outcomes_prompt(merged)
    aa_validation = validate_prompt_genericity(aa_prompt)
    if not aa_validation["is_generic"]:
        print("[WARN] Prompt d'acquis contient encore des termes trop spécifiques :")
        for issue in aa_validation["issues"]:
            print(f"   - {issue}")

    print("[2/6] Generation des acquis d'apprentissage (P2)...")
    timer.start_stage("p2_learning_outcomes_ms")
    aa_raw = ask_ollama(aa_prompt)
    p2_ms = timer.stop_stage("p2_learning_outcomes_ms")

    timer.start_stage("aa_refiner_ms")
    aa_raw = refine_learning_outcomes_raw(aa_raw.strip())
    timer.stop_stage("aa_refiner_ms")
    print(f"   OK : Acquis generes en {p2_ms / 1000:.2f}s.\n")

    # P3 / Local : Classification Bloom des acquis
    print("[3/6] Classification Bloom des acquis...")
    timer.start_stage("bloom_classification_ms")
    classified = classify_learning_outcomes(aa_raw)
    classified = apply_refined_content(classified)
    aa_table_md = generate_aa_table(classified)
    bloom_ms = timer.stop_stage("bloom_classification_ms")
    print(f"   OK : {len(classified)} acquis classifies ({bloom_ms / 1000:.2f}s).\n")

    # Titres pédagogiques
    chapter_titles = []
    timer.start_stage("chapter_titles_extraction_ms")
    for doc in documents:
        file_name, content = doc
        title_prompt = extract_chapter_title_prompt(file_name, content)
        print(f"[INFO] Extraction du titre pédagogique pour {file_name}...")
        extracted_title = ask_ollama(title_prompt).strip()
        extracted_title = extracted_title.strip('"\'')
        if not extracted_title or "erreur ollama" in extracted_title.lower():
            extracted_title = Path(file_name).stem.replace("_", " ").replace("-", " ")
        print(f"   Vrai titre extrait : {extracted_title}")
        chapter_titles.append(extracted_title)
    titles_ms = timer.stop_stage("chapter_titles_extraction_ms")

    # P4 : Contenu détaillé par chapitre
    chapters_prompt_text = chapters_prompt(merged, num_chapters=len(documents), chapter_titles=chapter_titles)
    chapters_validation = validate_prompt_genericity(chapters_prompt_text)
    if not chapters_validation["is_generic"]:
        print("[WARN] Prompt de séances contient encore des termes trop spécifiques :")
        for issue in chapters_validation["issues"]:
            print(f"   - {issue}")

    print("[4/6] Generation du contenu detaille par chapitre (P4)...")
    timer.start_stage("p4_chapters_ms")
    chapters_raw = ask_ollama(chapters_prompt_text)
    p4_ms = timer.stop_stage("p4_chapters_ms")
    print(f"   OK : Chapitres generes en {p4_ms / 1000:.2f}s.\n")

    # P5 : Tableau d'évaluation
    print("[5/6] Generation du tableau d'evaluation (P5)...")
    timer.start_stage("p5_evaluation_table_ms")
    eval_raw = ask_ollama(evaluation_table_prompt(_format_classified_for_prompt(classified)))
    p5_ms = timer.stop_stage("p5_evaluation_table_ms")
    print(f"   OK : Tableau d'evaluation genere en {p5_ms / 1000:.2f}s.\n")

    # P6 : Références bibliographiques
    refs_prompt_text = references_prompt(merged)
    refs_validation = validate_prompt_genericity(refs_prompt_text)
    if not refs_validation["is_generic"]:
        print("[WARN] Prompt de références contient encore des termes trop spécifiques :")
        for issue in refs_validation["issues"]:
            print(f"   - {issue}")

    print("[6/6] Extraction des references bibliographiques (P6)...")
    timer.start_stage("p6_references_ms")
    refs_raw = ask_ollama(refs_prompt_text)
    p6_ms = timer.stop_stage("p6_references_ms")
    print(f"   OK : References extraites en {p6_ms / 1000:.2f}s.\n")

    # ── 3. Post-traitement et synthèses ──────────────────────────────────────
    timer.start_stage("parsing_formatting_ms")
    result = {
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
    parsing_ms = timer.stop_stage("parsing_formatting_ms")
    t_global_total_s = time.perf_counter() - t_global_start

    # Log détaillé de performance backend
    summary = timer.get_summary()
    logger.info(
        f"[PERF] Fiche Complete Source='{source_path}' | Total={t_global_total_s:.2f}s | "
        f"RawExtract={raw_extraction_ms/1000:.2f}s | Summarize={summarization_ms/1000:.2f}s | "
        f"P1={p1_ms/1000:.2f}s | P2={p2_ms/1000:.2f}s | "
        f"Titles={titles_ms/1000:.2f}s | P4={p4_ms/1000:.2f}s | P5={p5_ms/1000:.2f}s | P6={p6_ms/1000:.2f}s | "
        f"Parsing={parsing_ms/1000:.2f}s"
    )

    print("=" * 70)
    print(f" RÉCAPITULATIF DE TEMPS D'EXÉCUTION (BACKEND LOG) — Total: {t_global_total_s:.2f}s")
    print(f"  1a. Extraction brute du support (lecture fichiers) : {raw_extraction_ms / 1000:.2f}s")
    print(f"  1b. Résumé + consolidation LLM du support           : {summarization_ms / 1000:.2f}s")
    print(f"  2. P1 (Objectif module) : {p1_ms / 1000:.2f}s")
    print(f"  3. P2 (Acquis d'apprentissage) : {p2_ms / 1000:.2f}s")
    print(f"  4. Extraction des Titres : {titles_ms / 1000:.2f}s")
    print(f"  5. P4 (Contenu par chapitre) : {p4_ms / 1000:.2f}s")
    print(f"  6. P5 (Tableau d'évaluation) : {p5_ms / 1000:.2f}s")
    print(f"  7. P6 (Références bibliographiques) : {p6_ms / 1000:.2f}s")
    print(f"  8. Parsing & formatage final : {parsing_ms / 1000:.2f}s")
    return result