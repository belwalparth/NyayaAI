from pathlib import Path

import pytest

from scripts.configure_app import configure


def test_local_app_setup_generates_secret_once_and_preserves_existing_credentials(tmp_path: Path):
    path = tmp_path / ".env"
    path.write_text("DATABASE_URL=postgresql://fixture:fake@db/nyaya\nOPENAI_API_KEY=fake-existing-key\nGOOGLE_CLIENT_ID=existing-client\n", encoding="utf-8")
    assert configure(path)
    first = path.read_text(encoding="utf-8")
    secret = next(line.split("=", 1)[1] for line in first.splitlines() if line.startswith("BETTER_AUTH_SECRET="))
    proxy_secret = next(line.split("=", 1)[1] for line in first.splitlines() if line.startswith("API_PROXY_SECRET="))
    assert len(proxy_secret) >= 32 and proxy_secret != secret
    assert len(secret) >= 32 and "AUTH_DATABASE_URL=postgresql://fixture:fake@db/nyaya" in first
    assert "OPENAI_API_KEY=fake-existing-key" in first and "GOOGLE_CLIENT_ID=existing-client" in first
    assert not configure(path)
    assert path.read_text(encoding="utf-8") == first


@pytest.mark.parametrize("text", ["", "DATABASE_URL=postgresql://fixture@external.example/db\n",
                                  "DATABASE_URL=postgresql://fixture@db/nyaya\nBETTER_AUTH_SECRET=a\nBETTER_AUTH_SECRET=b\n"])
def test_app_setup_refuses_missing_external_or_duplicate_configuration(tmp_path: Path, text: str):
    path = tmp_path / ".env"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        configure(path)
    assert path.read_text(encoding="utf-8") == text
