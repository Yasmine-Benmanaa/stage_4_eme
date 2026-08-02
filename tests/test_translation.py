from app.translator import post_process_translation, _classify_markdown_line


def test_post_process_translation_restores_module_section_titles():
    original = """# Fiche Module

## Mode d'évaluation

## Évaluation

## Objectif du module

### Séance 1 — Chapitre 1 : Titre
"""

    translated = """# Module Sheet

## Evaluate Method

## Evaluate

## Module Objective

### Session 1 – Chapter 1 : Title
"""

    result = post_process_translation(original, translated)

    assert "## Assessment Mode" in result
    assert "## Assessment" in result
    assert "## Module Objective" in result
    assert "### Session 1 – Chapter 1 : Title" in result


def test_post_process_translation_uses_canonical_heading_translation():
    original = """# Fiche Module : Exemple

## Mode d'évaluation

## Objectif du module
"""
    translated = """# Module Sheet : Example

## Evaluate Method

## Module Objective
"""
    result = post_process_translation(original, translated)
    assert "## Assessment Mode" in result
    assert "## Module Objective" in result
    assert "# Module Sheet : Example" in result


def test_post_process_translation_preserves_exact_document_structure():
    original = """# Fiche Module : Exemple

![Logo](assets/logo.png)

## Objectif du module

| Code | HE | ECTS |
|---|---|---|
| AA1 | 10h | 3 |

- Définir le concept
- Expliquer l'architecture

## Contenu détaillé

1. Introduction
2. Étude de cas
"""

    translated = """# Module Sheet : Example

![Logo](assets/logo.png)

## Module Objective

| Code | HE | ECTS |
|---|---|---|
| AA1 | 10h | 3 |

- Define the concept
- Explain the architecture

## Detailed Content

1. Introduction
2. Case study
"""

    result = post_process_translation(original, translated)
    orig_lines = original.splitlines()
    result_lines = result.splitlines()

    assert len(orig_lines) == len(result_lines)

    for orig_line, res_line in zip(orig_lines, result_lines):
        orig_type = _classify_markdown_line(orig_line)
        res_type = _classify_markdown_line(res_line)
        assert orig_type == res_type, f"Type de ligne modifié : {orig_line!r} -> {res_line!r}"

        if orig_type in ("blank", "code_fence", "image", "table_sep"):
            assert orig_line == res_line

        if orig_type == "table_row":
            assert orig_line.count("|") == res_line.count("|"), "Nombre de colonnes de tableau modifié"
            assert res_line.startswith("| ") and res_line.endswith(" |"), "Format de ligne de tableau corrompu"
