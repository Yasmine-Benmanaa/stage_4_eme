from app.bloom_classifier import classify_learning_outcomes, generate_aa_table, build_bloom_code


def test_classify_interpreter_verb_at_analyze_level():
    text = "AA4 : Interpréter une situation professionnelle complexe."
    result = classify_learning_outcomes(text)
    assert result["AA4"]["niveau"] == 4
    assert result["AA4"]["nom_niveau"] == "Analyser"


def test_classify_learning_outcomes_returns_bloom_levels():
    text = """AA1 : Définir le concept Big Data.
AA2 : Expliquer le fonctionnement de Hadoop.
AA3 : Appliquer un traitement sur un ensemble de données."""

    result = classify_learning_outcomes(text)

    assert result["AA1"]["niveau"] == 1
    assert result["AA1"]["nom_niveau"] == "Mémoriser"
    assert result["AA2"]["niveau"] == 2
    assert result["AA2"]["nom_niveau"] == "Comprendre"
    assert result["AA3"]["niveau"] == 3
    assert result["AA3"]["nom_niveau"] == "Appliquer"


def test_build_bloom_code_formats_expected_label():
    assert build_bloom_code("AA1", 1) == "AANiveauAA11"


def test_generate_aa_table_includes_expected_rows():
    text = """AA1 : Définir le concept Big Data.
    AA2 : Expliquer le fonctionnement de Hadoop."""

    classified = classify_learning_outcomes(text)
    table = generate_aa_table(classified)

    assert "| Code | Acquis d'apprentissage | Niveau d'approfondissement |" in table
    assert "| AANiveauAA11 | Définir le concept Big Data. | 1 |" in table
    assert "| AANiveauAA22 | Expliquer le fonctionnement de Hadoop. | 2 |" in table


def test_classify_learning_outcomes_with_bullets_and_spaces():
    text = """
    - AA1 : Définir le concept Big Data.
    * AA2 - Expliquer le fonctionnement de Hadoop.
    1. AA3: Appliquer un traitement sur un ensemble de données.
    """

    result = classify_learning_outcomes(text)

    assert "AA1" in result
    assert "AA2" in result
    assert "AA3" in result
    assert result["AA1"]["niveau"] == 1
    assert result["AA2"]["niveau"] == 2
    assert result["AA3"]["niveau"] == 3

