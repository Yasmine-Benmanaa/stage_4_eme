from app.document_to_md import _split_lines, _detect_fiche_module


def test_detect_fiche_module_with_split_header_terms():
    text = """Code
HE
HNE
ECTS
Module Coordinator
Instructors – Contributors

Pedagogical
Unit
Teaching
Unit
Prerequisites
Levels
and
Options
"""
    lines = _split_lines(text)

    assert _detect_fiche_module(lines) is True
