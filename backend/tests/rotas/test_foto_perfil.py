"""Foto de perfil: envio, troca, remoção e persistência no disco/banco depois de religar a API."""
import io
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Config
from app.main import criar_app
from tests.rotas.test_api import PNG, cadastrar_e_logar

JPG = b"\xff\xd8\xff" + b"0" * 30


def _enviar(cliente, conteudo, nome="eu.png"):
    return cliente.put("/usuarios/eu/foto", files={"foto": (nome, io.BytesIO(conteudo), "image/png")})


def test_usuario_sem_foto_comeca_com_foto_url_nula(cliente):
    assert cadastrar_e_logar(cliente).json()["foto_url"] is None


def test_enviar_foto_devolve_endereco_e_o_arquivo_fica_acessivel(cliente):
    cadastrar_e_logar(cliente)
    r = _enviar(cliente, PNG)
    assert r.status_code == 200
    url = r.json()["foto_url"]
    assert url.startswith("/fotos/") and url.endswith(".png")
    assert cliente.get(url).content == PNG
    assert cliente.get("/auth/eu").json()["foto_url"] == url


def test_trocar_foto_apaga_a_anterior_e_remover_limpa(cliente):
    cadastrar_e_logar(cliente)
    pasta = Path(cliente.app.state.config.pasta_fotos)
    primeira = _enviar(cliente, PNG).json()["foto_url"]
    segunda = _enviar(cliente, JPG, "eu.jpg").json()["foto_url"]
    assert primeira != segunda and segunda.endswith(".jpg")
    assert [p.name for p in pasta.iterdir()] == [segunda.split("/")[-1]]
    r = cliente.delete("/usuarios/eu/foto")
    assert r.status_code == 200 and r.json()["foto_url"] is None
    assert list(pasta.iterdir()) == []


def test_foto_invalida_ou_grande_e_recusada(cliente):
    cadastrar_e_logar(cliente)
    r = _enviar(cliente, b"<script>alert(1)</script>", "x.png")
    assert r.status_code == 422 and r.json()["codigo"] == "foto_tipo"
    r = _enviar(cliente, b"\x89PNG\r\n\x1a\n" + b"0" * (2 * 1024 * 1024 + 10))
    assert r.status_code == 422 and r.json()["codigo"] == "foto_grande"


def test_foto_exige_login(cliente):
    assert _enviar(TestClient(cliente.app), PNG).status_code == 401


def test_foto_continua_salva_depois_de_religar_a_api(tmp_path):
    cfg = Config()
    cfg.database_url = f"sqlite:///{tmp_path / 'teste.db'}"
    cfg.pasta_capas, cfg.pasta_fotos = str(tmp_path / "capas"), str(tmp_path / "fotos")
    primeiro = TestClient(criar_app(cfg))
    cadastrar_e_logar(primeiro)
    url = _enviar(primeiro, PNG).json()["foto_url"]

    religado = TestClient(criar_app(cfg))  # mesma pasta e mesmo banco, processo "novo"
    r = religado.post("/auth/login", json={"email": "diego@mail.com", "senha": "senha-forte"})
    assert r.json()["foto_url"] == url
    assert religado.get(url).content == PNG
