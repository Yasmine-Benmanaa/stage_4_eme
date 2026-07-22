import re
from pathlib import Path
from typing import List

from .document_reader import extract_text
from .text_processor import clean_text
from .prompt_manager import (
    document_summary_prompt,
    module_objective_prompt,
    learning_outcomes_prompt,
    module_consolidation_prompt,
)
from .ollama_service import ask_ollama

MAX_DOC_CHARS = 3_000


def natural_sort_key(path: Path) -> list:
    """Clé de tri naturel pour ordonner les fichiers selon leur numéro 1, 2, ..., 10."""
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', path.name)]


def collect_course_documents(source_path: str) -> List[tuple[str, str]]:
    """Lit plusieurs supports de cours et retourne leurs noms et textes nettoyés."""
    documents: List[tuple[str, str]] = []
    source = Path(source_path)

    if source.is_file():
        documents.append((source.name, clean_text(extract_text(str(source)))))
    elif source.is_dir():
        file_paths = [
            f for f in source.glob("**/*")
            if f.is_file() and f.suffix.lower() in {".pdf", ".docx", ".pptx", ".txt", ".md"}
        ]
        for file_path in sorted(file_paths, key=natural_sort_key):
            documents.append((file_path.name, clean_text(extract_text(str(file_path)))))
    else:
        raise FileNotFoundError(f"Chemin introuvable : {source_path}")

    return documents


def collect_course_texts(source_path: str) -> List[str]:
    """Lit plusieurs supports de cours et retourne leurs textes nettoyés."""
    return [text for _, text in collect_course_documents(source_path)]


def merge_course_texts(texts: List[str]) -> str:
    """Concatène plusieurs supports en un seul texte de module."""
    return "\n\n---\n\n".join(texts)


def summarize_document(name: str, text: str) -> str:
    """Génère un résumé pédagogique pour un document de cours."""
    # Si le document est déjà très court, on garde le texte brut pour ne pas perdre d'info
    if len(text) <= MAX_DOC_CHARS:
        return f"Document : {name}\n{text}"

    summary = ask_ollama(document_summary_prompt(name, text)).strip()
    if not summary:
        summary = text[:MAX_DOC_CHARS].strip()

    return f"Document : {name}\n{summary}"


def generate_consolidated_summary(summaries: List[str]) -> str:
    """Demande au LLM de fusionner et équilibrer tous les résumés individuels."""
    combined_summaries = "\n\n".join(summaries)
    print(f"[INFO] Consolidation globale de {len(summaries)} résumés de cours...")
    consolidated = ask_ollama(module_consolidation_prompt(combined_summaries)).strip()
    return consolidated


def prepare_course_text_for_llm(source_path: str) -> str:
    """Prépare le texte envoyé au LLM en résumant d'abord chaque doc, puis en les consolidant."""
    documents = collect_course_documents(source_path)
    
    # Cas simple : 1 seul document
    if len(documents) == 1:
        if len(documents[0][1]) <= 10_000:
            return documents[0][1]
        else:
            print(f"[INFO] Résumé de l'unique document : {documents[0][0]}")
            return summarize_document(documents[0][0], documents[0][1])

    # Résumer chaque document individuellement pour extraire ses concepts propres
    print(f"[INFO] Résumé individuel de {len(documents)} document(s)...")
    summarized_texts: List[str] = []
    for name, text in documents:
        print(f"   -> Résumé de : {name} ({len(text):,} caractères)")
        summary = summarize_document(name, text)
        summarized_texts.append(summary)

    # Fusionner les résumés en une synthèse consolidée globale équilibrée
    consolidated = generate_consolidated_summary(summarized_texts)
    print(f"   OK : Synthèse consolidée générée ({len(consolidated):,} caractères)\n")
    return consolidated


def generate_module_from_sources(source_path: str) -> dict:
    """Génère un module à partir d'un fichier ou d'un dossier de supports."""
    documents = collect_course_documents(source_path)
    if not documents:
        raise ValueError("Aucun support de cours trouvé dans le chemin fourni.")

    merged_text = prepare_course_text_for_llm(source_path)

    module_objective = ask_ollama(module_objective_prompt(merged_text))
    learning_outcomes = ask_ollama(learning_outcomes_prompt(merged_text))

    return {
        "source_path": source_path,
        "documents_count": len(documents),
        "module_objective": module_objective,
        "learning_outcomes": learning_outcomes,
    }
