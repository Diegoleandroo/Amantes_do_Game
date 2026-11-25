"""Adaptadores do preenchimento automático, com respostas HTTP simuladas (nunca falam com a internet)."""
import httpx
import pytest

from app.adaptadores.cliente_externo.fichas import (FonteFichasRawg, FonteFichasSteam, baixar_imagem,
                                                    escolher_fonte_fichas, host_de_capa_permitido)
from app.config import Config
from app.dominio.erros import FonteExternaIndisponivel
from app.dominio.fichas import FichaExterna
from app.dominio.regras import TAMANHO_MAX_CAPA

JPG = b"\xff\xd8\xff" + b"0" * 100


def cliente_falso(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


# ---------------------------------------------------------------- Steam
def _steam(pedido: httpx.Request):
    if pedido.url.path == "/api/storesearch/":
        assert pedido.url.params["term"] == "chrono"
        return httpx.Response(200, json={"items": [
            {"type": "app", "id": 613830, "name": "CHRONO TRIGGER", "tiny_image": "https://shared.akamai.steamstatic.com/t.jpg"},
            {"type": "sub", "id": 1, "name": "Pacote"}]})
    if pedido.url.path == "/api/appdetails":
        appid = pedido.url.params["appids"]
        if appid == "1":
            return httpx.Response(200, json={"1": {"success": False}})
        return httpx.Response(200, json={appid: {"success": True, "data": {
            "type": "game", "name": "CHRONO TRIGGER", "release_date": {"date": "27 Feb, 2018"},
            "genres": [{"description": "RPG"}], "platforms": {"windows": True, "mac": False},
            "short_description": "Viagem no &quot;tempo&quot;.", "required_age": "0",
            "header_image": "https://shared.akamai.steamstatic.com/h.jpg"}}})
    if pedido.method == "HEAD":
        return httpx.Response(200)
    return httpx.Response(404)


def test_steam_busca_so_aplicativos():
    resultados = FonteFichasSteam(cliente=cliente_falso(_steam)).buscar("chrono")
    assert [(r.id_externo, r.nome) for r in resultados] == [(613830, "CHRONO TRIGGER")]


def test_steam_detalha_com_ano_generos_plataformas_e_capa_vertical():
    ficha = FonteFichasSteam(cliente=cliente_falso(_steam)).detalhar(613830)
    assert (ficha.nome, ficha.ano, ficha.origem) == ("CHRONO TRIGGER", 2018, "Steam")
    assert ficha.generos == ["RPG"] and ficha.plataformas == ["Windows"]
    assert ficha.idade_minima is None  # "0" na Steam é "não informado"
    assert ficha.capa_url.endswith("/613830/library_600x900.jpg")


def test_steam_sem_o_jogo_devolve_none_e_fora_do_ar_vira_indisponivel():
    assert FonteFichasSteam(cliente=cliente_falso(_steam)).detalhar(1) is None
    fora = FonteFichasSteam(cliente=cliente_falso(lambda p: httpx.Response(503)))
    with pytest.raises(FonteExternaIndisponivel) as erro:
        fora.buscar("chrono")
    assert erro.value.codigo == "fichas_fora"


def test_steam_ano_de_data_incompleta():
    assert FonteFichasSteam._ano("Q1 1998") == 1998
    assert FonteFichasSteam._ano("Coming soon") is None


# ---------------------------------------------------------------- RAWG
def _rawg(pedido: httpx.Request):
    assert pedido.url.params["key"] == "k"
    if pedido.url.path == "/api/games":
        return httpx.Response(200, json={"results": [
            {"id": 4345, "name": "Street Fighter II", "released": "1991-03-01", "background_image": "https://media.rawg.io/a.jpg"}]})
    if pedido.url.path == "/api/games/4345":
        return httpx.Response(200, json={
            "name": "Street Fighter II", "released": "1991-03-01", "genres": [{"name": "Fighting"}],
            "platforms": [{"platform": {"name": "SNES"}}, {"platform": {"name": "Genesis"}}],
            "esrb_rating": {"slug": "teen"}, "description_raw": "Clássico de luta.",
            "background_image": "https://media.rawg.io/a.jpg"})
    return httpx.Response(404)


def test_rawg_busca_e_detalha():
    fonte = FonteFichasRawg("k", cliente=cliente_falso(_rawg))
    resumo, = fonte.buscar("street")
    assert (resumo.id_externo, resumo.ano) == (4345, 1991)
    ficha = fonte.detalhar(4345)
    assert ficha.plataformas == ["SNES", "Genesis"] and ficha.generos == ["Fighting"]
    assert ficha.idade_minima == 13 and ficha.historia == "Clássico de luta."
    assert fonte.detalhar(999) is None


def test_rawg_sem_chave():
    with pytest.raises(FonteExternaIndisponivel) as erro:
        FonteFichasRawg("").buscar("street")
    assert erro.value.codigo == "rawg_sem_chave"


def test_fonte_padrao_e_steam_e_com_chave_e_rawg():
    cfg = Config()
    assert isinstance(escolher_fonte_fichas(cfg), FonteFichasSteam)
    cfg.rawg_chave = "k"
    assert isinstance(escolher_fonte_fichas(cfg), FonteFichasRawg)


# ---------------------------------------------------------------- download da capa (SSRF)
def test_so_baixa_capa_dos_servidores_de_imagem_por_https():
    assert host_de_capa_permitido("https://shared.akamai.steamstatic.com/a.jpg")
    assert host_de_capa_permitido("https://media.rawg.io/media/a.jpg")
    for ruim in ("http://media.rawg.io/a.jpg", "https://127.0.0.1/a.jpg", "https://steamstatic.com.mal.com/a.jpg",
                 "https://mal.com/?x=steamstatic.com", "file:///etc/passwd", None, ""):
        assert not host_de_capa_permitido(ruim), ruim


def test_capa_de_host_estranho_nem_e_pedida():
    pedidos = []
    c = cliente_falso(lambda p: pedidos.append(p) or httpx.Response(200, content=JPG))
    assert baixar_imagem(c, "https://169.254.169.254/latest/meta-data") is None
    assert pedidos == []


def test_capa_nao_segue_redirecionamento():
    c = cliente_falso(lambda p: httpx.Response(302, headers={"Location": "http://127.0.0.1/segredo"}))
    assert baixar_imagem(c, "https://media.rawg.io/a.jpg") is None


def test_capa_gigante_para_de_ser_lida_no_limite():
    c = cliente_falso(lambda p: httpx.Response(200, content=b"\xff" * (TAMANHO_MAX_CAPA * 3)))
    conteudo = baixar_imagem(c, "https://media.rawg.io/a.jpg")
    assert len(conteudo) == TAMANHO_MAX_CAPA + 1  # o domínio recusa com "capa_grande"


def test_baixar_capa_pela_fonte():
    fonte = FonteFichasSteam(cliente=cliente_falso(lambda p: httpx.Response(200, content=JPG)))
    ficha = FichaExterna(1, "X", "Steam", capa_url="https://shared.akamai.steamstatic.com/a.jpg")
    assert fonte.baixar_capa(ficha) == JPG
