from types import SimpleNamespace

from app.config import Settings
from app.services import gemini_service


def test_gemini_client_uses_api_key_mode(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_client(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(
        gemini_service,
        "settings",
        Settings(
            gemini_api_key="test-key",
            gemini_model="gemini-3.1-flash-lite",
            gemini_timeout_seconds=40,
        ),
    )
    monkeypatch.setattr(gemini_service.genai, "Client", fake_client)
    gemini_service._client.cache_clear()
    try:
        gemini_service._client()
    finally:
        gemini_service._client.cache_clear()

    assert captured["api_key"] == "test-key"
    assert captured["vertexai"] is False


def test_status_code_reads_http_response_status() -> None:
    error = RuntimeError("upstream request failed")
    error.response = SimpleNamespace(status_code=502)

    assert gemini_service._status_code(error) == 502
    assert gemini_service._is_transient(error) is True
