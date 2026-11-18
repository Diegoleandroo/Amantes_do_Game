import httpx
import pytest

from app.adaptadores.cliente_externo import FonteIgdb, FonteRawg, FonteSteam, escolher_trailer_steam
from app.adaptadores.hash_senha import HashScrypt
from app.adaptadores.token_jwt import TokenJwt
from app.dominio.erros import FonteExternaIndisponivel


S = "s" * 40


def cliente_falso(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_rawg_converte_a_resposta_em_lancamentos():
    corpo = {"results": [
        {"name": "Jogo A", "released": "2027-03-01", "background_image": "https://media.rawg.io/a.jpg", "platforms": [{"platform": {"name": "PC"}}, {"platform": {"name": "PS5"}}]},
        {"name": "Jogo B", "released": None, "platforms": None}]}
    fonte = FonteRawg("chave", cliente=cliente_falso(lambda req: httpx.Response(200, json=corpo)))
    a, b = fonte.proximos()
    assert (a.nome, str(a.data_lancamento), a.plataformas, a.origem) == ("Jogo A", "2027-03-01", "PC, PS5", "RAWG")
    assert a.capa_url == "https://media.rawg.io/a.jpg"
    assert b.data_lancamento is None and b.plataformas == "" and b.capa_url is None


def test_rawg_fora_do_ar_ou_sem_chave():
    with pytest.raises(FonteExternaIndisponivel):
        FonteRawg("chave", cliente=cliente_falso(lambda req: httpx.Response(500))).proximos()
    with pytest.raises(FonteExternaIndisponivel) as erro:
        FonteRawg("").proximos()
    assert erro.value.codigo == "rawg_sem_chave"


def test_hash_nao_guarda_senha_e_confere():
    h = HashScrypt()
    a, b = h.gerar("senha-forte"), h.gerar("senha-forte")
    assert a != b and "senha-forte" not in a
    assert h.conferir("senha-forte", a) and not h.conferir("outra", a) and not h.conferir("x", "lixo")


def test_token_valido_adulterado_e_expirado():
    t = TokenJwt(S, 60)
    assert t.ler(t.gerar(7)) == 7
    assert t.ler(t.gerar(7) + "x") is None
    assert TokenJwt(S + "x", 60).ler(t.gerar(7)) is None
    assert TokenJwt(S, -1).ler(TokenJwt(S, -1).gerar(7)) is None


def test_igdb_pede_os_mais_aguardados_e_converte():
    chamadas = []

    def tratar(req):
        chamadas.append(req)
        if "oauth2/token" in str(req.url):
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 100})
        assert req.headers["Authorization"] == "Bearer tok" and req.headers["Client-ID"] == "id"
        consulta = req.content.decode()
        assert "sort hypes desc" in consulta and "hypes > 0" in consulta and "limit 20" in consulta
        assert "videos.video_id" in consulta
        return httpx.Response(200, json=[
            {"id": 2, "name": "Jogo B", "first_release_date": 1900172800, "hypes": 90},
            {"id": 1, "name": "Jogo A", "first_release_date": 1900000000, "hypes": 500,
             "cover": {"id": 5, "image_id": "co1abc"}, "platforms": [{"id": 6, "name": "PC"}, {"id": 48, "name": "PS4"}],
             "videos": [{"id": 8, "name": "Gameplay", "video_id": "gameplay01"},
                        {"id": 9, "name": "Official Reveal Trailer", "video_id": "dQw4w9WgXcQ"}]},
            {"id": 3, "name": "Sem data", "hypes": 10},
            {"id": 4, "first_release_date": 1900000000},
        ])

    a, b = FonteIgdb("id", "segredo", cliente=cliente_falso(tratar)).proximos()
    assert (a.nome, a.plataformas, a.origem, str(a.data_lancamento)) == ("Jogo A", "PC, PS4", "IGDB", "2030-03-17")
    assert a.capa_url == "https://images.igdb.com/igdb/image/upload/t_cover_big/co1abc.jpg"
    assert a.trailer_url == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"  # prefere o vídeo chamado "trailer"
    assert (b.nome, b.plataformas, b.capa_url, b.trailer_url) == ("Jogo B", "", None, None)  # ordenados por data
    assert len(chamadas) == 2


def test_escolher_trailer_ignora_codigos_estranhos():
    from app.adaptadores.cliente_externo import escolher_trailer
    assert escolher_trailer(None) is None and escolher_trailer([]) is None
    assert escolher_trailer([{"name": "Teaser", "video_id": "abc_DEF-123"}]) == "https://www.youtube.com/watch?v=abc_DEF-123"
    # Sem formato de código do YouTube: nunca vira link (evita montar URL com conteúdo de fora)
    assert escolher_trailer([{"name": "Trailer", "video_id": "x&list=evil"}, {"name": "T", "video_id": 5}]) is None


