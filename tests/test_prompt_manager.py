from app.prompt_manager import (
    learning_outcomes_prompt,
    module_objective_prompt,
    references_prompt,
    validate_prompt_genericity,
)


def test_module_objective_prompt_is_generic_and_balanced():
    prompt = module_objective_prompt("Synthèse de test")

    assert "ensemble des thèmes" in prompt.lower()
    assert "équilibrée" in prompt.lower() or "équilibré" in prompt.lower()
    assert "Hadoop" not in prompt
    assert "Spark" not in prompt
    assert "MongoDB" not in prompt
    assert "Big Data" not in prompt


def test_learning_outcomes_prompt_requires_content_specific_and_bloom_variety():
    prompt = learning_outcomes_prompt("Synthèse de test")

    assert "spécifique au contenu du module" in prompt.lower()
    assert "déduits uniquement" in prompt.lower()
    assert "varie" in prompt.lower() or "variation" in prompt.lower()
    assert "mélange" in prompt.lower() or "mélange" in prompt.lower()
    assert "huit acquis tous au même niveau" in prompt.lower()
    assert "Hadoop" not in prompt
    assert "TensorFlow" not in prompt


def test_references_prompt_uses_content_based_generic_strategy():
    prompt = references_prompt("Synthèse de test")

    assert "thèmes réellement présents" in prompt.lower()
    assert "documentation officielle" in prompt.lower()
    assert "livres de référence" in prompt.lower()
    assert "articles scientifiques" in prompt.lower()
    assert "MongoDB" not in prompt
    assert "Hadoop" not in prompt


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
