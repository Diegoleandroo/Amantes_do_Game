import re
import time
from datetime import date, datetime, timedelta, timezone

import httpx

from app.dominio.entidades import Lancamento
from app.dominio.erros import FonteExternaIndisponivel


URL_CAPA_IGDB = "https://images.igdb.com/igdb/image/upload/t_cover_big/{imagem}.jpg"
URL_TRAILER = "https://www.youtube.com/watch?v={video}"  # o IGDB guarda o código do vídeo no YouTube
_VIDEO_ID_OK = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_")


def escolher_trailer(videos: list[dict] | None) -> str | None:
    """Entre os vídeos do jogo, prefere o que se chama "trailer"; senão, o primeiro.
    Só aceita códigos com o formato do YouTube, para nunca montar um link estranho."""
    validos = [v for v in videos or []
               if isinstance(v.get("video_id"), str) and 0 < len(v["video_id"]) <= 20 and set(v["video_id"]) <= _VIDEO_ID_OK]
    if not validos:
        return None
    trailer = next((v for v in validos if "trailer" in (v.get("name") or "").lower()), validos[0])
    return URL_TRAILER.format(video=trailer["video_id"])


class FonteRawg:
    """Busca os próximos lançamentos na API do RAWG (https://rawg.io/apidocs)."""

    URL = "https://api.rawg.io/api/games"

    def __init__(self, chave: str, dias_a_frente: int = 365, limite: int = 20, cliente=None):
        self.chave = chave
        self.dias = dias_a_frente
        self.limite = limite
        self.cliente = cliente

    def proximos(self) -> list[Lancamento]:
        if not self.chave:
            raise FonteExternaIndisponivel("rawg_sem_chave", "Defina RAWG_API_KEY para buscar lançamentos.")
        hoje = date.today()
        params = {
            "key": self.chave,
            "dates": f"{hoje.isoformat()},{(hoje + timedelta(days=self.dias)).isoformat()}",
            "ordering": "released",
            "page_size": self.limite,
        }
        try:
            if self.cliente:
                resposta = self.cliente.get(self.URL, params=params)
            else:
                with httpx.Client(timeout=15) as c:
                    resposta = c.get(self.URL, params=params)
            resposta.raise_for_status()
            itens = resposta.json()["results"]
        except (httpx.HTTPError, KeyError, ValueError) as erro:
            raise FonteExternaIndisponivel("rawg_fora", f"RAWG indisponível: {erro}") from erro
        agora = datetime.now(timezone.utc)
        return [
            Lancamento(
                nome=i["name"],
                data_lancamento=date.fromisoformat(i["released"]) if i.get("released") else None,
                plataformas=", ".join(p["platform"]["name"] for p in i.get("platforms") or []),
                origem="RAWG",
                atualizado_em=agora,
                capa_url=i.get("background_image"),
            )
            for i in itens
        ]


