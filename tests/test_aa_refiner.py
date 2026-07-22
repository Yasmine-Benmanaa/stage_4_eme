from app.aa_refiner import refine_aa_content, refine_learning_outcomes_raw
from app.bloom_classifier import classify_learning_outcomes


def test_refine_aa_content_keeps_single_short_sentence():
    raw = (
        "Interpréter l'état de la sécurité, l'article 12, l'article 15, la loi X, "
        "le décret Y et les exceptions applicables en droit des affaires."
    )
    refined = refine_aa_content(raw)

    assert refined.count(".") <= 1
    assert len(refined.split()) <= 22
    assert "article 12" not in refined.lower()


def test_refine_learning_outcomes_raw_preserves_aa_ids():
    raw = """AA1 : Définir les concepts fondamentaux du domaine étudié.
AA4 : Interpréter une situation professionnelle complexe du secteur concerné."""

    refined = refine_learning_outcomes_raw(raw)
    classified = classify_learning_outcomes(refined)

    assert "AA1" in classified
    assert "AA4" in classified
    assert classified["AA4"]["niveau"] == 4
    assert classified["AA4"]["nom_niveau"] == "Analyser"
