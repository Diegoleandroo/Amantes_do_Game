"""Regras puras para jogar pelo PC: quais arquivos valem e como montar o comando do emulador.

Nada aqui abre programa nem toca no disco: só valida texto e monta a lista de argumentos.
O comando é sempre uma LISTA (nunca uma linha de texto para o shell), então um caminho
com espaços, aspas ou "&" continua sendo só um caminho, e nunca vira outro comando.
"""
import ntpath
import shlex

from app.dominio.erros import DadosInvalidos

TIPOS = ("pc", "emulador")
EXTENSOES_JOGO_PC = (".exe", ".lnk", ".url")  # executável, atalho do Windows ou atalho da Steam/Epic
EXTENSOES_ATALHO = (".lnk", ".url")  # abertos pelo próprio Windows (como um duplo clique)
EXTENSOES_EMULADOR = (".exe",)
EXTENSOES_ROM = (
    ".iso", ".bin", ".cue", ".img", ".mdf", ".chd", ".cso", ".pbp", ".gcm", ".gcz", ".rvz", ".wbfs", ".wad",
    ".elf", ".nsp", ".xci", ".3ds", ".cia", ".nds", ".gba", ".gbc", ".gb", ".n64", ".z64", ".v64", ".sfc",
    ".smc", ".nes", ".md", ".gen", ".smd", ".sms", ".gg", ".a26", ".pce", ".zip", ".7z",
    ".m3u", ".gdi", ".cdi", ".ccd", ".nrg", ".ecm", ".rpx", ".wua", ".wud", ".wux", ".32x", ".ws", ".wsc",
    ".ngp", ".ngc", ".lnx", ".rom",
)
TAMANHO_MAX_CAMINHO = 1024
TAMANHO_MAX_ARGUMENTOS = 300
MARCADOR_ROM = "{rom}"


def _sem_controle(texto: str) -> bool:
    return not any(ord(c) < 32 for c in texto)


def validar_caminho(caminho: str | None, extensoes: tuple[str, ...], codigo: str) -> str:
    """Caminho absoluto do Windows (C:\\... ou \\\\servidor\\...), com uma das extensões aceitas."""
    caminho = (caminho or "").strip().strip('"').strip()
    if not caminho or len(caminho) > TAMANHO_MAX_CAMINHO or not _sem_controle(caminho):
        raise DadosInvalidos(codigo, "Informe o caminho completo do arquivo.")
    if not ntpath.isabs(caminho) or not (caminho[1:3] == ":\\" or caminho.startswith("\\\\")):
        raise DadosInvalidos(codigo, "Informe o caminho completo do arquivo (ex.: C:\\Jogos\\jogo.exe).")
    if ntpath.splitext(caminho)[1].lower() not in extensoes:
        raise DadosInvalidos(codigo, "Tipo de arquivo não aceito: " + ", ".join(extensoes))
    return caminho


def validar_argumentos(argumentos: str | None) -> str:
    argumentos = (argumentos or "").strip()
    if len(argumentos) > TAMANHO_MAX_ARGUMENTOS or not _sem_controle(argumentos):
        raise DadosInvalidos("emulador_argumentos", f"Os argumentos devem ter até {TAMANHO_MAX_ARGUMENTOS} caracteres.")
    try:
        _dividir(argumentos)
    except ValueError as erro:
        raise DadosInvalidos("emulador_argumentos", "Argumentos inválidos (confira as aspas).") from erro
    return argumentos


def validar_nome_emulador(nome: str | None) -> str:
    nome = (nome or "").strip()
    if not 1 <= len(nome) <= 80:
        raise DadosInvalidos("emulador_nome", "O nome do emulador deve ter entre 1 e 80 caracteres.")
    return nome


def validar_tipo(tipo: str | None) -> str:
    if tipo not in TIPOS:
        raise DadosInvalidos("instalacao_tipo", "Escolha: jogo de PC ou emulador.")
    return tipo


def eh_atalho(caminho: str) -> bool:
    return ntpath.splitext(caminho)[1].lower() in EXTENSOES_ATALHO


def _dividir(argumentos: str) -> list[str]:
    """Divide como o Prompt do Windows: respeita aspas e mantém as barras invertidas dos caminhos."""
    partes = shlex.split(argumentos, posix=False)
    return [p[1:-1] if len(p) >= 2 and p[0] == p[-1] == '"' else p for p in partes]


def montar_comando_emulador(executavel: str, argumentos: str, rom: str) -> list[str]:
    """Ex.: ("C:\\Dolphin\\Dolphin.exe", "-b -e {rom}", "D:\\ISOs\\Zelda.rvz")
    vira ["C:\\Dolphin\\Dolphin.exe", "-b", "-e", "D:\\ISOs\\Zelda.rvz"].
    Sem {rom} nos argumentos, o jogo vai no fim (é o que a maioria dos emuladores espera)."""
    partes = _dividir(argumentos)
    if any(MARCADOR_ROM in p for p in partes):
        partes = [p.replace(MARCADOR_ROM, rom) for p in partes]
    else:
        partes.append(rom)
    return [executavel, *partes]
