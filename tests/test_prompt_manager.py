from app.prompt_manager import (
    learning_outcomes_prompt,
    module_objective_prompt,
    references_prompt,
    chapters_prompt,
    validate_prompt_genericity,
)
from app.output_formatter import parse_references


def test_module_objective_prompt_is_generic_and_balanced():
    prompt = module_objective_prompt("Synthèse de test")

    assert "ensemble des thèmes" in prompt.lower()
    assert "équilibrée" in prompt.lower() or "équilibré" in prompt.lower()
    assert "Hadoop" not in prompt
    assert "Spark" not in prompt
    assert "MongoDB" not in prompt
    assert "Big Data" not in prompt


def test_learning_outcomes_prompt_requires_competence_focus_and_bloom_variety():
    prompt = learning_outcomes_prompt("Synthèse de test")

    assert "compétence" in prompt.lower()
    assert "déduits uniquement" in prompt.lower()
    assert "varie" in prompt.lower() or "variation" in prompt.lower()
    assert "mélange" in prompt.lower() or "mélange" in prompt.lower()
    assert "huit acquis tous au même niveau" in prompt.lower()
    assert "interpréter" in prompt.lower()
    assert "niveau 4" in prompt.lower()
    assert "Hadoop" not in prompt
    assert "TensorFlow" not in prompt


def test_references_prompt_uses_content_based_generic_strategy():
    prompt = references_prompt("Synthèse de test")

    assert "uniquement les références" in prompt.lower() or "uniquement" in prompt.lower()
    assert "aucune référence bibliographique explicitement mentionnée" in prompt.lower()
    assert "MongoDB" not in prompt
    assert "Hadoop" not in prompt



def test_chapters_prompt_enforces_num_chapters():
    prompt_3 = chapters_prompt("Synthèse de test", num_chapters=3)
    assert "Génère EXACTEMENT 3 séance(s)" in prompt_3

    prompt_1 = chapters_prompt("Synthèse de test", num_chapters=1)
    assert "Génère EXACTEMENT 1 séance(s)" in prompt_1


def test_parse_references_limits_to_five_concise_items():
    raw_refs = """
REFERENCE: Ref 1 - Documentation Officielle Python (2024)
REFERENCE: Ref 2 - Livre de référence Big Data - Auteur A (2023)
REFERENCE: Ref 3 - Article Scientifique sur l'Apprentissage Automatique
REFERENCE: Ref 4 - Guide d'Architecture Systèmes Distribués (2022)
REFERENCE: Ref 5 - Manuel de Conception Logicielles (2021)
REFERENCE: Ref 6 - Référence en trop qui dépasse la limite imposée
"""
    parsed = parse_references(raw_refs)
    assert len(parsed) == 5
    assert "Ref 6" not in parsed[4]


def test_chapters_prompt_includes_content_section():
    prompt = chapters_prompt("Synthèse", num_chapters=1, chapter_titles=["Chapitre 1"])
    assert "CONTENU:" in prompt
    assert "OBJECTIFS:" in prompt


def test_parse_chapters_extracts_content_points():
    from app.output_formatter import parse_chapters

    raw = """
SEANCE: 1
CHAPITRE: Intro
OBJECTIFS:
- Définir le concept
CONTENU:
- Notion A
- Notion B
SITUATION: Cours intégré
DUREE: 1h30
RENDU: TP
---
"""
    parsed = parse_chapters(raw)
    assert len(parsed) == 1
    assert parsed[0]["objectives"] == ["Définir le concept"]
    assert parsed[0]["content_points"] == ["Notion A", "Notion B"]


def test_chapters_prompt_includes_exact_titles():
    titles = ["Chapitre 1 : Introduction", "Chapitre 2 : Modélisation"]
    prompt = chapters_prompt("Synthèse", num_chapters=2, chapter_titles=titles)
    assert "Chapitre 1 : Introduction" in prompt
    assert "Chapitre 2 : Modélisation" in prompt
    assert "SITUATION :" in prompt
    assert "NE METS JAMAIS le type ou nom d'un fichier" in prompt


def test_parse_chapters_replaces_powerpoint_with_cours_integre():
    from app.output_formatter import parse_chapters

    raw = """
SEANCE: 1
CHAPITRE: Intro
OBJECTIFS:
- Définir le concept
SITUATION: PowerPoint
DUREE: 1h30
RENDU: TP
---
"""
    parsed = parse_chapters(raw)
    assert len(parsed) == 1
    assert parsed[0]["situation"] == "Cours intégré"


def test_format_chapters_uses_seance_and_chapitre_numbers():
    from app.output_formatter import format_chapters

    chapters = [
        {
            "seance": "2",
            "title": "Chapitre 3 : Advanced Topics",
            "objectives": ["Comprendre le concept"],
            "content_points": ["Notion A"],
            "situation": "Cours intégré",
            "duree": "1h30",
            "rendu": "TP",
        }
    ]
    result = format_chapters(chapters)
    assert "### Séance 2 – Chapitre 3 : Advanced Topics" in result
    assert "| **Situation(s) d'apprentissage** | Cours intégré |" in result


def test_validate_prompt_genericity_detects_specific_terms():
    generic_prompt = module_objective_prompt("Synthèse de test")
    result = validate_prompt_genericity(generic_prompt)

    assert result["is_generic"] is True
    assert result["issues"] == []

    bad_prompt = "Explique Hadoop et Spark dans ce module."
    bad_result = validate_prompt_genericity(bad_prompt)

    assert bad_result["is_generic"] is False
    assert any("Hadoop" in issue for issue in bad_result["issues"])
    assert any("Spark" in issue for issue in bad_result["issues"])