class FonteIgdb:
    """Busca no IGDB (https://api-docs.igdb.com) os jogos MAIS AGUARDADOS que serão lançados.

    O IGDB pertence à Twitch: primeiro troca-se o Client ID e o Client Secret por um token
    temporário, depois consulta-se a lista de jogos. A popularidade vem do campo `hypes`
    (quantas pessoas já seguem o jogo antes do lançamento).
    """

    URL_TOKEN = "https://id.twitch.tv/oauth2/token"
    URL_JOGOS = "https://api.igdb.com/v4/games"

    def __init__(self, client_id: str, client_secret: str, limite: int = 20, dias_a_frente: int = 365, cliente=None):
        self.client_id = client_id
        self.client_secret = client_secret
        self.limite = limite
        self.dias = dias_a_frente
        self.cliente = cliente

    def proximos(self) -> list[Lancamento]:
        if not self.client_id or not self.client_secret:
            raise FonteExternaIndisponivel(
                "igdb_sem_chave", "Defina TWITCH_CLIENT_ID e TWITCH_CLIENT_SECRET para buscar lançamentos.")
        try:
            if self.cliente:
                itens = self._buscar(self.cliente)
            else:
                with httpx.Client(timeout=15) as c:
                    itens = self._buscar(c)
            return self._converter(itens)
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as erro:
            raise FonteExternaIndisponivel("igdb_fora", f"IGDB indisponível: {erro}") from erro

    def _buscar(self, c) -> list[dict]:
        resposta = c.post(self.URL_TOKEN, params={
            "client_id": self.client_id, "client_secret": self.client_secret, "grant_type": "client_credentials"})
        resposta.raise_for_status()
        token = resposta.json()["access_token"]
        agora = int(datetime.now(timezone.utc).timestamp())
        fim = agora + self.dias * 86400
        consulta = (
            "fields name, first_release_date, hypes, cover.image_id, platforms.name, videos.name, videos.video_id; "
            f"where first_release_date > {agora} & first_release_date < {fim} & hypes > 0; "
            f"sort hypes desc; limit {self.limite};"
        )
        resposta = c.post(self.URL_JOGOS, content=consulta,
                          headers={"Client-ID": self.client_id, "Authorization": f"Bearer {token}"})
        resposta.raise_for_status()
        return resposta.json()

    def _converter(self, itens: list[dict]) -> list[Lancamento]:
        """Os mais aguardados, mostrados por ordem de data de lançamento."""
        agora = datetime.now(timezone.utc)
        lancamentos = []
        for i in itens:
            if not i.get("name") or not i.get("first_release_date"):
                continue
            imagem = (i.get("cover") or {}).get("image_id")
            plataformas = [p["name"] for p in i.get("platforms") or [] if p.get("name")]
            lancamentos.append(Lancamento(
                nome=i["name"],
                data_lancamento=datetime.fromtimestamp(i["first_release_date"], tz=timezone.utc).date(),
                plataformas=", ".join(plataformas), origem="IGDB", atualizado_em=agora,
                capa_url=URL_CAPA_IGDB.format(imagem=imagem) if imagem else None,
                trailer_url=escolher_trailer(i.get("videos"))))
        return sorted(lancamentos, key=lambda l: l.data_lancamento)


