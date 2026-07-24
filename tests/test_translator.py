from app import translator
from app.output_formatter import parse_evaluation_table, parse_raw_fiche_text, parse_references


def test_course_translation_prompt_contains_rules():
    prompt = translator.course_translation_prompt("Le HDFS stocke les données.")

    assert "français vers l'anglais" in prompt
    assert "Ne jamais traduire les noms des technologies" in prompt
    assert "Ne pas résumer" in prompt
    assert "Le HDFS stocke les données." in prompt


def test_split_into_chunks_preserves_short_text():
    text = "Paragraphe court."
    chunks = translator._split_into_chunks(text, max_chars=100)

    assert chunks == [text]


def test_split_into_chunks_splits_long_text():
    paragraphs = ["Paragraphe " + str(i) + ".\n" + ("mot " * 200) for i in range(5)]
    text = "\n\n".join(paragraphs)
    chunks = translator._split_into_chunks(text, max_chars=500)

    assert len(chunks) > 1
    assert all(len(chunk) <= 500 for chunk in chunks)


def test_clean_translation_removes_prefix():
    assert translator._clean_translation("Translation: Hello world") == "Hello world"
    assert translator._clean_translation("Traduction : Bonjour") == "Bonjour"


def test_translate_text_calls_llm_per_chunk(monkeypatch):
    calls = []

    def fake_ask_ollama(prompt):
        calls.append(prompt)
        return "Translated chunk"

    monkeypatch.setattr(translator, "ask_ollama", fake_ask_ollama)

    long_text = "\n\n".join(["Paragraphe " + str(i) + ".\n" + ("mot " * 300) for i in range(4)])
    result = translator.translate_text(long_text)

    assert len(calls) > 1
    assert "Translated chunk" in result


def test_generate_translation_pdf_returns_pdf_bytes():
    pdf_bytes = translator.generate_translation_pdf(
        "Introduction to Hadoop\n\n- Distributed storage\n- MapReduce",
        title="Big Data Course",
    )

    assert pdf_bytes.startswith(b"%PDF")
    assert len(pdf_bytes) > 100


def test_translate_text_empty_input():
    assert translator.translate_text("   ") == ""


def test_parse_raw_fiche_text_handles_plain_section_labels():
    sample = """Module Sheet: Big Data

Module Objective
This module teaches Big Data concepts and data processing.

Evaluation Mode
The average is based on a project.

Learning Outcomes
AA1: Describe Hadoop.

Detailed Content
Session 1: Hadoop basics.

Evaluation
Project and quiz.

Bibliographic References
- Hadoop Book
"""

    parsed = parse_raw_fiche_text(sample)

    assert "This module teaches Big Data concepts" in parsed["objective"]
    assert "Session 1: Hadoop basics." in parsed["chapters_raw"]
    assert "Project and quiz." in parsed["eval_raw"]
    assert "Hadoop Book" in parsed["references_raw"]


def test_parse_evaluation_table_handles_plain_text_layout():
    raw = """Evaluation
Compétence
Oral assessment
Written exam/MCQ
Report/Homework
Presentation
TP
Project
Define MongoDB CRUD operations.
X X
Explain HDFS in Hadoop.
X
"""

    entries = parse_evaluation_table(raw)

    assert entries[0]["competence"].startswith("Define MongoDB")
    assert entries[0]["evaluations"]


def test_parse_references_ignores_section_headers():
    raw = """Bibliographic References
Hadoop - The Definitive Guide (2018)
Learning MongoDB (2019)
"""

    refs = parse_references(raw)

    assert refs[0].startswith("Hadoop")
    assert len(refs) == 2
