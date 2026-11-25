"""Preencher a ficha do jogo a partir de uma base externa. O usuário confere e salva pelo cadastro normal:
nada aqui grava no banco."""
from app.casos_de_uso.visoes import SugestaoJogo
from app.dominio.erros import NaoEncontrado
from app.dominio.fichas import (MAX_RESULTADOS_FICHA, FichaExterna, FichaResumo, ano_aceito, escolher_consoles,
                                escolher_faixa, escolher_genero, limpar_historia, limpar_nome,
                                validar_busca_ficha)
from app.dominio.regras import descobrir_extensao_capa


def _obter(fonte, id_externo: int) -> FichaExterna:
    ficha = fonte.detalhar(id_externo)  # pode levantar FonteExternaIndisponivel
    if not ficha:
        raise NaoEncontrado("ficha_nao_encontrada", "Não achei esse jogo na base externa.")
    return ficha


class BuscarFichas:
    def __init__(self, fonte):
        self.fonte = fonte

    def executar(self, texto: str | None) -> list[FichaResumo]:
        resultados = self.fonte.buscar(validar_busca_ficha(texto))
        for r in resultados:
            r.nome, r.ano = limpar_nome(r.nome), ano_aceito(r.ano)
        return resultados[:MAX_RESULTADOS_FICHA]


class SugerirFicha:
    """Traduz a ficha externa para os gêneros, consoles e faixas cadastrados na JogoTeca."""

    def __init__(self, fonte, referencias):
        self.fonte = fonte
        self.referencias = referencias

    def executar(self, id_externo: int) -> SugestaoJogo:
        ficha = _obter(self.fonte, id_externo)
        refs = self.referencias.todas()
        return SugestaoJogo(
            id_externo=ficha.id_externo, origem=ficha.origem, nome=limpar_nome(ficha.nome),
            ano=ano_aceito(ficha.ano),
            genero_id=escolher_genero(ficha.generos, refs.generos),
            faixa_etaria_id=escolher_faixa(ficha.idade_minima, refs.faixas_etarias),
            console_ids=escolher_consoles(ficha.plataformas, refs.consoles),
            historia=limpar_historia(ficha.historia),
            tem_capa=bool(ficha.capa_url),
        )


class BaixarCapaFicha:
    """Entrega a capa externa como arquivo, para o front usá-la no envio normal (mesmas checagens de upload)."""

    def __init__(self, fonte):
        self.fonte = fonte

    def executar(self, id_externo: int) -> tuple[bytes, str]:
        ficha = _obter(self.fonte, id_externo)
        conteudo = self.fonte.baixar_capa(ficha) if ficha.capa_url else None
        if not conteudo:
            raise NaoEncontrado("ficha_sem_capa", "Esse jogo não tem capa na base externa.")
        return conteudo, descobrir_extensao_capa(conteudo)  # tamanho e tipo real conferidos
