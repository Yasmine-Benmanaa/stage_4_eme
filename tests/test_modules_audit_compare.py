"""
test_modules_audit_compare.py
==============================
Tests unitaires et d'intégration pour les Modules 1, 2 et 3.
"""

import pytest
from pathlib import Path
from app.fiche_auditor import audit_fiche
from app.model_comparator import compare_fiches, compare_batch
from app.time_instrumenter import StageTimer

SAMPLE_FICHE_GOOD = """# Fiche Module : Intelligence Artificielle Avancée

## Objectifs et Acquis d'Apprentissage
- AA1 : Analyser une architecture de réseau de neurones profond (Niveau 4).
- AA2 : Concevoir une solution d'apprentissage par renforcement pour une tâche donnée (Niveau 6).
- AA3 : Évaluer la précision d'un modèle d'apprentissage supervisé (Niveau 5).

## Contenu détaillé et Chapitres
- Séance 1 – Chapitre 1 : Introduction au Deep Learning
- Séance 2 – Chapitre 2 : Convolutional Neural Networks (CNN)
- Séance 3 – Chapitre 3 : Transformers et Attention

## Modalités d'Évaluation
- Évaluation Compétence :
  - AA1 : TP d'analyse de code (30%)
  - AA2 : Projet de conception d'un agent de jeu (40%)
  - AA3 : Examen pratique d'évaluation de modèles (30%)

## Références Bibliographiques
- Goodfellow, I., Bengio, Y., & Courville, A. (2016). Deep Learning. MIT Press. https://www.deeplearningbook.org
"""

SAMPLE_FICHE_BAD = """Fiche Module : Cours d'essai

AA1 : Comprendre la...
AA2 : Voir le... (Niveau 1)

Chapitre 1 : Intro
Chapitre 1 : Intro

Évaluation : QCM à.

Références : pas de référence
"""

def test_audit_good_fiche():
    res = audit_fiche(SAMPLE_FICHE_GOOD)
    assert res["global_score"] >= 70
    assert res["structure_score"] >= 80
    assert res["high_severity_count"] == 0

def test_audit_bad_fiche():
    res = audit_fiche(SAMPLE_FICHE_BAD)
    assert res["errors_count"] > 0
    assert res["high_severity_count"] >= 1
    # Doit détecter les troncatures et les placeholders
    categories = [e["category"] for e in res["errors"]]
    assert "Acquis d'apprentissage" in categories or "Structure" in categories

def test_compare_models():
    res = compare_fiches(SAMPLE_FICHE_GOOD, SAMPLE_FICHE_BAD, mistral_time_ms=1200.0, qwen_time_ms=1100.0)
    assert res["recommended_model"] == "Mistral"
    assert res["comparison_table"]["final_quality_score"]["mistral"] > res["comparison_table"]["final_quality_score"]["qwen"]
    assert "explanation" in res
    assert res["execution_times_indicative"]["mistral_time_ms"] == 1200.0

def test_stage_timer():
    timer = StageTimer()
    timer.start_stage("llm_call")
    timer.stop_stage("llm_call")
    summary = timer.get_summary()
    assert "total_time_ms" in summary
    assert "llm_call" in summary["stages_ms"]

if __name__ == "__main__":
    test_audit_good_fiche()
    test_audit_bad_fiche()
    test_compare_models()
    test_stage_timer()
    print("Tous les tests Python pour Modules 1, 2 et 3 ont réussi !")
