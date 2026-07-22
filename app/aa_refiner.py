"""
Post-traitement des acquis d'apprentissage (AA).

Objectif : produire des AA synthétiques, orientés compétence,
avec un seul verbe Bloom, sans reprise du contenu détaillé du cours.
"""

import re
from typing import Dict


def refine_aa_content(content: str, max_words: int = 15) -> str:
    """Raccourcit un AA en une phrase courte orientée compétence."""
    text = re.sub(r"\s+", " ", content.strip())
    if not text:
        return text

    # Garder uniquement la première phrase si plusieurs phrases.
    sentence_match = re.match(r"^(.+?[.!?])(?:\s|$)", text)
    if sentence_match:
        text = sentence_match.group(1).strip()

    # Supprimer les listes d'exemples ou sous-cas après un deux-points.
    if ":" in text:
        head, tail = text.split(":", 1)
        text = head.strip() + "."

    # Supprimer les listes d'exemples, d'outils, d'articles de loi ou de détails techniques.
    # Si la phrase contient une virgule, et qu'après cette virgule il y a des mots-clés typiques de détails,
    # ou s'il y a plus de 2 virgules (indiquant une énumération).
    if "," in text:
        parts = [p.strip() for p in text.split(",")]
        tail = " ".join(parts[1:]).lower()
        if (len(parts) > 2 or 
            any(w in tail for w in ["article", "loi", "décret", "exemple", "tels que", "comme", "notamment", "outils", "logiciel", "technologie", "harness", "framework"])):
            text = parts[0].strip() + "."

    words = text.split()
    if len(words) > max_words:
        text = " ".join(words[:max_words]).rstrip(",;:") + "."

    if text and text[-1] not in ".!?":
        text += "."

    return text


def refine_learning_outcomes_raw(aa_raw: str) -> str:
    """Nettoie la sortie brute des AA ligne par ligne."""
    refined_lines = []

    for line in aa_raw.splitlines():
        match = re.match(r"^\s*[-*•\d\.\s]*(AA\d+)\s*[:\-]\s*(.+)$", line, flags=re.IGNORECASE)
        if not match:
            refined_lines.append(line)
            continue

        aa_id = match.group(1).upper()
        content = refine_aa_content(match.group(2).strip(), max_words=15)
        refined_lines.append(f"{aa_id} : {content}")

    return "\n".join(refined_lines).strip()


def apply_refined_content(classified_outcomes: Dict[str, Dict[str, object]]) -> Dict[str, Dict[str, object]]:
    """Applique le raffinement sur un dict d'AA déjà parsé."""
    for aa_id, info in classified_outcomes.items():
        content = str(info.get("content", ""))
        info["content"] = refine_aa_content(content, max_words=15)
    return classified_outcomes

