import asyncio
import io
import sys
import types
import zipfile

from fastapi import UploadFile

from backend import main as backend_main


def test_translate_file_template_endpoint_returns_zip(monkeypatch):
    fake_template_renderer = types.ModuleType("app.template_renderer")
    fake_template_renderer.render_translated_fiche_pdf = lambda text: b"pdf-bytes"
    fake_template_renderer.render_translated_fiche_docx = lambda text: b"docx-bytes"
    monkeypatch.setitem(sys.modules, "app.template_renderer", fake_template_renderer)

    upload = UploadFile(filename="example.txt", file=io.BytesIO(b"contenu de test"))

    response = asyncio.run(backend_main.translate_file_template_endpoint(upload))

    assert response.media_type == "application/zip"
    assert response.headers["content-disposition"].startswith('attachment; filename="example_EN_official.zip"')

    with zipfile.ZipFile(io.BytesIO(response.body)) as archive:
        assert archive.namelist() == ["example_EN_official.pdf", "example_EN_official.docx"]
        assert archive.read("example_EN_official.pdf") == b"pdf-bytes"
        assert archive.read("example_EN_official.docx") == b"docx-bytes"
