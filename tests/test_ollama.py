import requests

from app import ollama_service


def test_ask_ollama_returns_fallback_on_request_failure(monkeypatch):
    def fake_post(url, json):
        raise requests.exceptions.RequestException("connection refused")

    monkeypatch.setattr(ollama_service.requests, "post", fake_post)

    result = ollama_service.ask_ollama("bonjour")

    assert isinstance(result, str)
    assert "Erreur Ollama" in result


def test_ask_ollama_returns_fallback_on_http_error(monkeypatch):
    class FakeResponse:
        status_code = 500

        def raise_for_status(self):
            raise requests.exceptions.HTTPError("500 Server Error")

        def json(self):
            return {"error": "model not found"}

    monkeypatch.setattr(ollama_service.requests, "post", lambda *args, **kwargs: FakeResponse())

    result = ollama_service.ask_ollama("bonjour")

    assert isinstance(result, str)
    assert "Erreur Ollama" in result
