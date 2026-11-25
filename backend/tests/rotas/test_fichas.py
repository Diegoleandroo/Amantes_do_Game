"""Preenchimento automático da ficha pela API, com uma fonte externa falsa."""
from fastapi.testclient import TestClient

from app.config import Config
from app.dominio.erros import FonteExternaIndisponivel
from app.dominio.fichas import FichaExterna, FichaResumo
from app.main import criar_app
from tests.rotas.test_api import cadastrar_e_logar

JPG = b"\xff\xd8\xff" + b"0" * 100


class FonteFalsa:
    def __init__(self, capa=JPG, fora=False):
        self.capa, self.fora, self.buscas = capa, fora, []

    def buscar(self, texto):
        if self.fora:
            raise FonteExternaIndisponivel("fichas_fora", "fora")
        self.buscas.append(texto)
        return [FichaResumo(4345, "Street Fighter II", 1991, "https://media.rawg.io/a.jpg"),
                FichaResumo(5, "Street Fighter Ano Zero", 1800)]

    def detalhar(self, id_externo):
        if id_externo != 4345:
            return None
        return FichaExterna(4345, "Street Fighter II", "RAWG", ano=1991, generos=["Action", "Fighting"],
                            plataformas=["SNES", "Genesis", "Jaguar"], historia="<p>Clássico.</p>",
                            idade_minima=13, capa_url="https://media.rawg.io/a.jpg" if self.capa else None)

    def baixar_capa(self, ficha):
        return self.capa


def _logado(cliente, fonte=None):
    cliente.app.state.fichas = fonte or FonteFalsa()
    cadastrar_e_logar(cliente)
    return cliente


def test_fichas_exigem_login(cliente):
    cliente.app.state.fichas = FonteFalsa()
    for caminho in ("/fichas?texto=street", "/fichas/4345", "/fichas/4345/capa"):
        assert cliente.get(caminho).status_code == 401, caminho


def test_buscar_devolve_candidatos_e_esconde_ano_invalido(cliente):
    _logado(cliente)
    r = cliente.get("/fichas", params={"texto": "  street "})
    assert r.status_code == 200
    assert r.json()[0] == {"id_externo": 4345, "nome": "Street Fighter II", "ano": 1991,
                           "capa_url": "https://media.rawg.io/a.jpg"}
    assert r.json()[1]["ano"] is None
    assert cliente.app.state.fichas.buscas == ["street"]


def test_busca_curta_nao_vai_para_a_fonte(cliente):
    _logado(cliente)
    r = cliente.get("/fichas", params={"texto": "s"})
    assert r.status_code == 422 and r.json()["codigo"] == "ficha_busca_curta"
    assert cliente.app.state.fichas.buscas == []


def test_sugestao_vem_com_os_ids_da_jogoteca(cliente):
    _logado(cliente)
    refs = cliente.get("/referencias").json()
    id_de = {g["nome"]: g["id"] for g in refs["generos"]}
    console = {c["nome"]: c["id"] for c in refs["consoles"]}
    faixa = {f["descricao"]: f["id"] for f in refs["faixas_etarias"]}
    s = cliente.get("/fichas/4345").json()
    assert s["nome"] == "Street Fighter II" and s["ano"] == 1991 and s["origem"] == "RAWG"
    assert s["genero_id"] == id_de["Luta"]
    assert s["console_ids"] == sorted([console["Super Nintendo"], console["Mega Drive"]])
    assert s["faixa_etaria_id"] == faixa["14 anos"]
    assert s["historia"] == "Clássico." and s["tem_capa"] is True


def test_sugestao_de_jogo_inexistente_e_id_invalido(cliente):
    _logado(cliente)
    r = cliente.get("/fichas/999")
    assert r.status_code == 404 and r.json()["codigo"] == "ficha_nao_encontrada"
    assert cliente.get("/fichas/0").status_code == 422
    assert cliente.get("/fichas/abc").status_code == 422


def test_fonte_fora_do_ar_responde_503(cliente):
    _logado(cliente, FonteFalsa(fora=True))
    r = cliente.get("/fichas", params={"texto": "street"})
    assert r.status_code == 503 and r.json()["codigo"] == "fichas_fora"


def test_capa_vem_como_imagem_e_serve_para_o_cadastro_normal(cliente):
    _logado(cliente)
    r = cliente.get("/fichas/4345/capa")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content == JPG
    s = cliente.get("/fichas/4345").json()
    novo = cliente.post("/jogos", data={
        "nome": s["nome"], "ano": str(s["ano"]), "genero_id": str(s["genero_id"]),
        "faixa_etaria_id": str(s["faixa_etaria_id"]), "console_ids": [str(i) for i in s["console_ids"]],
        "historia": s["historia"]}, files={"capa": ("capa.jpg", r.content, "image/jpeg")})
    assert novo.status_code == 201 and novo.json()["capa_url"]


def test_capa_que_nao_e_imagem_ou_inexistente(cliente):
    _logado(cliente, FonteFalsa(capa=b"<html>nao sou imagem</html>"))
    r = cliente.get("/fichas/4345/capa")
    assert r.status_code == 422 and r.json()["codigo"] == "capa_tipo"
    cliente.app.state.fichas = FonteFalsa(capa=None)
    r = cliente.get("/fichas/4345/capa")
    assert r.status_code == 404 and r.json()["codigo"] == "ficha_sem_capa"


def test_fichas_tem_limite_proprio_de_pedidos(tmp_path):
    cfg = Config()
    cfg.database_url = f"sqlite:///{tmp_path / 'teste.db'}"
    cfg.pasta_capas, cfg.pasta_fotos = str(tmp_path / "capas"), str(tmp_path / "fotos")
    cfg.limite_fichas_por_minuto = 3
    c = TestClient(criar_app(cfg), raise_server_exceptions=False)
    c.app.state.limitador_taxa.relogio = lambda: 1_000_030.0  # relógio parado: sem virada de janela
    _logado(c)
    codigos = [c.get(caminho).status_code for caminho in ("/fichas?texto=street", "/fichas/4345", "/fichas/4345/capa", "/fichas/4345")]
    assert codigos == [200, 200, 200, 429]
    assert c.get("/referencias").status_code == 200  # o resto da API continua livre
