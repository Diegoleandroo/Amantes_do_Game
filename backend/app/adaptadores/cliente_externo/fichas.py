"""Fontes para o preenchimento automático da ficha do jogo.

- FonteFichasSteam: loja Steam, sem chave (padrão). Boa para jogos de PC, inclusive relançamentos de clássicos.
- FonteFichasRawg: base RAWG (https://rawg.io/apidocs), com chave. Cobre também consoles antigos (SNES, PS1...).

As duas devolvem a ficha com os nomes da fonte (em inglês); a tradução para a JogoTeca fica no domínio.
"""
import re
from contextlib import contextmanager
from urllib.parse import urlparse

import httpx

from app.adaptadores.cliente_externo import capa_steam, ler_data_steam
from app.dominio.erros import FonteExternaIndisponivel
from app.dominio.fichas import MAX_RESULTADOS_FICHA, FichaExterna, FichaResumo
from app.dominio.regras import TAMANHO_MAX_CAPA

# A capa é baixada pelo servidor: só destes servidores de imagem, por HTTPS e sem seguir redirecionamento.
# Assim ninguém usa a API para buscar endereços internos (SSRF).
HOSTS_DE_CAPA = ("steamstatic.com", "steamcdn-a.akamaihd.net", "media.rawg.io")
_ANO = re.compile(r"\b(19[5-9]\d|20\d\d)\b")


def host_de_capa_permitido(url: str | None) -> bool:
    if not url:
        return False
    partes = urlparse(url)
    host = (partes.hostname or "").lower()
    return partes.scheme == "https" and any(host == h or host.endswith("." + h) for h in HOSTS_DE_CAPA)


def baixar_imagem(c, url: str) -> bytes | None:
    """Lê no máximo 2 MB + 1 byte: o domínio recusa o excesso com a mensagem de capa grande."""
    if not host_de_capa_permitido(url):
        return None
    with c.stream("GET", url, follow_redirects=False) as resposta:
        if resposta.status_code != 200:
            return None
        dados = bytearray()
        for parte in resposta.iter_bytes():
            dados += parte
            if len(dados) > TAMANHO_MAX_CAPA:
                break
    return bytes(dados[: TAMANHO_MAX_CAPA + 1]) or None


class _FonteHttp:
    ORIGEM = ""

    def __init__(self, cliente=None):
        self.cliente = cliente

    @contextmanager
    def _conexao(self):
        """Usa o cliente injetado (testes) ou abre um; qualquer falha de rede vira FonteExternaIndisponivel."""
        try:
            if self.cliente:
                yield self.cliente
            else:
                with httpx.Client(timeout=10, headers={"User-Agent": "JogoTeca/1.0"}) as c:
                    yield c
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as erro:
            raise FonteExternaIndisponivel(
                "fichas_fora", f"{self.ORIGEM} indisponível para preencher a ficha: {erro}") from erro

    def baixar_capa(self, ficha: FichaExterna) -> bytes | None:
        with self._conexao() as c:
            return baixar_imagem(c, ficha.capa_url)


