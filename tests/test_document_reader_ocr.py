from app.document_reader import extract_text


def test_extract_text_handles_unknown_format():
    try:
        extract_text("data/test_file.unsupported")
    except Exception as exc:
        assert "Format non supporté" in str(exc)
