from pathlib import Path

import pytest

from app import module_generator
from app.module_generator import collect_course_texts, merge_course_texts


def write_sample_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_collect_course_texts_reads_supported_documents(tmp_path, monkeypatch):
    pdf_file = tmp_path / "cours1.pdf"
    docx_file = tmp_path / "cours2.docx"
    pptx_file = tmp_path / "cours3.pptx"

    write_sample_file(pdf_file, "Texte PDF de test")
    write_sample_file(docx_file, "Texte DOCX de test")
    write_sample_file(pptx_file, "Texte PPTX de test")

    monkeypatch.setattr(module_generator, "extract_text", lambda path: f"contenu de {Path(path).name}")
    monkeypatch.setattr(module_generator, "clean_text", lambda text: text.strip())

    texts = collect_course_texts(str(tmp_path))

    assert len(texts) == 3
    assert texts == ["contenu de cours1.pdf", "contenu de cours2.docx", "contenu de cours3.pptx"]


def test_merge_course_texts_combines_texts():
    texts = ["Cours 1", "Cours 2", "Cours 3"]
    merged = merge_course_texts(texts)

    assert "Cours 1" in merged
    assert "Cours 2" in merged
    assert "Cours 3" in merged
    assert "---" in merged


def test_prepare_course_text_for_llm_summarizes_long_documents(tmp_path, monkeypatch):
    pdf_file = tmp_path / "cours_long.pdf"
    pdf_file.write_text("dummy", encoding="utf-8")

    long_text = "mot " * 5000
    monkeypatch.setattr(module_generator, "extract_text", lambda path: long_text)
    monkeypatch.setattr(module_generator, "document_summary_prompt", lambda name, text: f"Résumé du document {name}")
    monkeypatch.setattr(module_generator, "ask_ollama", lambda prompt: "Résumé du document cours_long.pdf")

    prepared = module_generator.prepare_course_text_for_llm(str(tmp_path))

    assert "Résumé du document cours_long.pdf" in prepared
    assert "Document : cours_long.pdf" in prepared


def test_collect_course_documents_natural_sort(tmp_path, monkeypatch):
    ch10 = tmp_path / "Chapitre_10_Projet.pdf"
    ch1 = tmp_path / "Chapitre_1_Introduction.pdf"
    ch2 = tmp_path / "Chapitre_2_Bases.pdf"

    write_sample_file(ch10, "Contenu 10")
    write_sample_file(ch1, "Contenu 1")
    write_sample_file(ch2, "Contenu 2")

    monkeypatch.setattr(module_generator, "extract_text", lambda path: f"contenu {Path(path).name}")
    monkeypatch.setattr(module_generator, "clean_text", lambda text: text.strip())

    docs = module_generator.collect_course_documents(str(tmp_path))
    filenames = [doc[0] for doc in docs]

    assert filenames == [
        "Chapitre_1_Introduction.pdf",
        "Chapitre_2_Bases.pdf",
        "Chapitre_10_Projet.pdf",
    ]