class FonteFichasSteam(_FonteHttp):
    ORIGEM = "Steam"
    URL_BUSCA = "https://store.steampowered.com/api/storesearch/"
    URL_DETALHE = "https://store.steampowered.com/api/appdetails"

    def buscar(self, texto: str) -> list[FichaResumo]:
        with self._conexao() as c:
            resposta = c.get(self.URL_BUSCA, params={"term": texto, "l": "english", "cc": "BR"})
            resposta.raise_for_status()
            itens = (resposta.json() or {}).get("items") or []
        return [FichaResumo(id_externo=int(i["id"]), nome=i["name"], capa_url=i.get("tiny_image"))
                for i in itens if i.get("type") == "app" and i.get("id") and i.get("name")][:MAX_RESULTADOS_FICHA]

    def detalhar(self, id_externo: int) -> FichaExterna | None:
        with self._conexao() as c:
            resposta = c.get(self.URL_DETALHE, params={"appids": id_externo, "l": "english", "cc": "BR"})
            resposta.raise_for_status()
            dados = (resposta.json() or {}).get(str(id_externo)) or {}
            jogo = dados.get("data") if dados.get("success") else None
            if not jogo or jogo.get("type") != "game":
                return None
            plataformas = [nome for chave, nome in (("windows", "Windows"), ("mac", "macOS"), ("linux", "Linux"))
                           if (jogo.get("platforms") or {}).get(chave)]
            return FichaExterna(
                id_externo=id_externo, nome=(jogo.get("name") or "").strip(), origem=self.ORIGEM,
                ano=self._ano((jogo.get("release_date") or {}).get("date")),
                generos=[g["description"] for g in jogo.get("genres") or [] if g.get("description")],
                plataformas=plataformas,
                historia=jogo.get("short_description") or jogo.get("about_the_game"),
                idade_minima=self._idade(jogo.get("required_age")),
                capa_url=capa_steam(c, id_externo, jogo.get("header_image")))

    @staticmethod
    def _ano(texto: str | None) -> int | None:
        data = ler_data_steam(texto)
        if data:
            return data.year
        achado = _ANO.search(texto or "")  # "Q1 1998", "1998"
        return int(achado.group()) if achado else None

    @staticmethod
    def _idade(valor) -> int | None:
        """A Steam usa 0 para "não informado", então 0 não vira "Livre"."""
        try:
            idade = int(valor)
        except (TypeError, ValueError):
            return None
        return idade if idade > 0 else None


class FonteFichasRawg(_FonteHttp):
    ORIGEM = "RAWG"
    URL = "https://api.rawg.io/api/games"
    IDADE_ESRB = {"everyone": 0, "everyone-10-plus": 10, "teen": 13, "mature": 17, "adults-only": 18}

    def __init__(self, chave: str, cliente=None):
        super().__init__(cliente)
        self.chave = chave

    def _conferir_chave(self):
        if not self.chave:
            raise FonteExternaIndisponivel("rawg_sem_chave", "Defina RAWG_API_KEY para buscar fichas no RAWG.")

    def buscar(self, texto: str) -> list[FichaResumo]:
        self._conferir_chave()
        with self._conexao() as c:
            resposta = c.get(self.URL, params={
                "key": self.chave, "search": texto, "search_precise": "true", "page_size": MAX_RESULTADOS_FICHA})
            resposta.raise_for_status()
            itens = resposta.json().get("results") or []
        return [FichaResumo(id_externo=int(i["id"]), nome=i["name"], ano=self._ano(i.get("released")),
                            capa_url=i.get("background_image"))
                for i in itens if i.get("id") and i.get("name")]

    def detalhar(self, id_externo: int) -> FichaExterna | None:
        self._conferir_chave()
        with self._conexao() as c:
            resposta = c.get(f"{self.URL}/{id_externo}", params={"key": self.chave})
            if resposta.status_code == 404:
                return None
            resposta.raise_for_status()
            j = resposta.json()
        return FichaExterna(
            id_externo=id_externo, nome=(j.get("name") or "").strip(), origem=self.ORIGEM,
            ano=self._ano(j.get("released")),
            generos=[g["name"] for g in j.get("genres") or [] if g.get("name")],
            plataformas=[p["platform"]["name"] for p in j.get("platforms") or []
                         if (p.get("platform") or {}).get("name")],
            historia=j.get("description_raw") or j.get("description"),
            idade_minima=self.IDADE_ESRB.get((j.get("esrb_rating") or {}).get("slug")),
            capa_url=j.get("background_image"))

    @staticmethod
    def _ano(released: str | None) -> int | None:
        achado = _ANO.match(released or "")  # "1995-03-11"
        return int(achado.group()) if achado else None


def escolher_fonte_fichas(cfg):
    """RAWG se houver chave (cobre consoles antigos); senão a Steam, que não pede cadastro nenhum."""
    return FonteFichasRawg(cfg.rawg_chave) if cfg.rawg_chave else FonteFichasSteam()
