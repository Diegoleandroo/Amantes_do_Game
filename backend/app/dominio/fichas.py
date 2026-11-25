"""Preenchimento automático da ficha: regras para traduzir o que vem de uma base externa (Steam, RAWG)
para o vocabulário da JogoTeca (gêneros, consoles e faixas etárias cadastrados). Nada aqui fala com a rede."""
import html
import re
import unicodedata
from dataclasses import dataclass, field

from app.dominio.erros import DadosInvalidos
from app.dominio.regras import ano_maximo, validar_texto_busca

TAMANHO_MIN_BUSCA_FICHA = 2
TAMANHO_MAX_HISTORIA = 5000
MAX_RESULTADOS_FICHA = 8


@dataclass
class FichaResumo:
    """Um resultado da busca: o bastante para o usuário reconhecer o jogo."""
    id_externo: int
    nome: str
    ano: int | None = None
    capa_url: str | None = None


@dataclass
class FichaExterna:
    """A ficha completa como a fonte externa descreve o jogo (nomes em inglês, ainda sem ids locais)."""
    id_externo: int
    nome: str
    origem: str
    ano: int | None = None
    generos: list[str] = field(default_factory=list)
    plataformas: list[str] = field(default_factory=list)
    historia: str | None = None
    idade_minima: int | None = None
    capa_url: str | None = None


def _chave(texto: str) -> str:
    """Compara sem acento, sem maiúsculas e sem pontuação: "Role-Playing" == "role playing"."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", sem_acento.lower()).strip()


# Nome externo (normalizado) -> nome do gênero na JogoTeca. Gêneros que já têm o mesmo nome
# (ex.: "RPG") casam sozinhos, sem precisar estar aqui.
GENEROS_EXTERNOS = {
    "action": "Ação", "adventure": "Aventura", "role playing games rpg": "RPG", "role playing": "RPG",
    "sports": "Esporte", "sport": "Esporte", "racing": "Corrida", "fighting": "Luta", "strategy": "Estratégia",
    "real time strategy rts": "Estratégia", "turn based strategy tbs": "Estratégia", "tactical": "Estratégia",
    "simulation": "Simulação", "simulator": "Simulação", "puzzle": "Quebra-cabeça", "horror": "Terror",
    "survival horror": "Terror", "platformer": "Plataforma", "platform": "Plataforma", "shooter": "Tiro",
}
GENEROS_GENERICOS = {"Ação", "Aventura"}  # quase todo jogo se diz "Action"; o gênero específico ganha

# Plataforma externa (normalizada) -> console da JogoTeca. Consoles com o mesmo nome casam sozinhos.
PLATAFORMAS_EXTERNAS = {
    "windows": "PC", "pc microsoft windows": "PC", "macos": "PC", "mac": "PC", "linux": "PC",
    "atari 2600": "Atari 2600", "nintendo entertainment system": "NES",
    "snes": "Super Nintendo", "super nintendo entertainment system": "Super Nintendo",
    "genesis": "Mega Drive", "sega genesis": "Mega Drive", "sega mega drive genesis": "Mega Drive",
    "playstation 1": "PlayStation", "ps1": "PlayStation", "xbox series s x": "Xbox Series",
    "xbox series x s": "Xbox Series", "game boy color": "Game Boy", "game boy advance": "Game Boy",
    "nintendo 3ds": "Nintendo DS", "nintendo dsi": "Nintendo DS", "playstation portable": "PSP",
    "nintendo gamecube": "GameCube", "switch": "Nintendo Switch",
}


def validar_busca_ficha(texto: str | None) -> str:
    texto = validar_texto_busca(texto) or ""
    if len(texto) < TAMANHO_MIN_BUSCA_FICHA:
        raise DadosInvalidos("ficha_busca_curta", "Digite pelo menos 2 letras do nome do jogo.")
    return texto


def limpar_nome(nome: str) -> str:
    """Lojas enfeitam o nome ("CHRONO TRIGGER®", "Street Fighter™ 6"); o catálogo guarda só o nome."""
    return re.sub(r"\s+", " ", re.sub(r"[™®©]", "", nome or "")).strip()[:120]


def ano_aceito(ano: int | None) -> int | None:
    """Só sugere anos que o cadastro aceitaria; os outros ficam para o usuário."""
    return ano if isinstance(ano, int) and 1950 <= ano <= ano_maximo() else None


def _por_nome(itens, atributo: str) -> dict[str, object]:
    return {_chave(getattr(i, atributo)): i for i in itens}


def escolher_genero(nomes_externos: list[str], generos) -> int | None:
    """O primeiro gênero conhecido, preferindo um específico (Luta, RPG...) a Ação/Aventura."""
    locais = _por_nome(generos, "nome")
    achados = []
    for nome in nomes_externos:
        chave = _chave(nome)
        genero = locais.get(chave) or locais.get(_chave(GENEROS_EXTERNOS.get(chave, "")))
        if genero and genero not in achados:
            achados.append(genero)
    escolhidos = [g for g in achados if g.nome not in GENEROS_GENERICOS] or achados
    return escolhidos[0].id if escolhidos else None


def escolher_consoles(nomes_externos: list[str], consoles) -> list[int]:
    locais = _por_nome(consoles, "nome")
    ids = set()
    for nome in nomes_externos:
        chave = _chave(nome)
        console = locais.get(chave) or locais.get(_chave(PLATAFORMAS_EXTERNAS.get(chave, "")))
        if console:
            ids.add(console.id)
    return sorted(ids)


def escolher_faixa(idade_minima: int | None, faixas) -> int | None:
    """A menor faixa que cobre a idade pedida ("Livre" = 0). Sem idade informada, não chuta."""
    if idade_minima is None:
        return None
    candidatas = []
    for f in faixas:
        numero = re.search(r"\d+", f.descricao)
        candidatas.append((int(numero.group()) if numero else 0, f.id))
    cobrem = sorted(c for c in candidatas if c[0] >= idade_minima)
    return cobrem[0][1] if cobrem else max(candidatas, default=(0, None))[1]


def limpar_historia(texto: str | None) -> str | None:
    """Descrição externa vira texto simples: sem HTML, sem espaços sobrando e dentro do limite do cadastro."""
    if not texto:
        return None
    texto = html.unescape(re.sub(r"<[^>]+>", " ", texto))
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\s*\n\s*", "\n", texto).strip()
    if len(texto) > TAMANHO_MAX_HISTORIA:
        texto = texto[: TAMANHO_MAX_HISTORIA - 1].rstrip() + "…"
    return texto or None
