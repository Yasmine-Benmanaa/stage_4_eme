from app.translator import _normalize_broken_header_block, post_process_translation


def test_normalize_broken_header_block_preserves_existing_structure():
    original = """# Fiche Module : Sécurité\n\n## Objectif du module\n"""
    translated = """# Sheet : Module Last update : ___/___/______\n\nCode HE\n\n# HNE ECTS\n\n# Manager Teachers – Instructors\n\n### Pedagogical Unit Teaching Unit\n\n# ites Levels and Options\n\n## Objective\n"""

    normalized = _normalize_broken_header_block(original, translated)

    assert normalized.strip() == "# Module Sheet : Sécurité\n\n## Objective"
    assert "Last update:" not in normalized
    assert "| Code | HE" not in normalized
    assert "Code HE" not in normalized


def test_post_process_translation_realistic_header_preserves_source_structure():
    original = """# Fiche Module : Sécurité\n\n## Objectif du module\n\n## Mode d'évaluation\n"""
    translated = """# Sheet : Module Last update : ___/___/______\n\nCode HE\n\n# HNE ECTS\n\n# Manager Teachers – Instructors\n\n### Pedagogical Unit Teaching Unit\n\n# ites Levels and Options\n\n## Objective\n\nThe module provides...\n"""
    result = post_process_translation(original, translated)

    assert result.strip().startswith("# Module Sheet : Sécurité")
    assert "Last update:" not in result
    assert "| Code | HE" not in result
    assert "Code HE" not in result
    assert "HNE ECTS" not in result
    assert "Manager Teachers" not in result
    assert "Pedagogical Unit Teaching Unit" not in result
    assert "## Module Objective" in result
    assert "## Assessment Mode" in result
    assert result.index("## Module Objective") < result.index("## Assessment Mode")
    assert "The module provides..." in result


def test_preserve_header_without_inventing_table_rows():
    original = """# Fiche Module : Test

## Objectif du module
"""
    translated = """# Module Sheet : Test

## Module Objective
"""
    result = post_process_translation(original, translated)

    assert result.strip() == "# Module Sheet : Test\n\n## Module Objective"
    assert "| Code | HE" not in result
    assert "Last update:" not in result