class FonteSteam:
    """Próximos lançamentos MAIS DESEJADOS da loja Steam, com o trailer de cada um. Não precisa de chave.

    1. A busca da loja ordenada por "mais desejados ainda não lançados" (filtro popularwishlist) dá os jogos.
    2. O detalhe de cada jogo (appdetails, um por vez) dá data, plataformas, capa e trailers.
    Os trailers da Steam são vídeos em streaming (HLS), que o front toca dentro da própria JogoTeca.
    """

    URL_BUSCA = "https://store.steampowered.com/search/results/"
    URL_DETALHE = "https://store.steampowered.com/api/appdetails"
    URL_PAGINA = "https://store.steampowered.com/app/{appid}/"
    URL_CAPA_VERTICAL = "https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900.jpg"
    FORMATOS_DATA = ("%d %b, %Y", "%b %d, %Y", "%d %B, %Y", "%B %d, %Y")

    def __init__(self, limite: int = 20, candidatos: int = 40, pausa: float = 0.3, cliente=None):
        self.limite = limite  # quantos lançamentos guardar
        self.candidatos = candidatos  # quantos jogos da busca conferir (alguns já saíram ou são DLC)
        self.pausa = pausa  # respiro entre pedidos, para não abusar da loja
        self.cliente = cliente

    def proximos(self) -> list[Lancamento]:
        try:
            if self.cliente:
                return self._buscar(self.cliente)
            with httpx.Client(timeout=15, follow_redirects=True, headers={"User-Agent": "JogoTeca/1.0"}) as c:
                return self._buscar(c)
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as erro:
            raise FonteExternaIndisponivel("steam_fora", f"Steam indisponível: {erro}") from erro

    def _buscar(self, c) -> list[Lancamento]:
        resposta = c.get(self.URL_BUSCA, params={
            "filter": "popularwishlist", "json": 1, "count": self.candidatos, "cc": "BR", "l": "english"})
        resposta.raise_for_status()
        ids = []
        for item in resposta.json()["items"]:
            achado = re.search(r"/apps/(\d+)/", item.get("logo") or "")
            if achado and achado.group(1) not in ids:
                ids.append(achado.group(1))
        agora = datetime.now(timezone.utc)
        lancamentos = []
        for appid in ids:
            if len(lancamentos) >= self.limite:
                break
            if self.pausa:
                time.sleep(self.pausa)
            lancamento = self._detalhar(c, appid, agora)
            if lancamento:
                lancamentos.append(lancamento)
        if ids and not lancamentos:
            raise ValueError("nenhum lançamento válido na resposta")
        return sorted(lancamentos, key=lambda l: (l.data_lancamento is None, l.data_lancamento or date.max))

    def _detalhar(self, c, appid: str, agora: datetime) -> Lancamento | None:
        """Um jogo da busca vira lançamento só se for jogo (não DLC) e ainda não tiver saído."""
        try:
            resposta = c.get(self.URL_DETALHE, params={"appids": appid, "cc": "BR", "l": "english"})
            resposta.raise_for_status()
            dados = (resposta.json() or {}).get(appid) or {}
        except (httpx.HTTPError, ValueError):
            return None  # um jogo com problema não derruba a lista inteira
        jogo = dados.get("data") if dados.get("success") else None
        if not jogo or jogo.get("type") != "game" or not (jogo.get("release_date") or {}).get("coming_soon"):
            return None
        plataformas = [nome for chave, nome in (("windows", "Windows"), ("mac", "macOS"), ("linux", "Linux"))
                       if (jogo.get("platforms") or {}).get(chave)]
        return Lancamento(
            nome=(jogo.get("name") or "?").strip(), data_lancamento=self._data(jogo["release_date"].get("date")),
            plataformas=", ".join(plataformas), origem="Steam", atualizado_em=agora,
            capa_url=self._capa(c, appid, jogo.get("header_image")),
            trailer_url=escolher_trailer_steam(jogo.get("movies")),
            pagina_url=self.URL_PAGINA.format(appid=appid))

    def _data(self, texto: str | None) -> date | None:
        return ler_data_steam(texto)

    def _capa(self, c, appid: str, horizontal: str | None) -> str | None:
        return capa_steam(c, appid, horizontal)


def ler_data_steam(texto: str | None) -> date | None:
    """"23 Feb, 2027" vira data; "To be announced", "Q1 2027" ou "2027" ficam como "a definir"."""
    for formato in FonteSteam.FORMATOS_DATA:
        try:
            return datetime.strptime((texto or "").strip(), formato).date()
        except ValueError:
            continue
    return None


def capa_steam(c, appid, horizontal: str | None) -> str | None:
    """Prefere a capa vertical (combina com os cartões); nem todo jogo tem, então confere antes."""
    vertical = FonteSteam.URL_CAPA_VERTICAL.format(appid=appid)
    try:
        if c.head(vertical).status_code == 200:
            return vertical
    except httpx.HTTPError:
        pass
    return horizontal


def escolher_trailer_steam(videos: list[dict] | None) -> str | None:
    """Prefere o vídeo em destaque chamado "trailer"; só aceita streaming HLS dos servidores da Steam."""
    validos = [v for v in videos or [] if isinstance(v.get("hls_h264"), str) and _URL_VIDEO_STEAM.match(v["hls_h264"])]
    if not validos:
        return None
    def pontos(v):
        return (bool(v.get("highlight")), "trailer" in (v.get("name") or "").lower())
    return max(validos, key=pontos)["hls_h264"]


_URL_VIDEO_STEAM = re.compile(r"^https://video\.[a-z]+\.steamstatic\.com/[\w./%-]+\.m3u8(\?[\w=&.-]*)?$")
