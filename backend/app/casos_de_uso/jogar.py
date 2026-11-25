"""Jogar pelo PC: cadastrar emuladores, dizer onde cada jogo está e abrir o jogo."""
import ntpath

from app.dominio import jogar as regras
from app.dominio.entidades import Emulador, Instalacao
from app.dominio.erros import Conflito, DadosInvalidos, NaoEncontrado

# O que a janela "Procurar..." mostra para cada tipo de arquivo (constantes: nada vem do usuário).
_FILTRO_ROM = ";".join("*" + e for e in regras.EXTENSOES_ROM)
JANELAS = {
    "jogo": ("Escolha o jogo (executável ou atalho)", "Jogos e atalhos (*.exe;*.lnk;*.url)|*.exe;*.lnk;*.url"),
    "emulador": ("Escolha o emulador", "Emuladores (*.exe)|*.exe"),
    "rom": ("Escolha a ISO ou ROM do jogo", f"ISOs e ROMs|{_FILTRO_ROM}"),
}


def _conferir_existe(arquivos, caminho: str) -> None:
    if not arquivos.existe(caminho):
        raise DadosInvalidos("arquivo_nao_encontrado", f"Arquivo não encontrado neste PC: {caminho}")


class EscolherArquivo:
    def __init__(self, escolhedor):
        self.escolhedor = escolhedor

    def executar(self, tipo: str) -> str | None:
        if tipo not in JANELAS:
            raise DadosInvalidos("escolher_tipo", "Tipo de arquivo inválido.")
        titulo, filtro = JANELAS[tipo]
        return self.escolhedor.escolher(titulo, filtro)


class GerenciarEmuladores:
    def __init__(self, emuladores, arquivos):
        self.emuladores = emuladores
        self.arquivos = arquivos

    def listar(self, usuario_id: int) -> list[Emulador]:
        return self.emuladores.listar_do_usuario(usuario_id)

    def _obter(self, usuario_id: int, emulador_id: int) -> Emulador:
        emulador = self.emuladores.obter(usuario_id, emulador_id)  # só acha os do próprio usuário
        if not emulador:
            raise NaoEncontrado("emulador_nao_encontrado", "Emulador não encontrado.")
        return emulador

    def salvar(self, usuario_id: int, nome: str, caminho: str, argumentos: str = "",
               emulador_id: int | None = None) -> Emulador:
        nome = regras.validar_nome_emulador(nome)
        caminho = regras.validar_caminho(caminho, regras.EXTENSOES_EMULADOR, "emulador_caminho")
        argumentos = regras.validar_argumentos(argumentos)
        _conferir_existe(self.arquivos, caminho)
        emulador = self._obter(usuario_id, emulador_id) if emulador_id else Emulador(usuario_id, nome, caminho)
        emulador.nome, emulador.caminho, emulador.argumentos = nome, caminho, argumentos
        return self.emuladores.salvar(emulador)

    def remover(self, usuario_id: int, emulador_id: int) -> None:
        self._obter(usuario_id, emulador_id)
        if self.emuladores.em_uso(emulador_id):
            raise Conflito("emulador_em_uso", "Há jogos usando este emulador. Troque-os de emulador antes.")
        self.emuladores.remover(emulador_id)


class GerenciarInstalacao:
    def __init__(self, instalacoes, emuladores, jogos, arquivos):
        self.instalacoes = instalacoes
        self.emuladores = emuladores
        self.jogos = jogos
        self.arquivos = arquivos

    def obter(self, usuario_id: int, jogo_id: int) -> tuple[Instalacao, Emulador | None] | None:
        instalacao = self.instalacoes.obter(usuario_id, jogo_id)
        if not instalacao:
            return None
        emulador = self.emuladores.obter(usuario_id, instalacao.emulador_id) if instalacao.emulador_id else None
        return instalacao, emulador

    def salvar(self, usuario_id: int, jogo_id: int, tipo: str, caminho: str,
               emulador_id: int | None = None) -> tuple[Instalacao, Emulador | None]:
        jogo = self.jogos.obter(jogo_id)
        if not jogo or jogo.excluido:
            raise NaoEncontrado("jogo_nao_encontrado", "Jogo não encontrado.")
        tipo = regras.validar_tipo(tipo)
        emulador = None
        if tipo == "pc":
            caminho = regras.validar_caminho(caminho, regras.EXTENSOES_JOGO_PC, "instalacao_caminho")
            emulador_id = None
        else:
            caminho = regras.validar_caminho(caminho, regras.EXTENSOES_ROM, "instalacao_rom")
            emulador = self.emuladores.obter(usuario_id, emulador_id) if emulador_id else None
            if not emulador:
                raise DadosInvalidos("instalacao_emulador", "Escolha um dos seus emuladores.")
        _conferir_existe(self.arquivos, caminho)
        instalacao = self.instalacoes.salvar(Instalacao(usuario_id, jogo_id, tipo, caminho, emulador_id))
        return instalacao, emulador

    def remover(self, usuario_id: int, jogo_id: int) -> None:
        self.instalacoes.remover(usuario_id, jogo_id)


class JogarJogo:
    """Abre o jogo no PC: executável/atalho direto, ou o emulador com a ISO/ROM."""

    def __init__(self, instalacoes, emuladores, arquivos, lancador, jogos):
        self.instalacoes = instalacoes
        self.emuladores = emuladores
        self.arquivos = arquivos
        self.lancador = lancador
        self.jogos = jogos

    def executar(self, usuario_id: int, jogo_id: int) -> Instalacao:
        jogo = self.jogos.obter(jogo_id)
        if not jogo or jogo.excluido:  # jogo tirado do catálogo não abre, mesmo que o vínculo tenha ficado
            raise NaoEncontrado("jogo_nao_encontrado", "Jogo não encontrado.")
        instalacao = self.instalacoes.obter(usuario_id, jogo_id)
        if not instalacao:
            raise NaoEncontrado("instalacao_nao_encontrada", "Diga primeiro onde este jogo está no seu PC.")
        _conferir_existe(self.arquivos, instalacao.caminho)  # pode ter sido movido ou apagado
        if instalacao.tipo == "pc":
            if regras.eh_atalho(instalacao.caminho):
                self.lancador.abrir_atalho(instalacao.caminho)
            else:  # roda a partir da pasta do jogo: muitos jogos procuram seus arquivos ali
                self.lancador.abrir([instalacao.caminho], ntpath.dirname(instalacao.caminho))
            return instalacao
        emulador = self.emuladores.obter(usuario_id, instalacao.emulador_id) if instalacao.emulador_id else None
        if not emulador:
            raise NaoEncontrado("emulador_nao_encontrado", "O emulador deste jogo não existe mais. Escolha outro.")
        _conferir_existe(self.arquivos, emulador.caminho)
        comando = regras.montar_comando_emulador(emulador.caminho, emulador.argumentos, instalacao.caminho)
        self.lancador.abrir(comando, ntpath.dirname(emulador.caminho))
        return instalacao