def test_igdb_sem_chave_ou_fora_do_ar():
    with pytest.raises(FonteExternaIndisponivel) as erro:
        FonteIgdb("", "").proximos()
    assert erro.value.codigo == "igdb_sem_chave"
    with pytest.raises(FonteExternaIndisponivel) as erro:
        FonteIgdb("id", "x", cliente=cliente_falso(lambda req: httpx.Response(403))).proximos()
    assert erro.value.codigo == "igdb_fora"


def test_limitador_bloqueia_e_libera_com_o_tempo():
    from app.adaptadores.limitador import LimitadorEmMemoria
    agora = [0.0]
    lim = LimitadorEmMemoria(max_falhas=2, janela_segundos=60, relogio=lambda: agora[0])
    lim.registrar_falha("k"); assert not lim.bloqueado("k")
    lim.registrar_falha("k"); assert lim.bloqueado("k") and not lim.bloqueado("outro")
    agora[0] = 61.0
    assert not lim.bloqueado("k")


HLS = "https://video.akamai.steamstatic.com/store_trailers/{n}/1/abc/2/hls_264_master.m3u8?t=3"


def _detalhe_steam(appid, nome, data, tipo="game", em_breve=True, videos=None):
    return {appid: {"success": True, "data": {
        "type": tipo, "name": nome, "release_date": {"coming_soon": em_breve, "date": data},
        "platforms": {"windows": True, "mac": True, "linux": False},
        "header_image": f"https://cdn.steam/{appid}/header.jpg", "movies": videos or []}}}


def test_steam_traz_os_mais_desejados_que_ainda_vao_sair_com_trailer():
    detalhes = {
        "10": _detalhe_steam("10", "Jogo B", "To be announced"),
        "20": _detalhe_steam("20", "Jogo A", "23 Feb, 2027", videos=[
            {"name": "Gameplay", "highlight": False, "hls_h264": HLS.format(n=1)},
            {"name": "Official Trailer", "highlight": True, "hls_h264": HLS.format(n=2)}]),
        "30": _detalhe_steam("30", "Já lançado", "1 Jan, 2020", em_breve=False),
        "40": _detalhe_steam("40", "Uma DLC", "Coming soon", tipo="dlc"),
    }

    def tratar(req):
        url = str(req.url)
        if "search/results" in url:
            assert req.url.params["filter"] == "popularwishlist"
            return httpx.Response(200, json={"items": [
                {"name": n, "logo": f"https://cdn.steam/store_item_assets/steam/apps/{i}/x/capsule.jpg"}
                for i, n in (("10", "B"), ("20", "A"), ("30", "C"), ("40", "D"), ("20", "A repetido"))]})
        if "library_600x900" in url:
            return httpx.Response(200 if "/20/" in url else 404)
        if "appdetails" in url:
            return httpx.Response(200, json=detalhes[req.url.params["appids"]])
        return httpx.Response(404)

    a, b = FonteSteam(pausa=0, cliente=cliente_falso(tratar)).proximos()
    assert (a.nome, str(a.data_lancamento), a.plataformas, a.origem) == ("Jogo A", "2027-02-23", "Windows, macOS", "Steam")
    assert a.trailer_url == HLS.format(n=2)  # o trailer em destaque
    assert a.capa_url.endswith("/20/library_600x900.jpg")  # capa vertical quando existe
    assert a.pagina_url == "https://store.steampowered.com/app/20/"
    assert (b.nome, b.data_lancamento, b.trailer_url) == ("Jogo B", None, None)  # data a definir fica por último
    assert b.capa_url == "https://cdn.steam/10/header.jpg"  # sem capa vertical: usa a horizontal


def test_trailer_steam_so_aceita_streaming_dos_servidores_da_steam():
    assert escolher_trailer_steam(None) is None
    assert escolher_trailer_steam([{"name": "Trailer", "hls_h264": "https://site-malicioso.com/x.m3u8"},
                                   {"name": "Trailer", "hls_h264": "javascript:alert(1)"}]) is None


def test_steam_fora_do_ar():
    with pytest.raises(FonteExternaIndisponivel) as erro:
        FonteSteam(pausa=0, cliente=cliente_falso(lambda req: httpx.Response(503))).proximos()
    assert erro.value.codigo == "steam_fora"


def test_fonte_padrao_e_a_steam_sem_chave():
    from app.atualizador_lancamentos import escolher_fonte
    from app.config import Config
    assert isinstance(escolher_fonte(Config()), FonteSteam)  # o conftest zera as chaves
