from app.fiche_extractor import _extract_evaluation, _extract_references
from app.template_renderer import render_html


def test_render_html_uses_checkmarks_for_assessment_cells():
    data = {
        "module_name": "Test Module",
        "objective": "Test objective",
        "learning_outcomes": [],
        "chapters": [],
        "evaluation": [
            {
                "competence": "Competency 1",
                "oral": True,
                "written": False,
                "homework": True,
                "presentation": False,
                "tp": False,
                "project": True,
            }
        ],
        "references": [],
        "last_update": "31/07/2026",
    }

    html = render_html(data)

    assert "✓" in html
    assert "<span class=\"x-mark\">X</span>" not in html


def test_extract_evaluation_parses_checkmarks_from_english_table():
    lines = [
        "Assessment",
        "| Competence | Oral Assessment | Written exam/MCQ | Report/Homework | Presentation | Lab Work | Project |",
        "| --- | --- | --- | --- | --- | --- | --- |",
        "| Data Management | ✓ |  |  | ✓ |  |  |",
        "| Security |  | ✓ | ✓ |  | ✓ |  |",
    ]

    rows = _extract_evaluation(lines)

    assert len(rows) == 2
    assert rows[0]["oral"] is True
    assert rows[0]["presentation"] is True
    assert rows[1]["written"] is True
    assert rows[1]["tp"] is True


def test_extract_references_detects_english_section_heading():
    lines = [
        "References",
        "- Smith, J. (2020). Data Systems. Springer.",
        "- Doe, A. (2019). Applied Computing. ACM.",
    ]

    refs = _extract_references(lines)

    assert refs == [
        "Smith, J. (2020). Data Systems. Springer.",
        "Doe, A. (2019). Applied Computing. ACM.",
    ]
