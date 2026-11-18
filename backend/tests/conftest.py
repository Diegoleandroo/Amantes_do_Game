import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.main import criar_app


@pytest.fixture(autouse=True)
def sem_chaves_externas(monkeypatch):
    """Os testes nunca falam com o IGDB/RAWG de verdade, mesmo que o .env da máquina tenha as chaves."""
    for nome in ("twitch_client_id", "twitch_client_secret", "rawg_chave"):
        monkeypatch.setattr(Config, nome, "")


@pytest.fixture
def cliente(tmp_path):
    cfg = Config()
    cfg.database_url = f"sqlite:///{tmp_path / 'teste.db'}"
    cfg.pasta_capas = str(tmp_path / "capas")
    cfg.pasta_fotos = str(tmp_path / "fotos")
    return TestClient(criar_app(cfg))
