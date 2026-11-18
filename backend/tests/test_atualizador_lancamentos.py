"""Atualização automática dos lançamentos enquanto a API está ligada."""
from datetime import date, timedelta

from app import atualizador_lancamentos as atualizador
from app.adaptadores.persistencia.banco import criar_fabrica_de_sessoes, preparar_banco
from app.adaptadores.persistencia.repositorios import RepositorioLancamentoSql
from app.config import Config
from app.dominio.entidades import Lancamento
from app.dominio.erros import FonteExternaIndisponivel


class FonteFalsa:
    def __init__(self, erro=False):
        self.chamadas, self.erro = 0, erro

    def proximos(self):
        self.chamadas += 1
        if self.erro:
            raise FonteExternaIndisponivel("igdb_fora", "fora do ar")
        return [Lancamento("Novo", date(2030, 1, 1), "PC", "IGDB", trailer_url="https://www.youtube.com/watch?v=x1")]


def _preparar(tmp_path, monkeypatch, fonte):
    motor, fabrica = criar_fabrica_de_sessoes(f"sqlite:///{tmp_path / 'b.db'}")
    preparar_banco(motor, fabrica)
    monkeypatch.setattr(atualizador, "escolher_fonte", lambda cfg: fonte)
    return fabrica


def _nomes(fabrica):
    with fabrica() as s:
        return [l.nome for l in RepositorioLancamentoSql(s).listar()]


def test_busca_quando_nao_ha_dados_e_nao_repete_se_estao_frescos(tmp_path, monkeypatch):
    fonte = FonteFalsa()
    fabrica = _preparar(tmp_path, monkeypatch, fonte)
    assert atualizador.atualizar_se_preciso(Config(), fabrica, 24) == 1
    assert _nomes(fabrica) == ["Novo"]
    assert atualizador.atualizar_se_preciso(Config(), fabrica, 24) is None  # acabou de atualizar
    assert fonte.chamadas == 1


def test_busca_de_novo_quando_os_dados_ficam_velhos(tmp_path, monkeypatch):
    fonte = FonteFalsa()
    fabrica = _preparar(tmp_path, monkeypatch, fonte)
    atualizador.atualizar_se_preciso(Config(), fabrica, 24)
    amanha = lambda: atualizador._agora_sem_fuso() + timedelta(hours=25)  # noqa: E731
    assert atualizador.atualizar_se_preciso(Config(), fabrica, 24, agora=amanha) == 1
    assert fonte.chamadas == 2


def test_falha_do_igdb_mantem_os_dados_antigos(tmp_path, monkeypatch):
    fabrica = _preparar(tmp_path, monkeypatch, FonteFalsa(erro=True))
    with fabrica() as s:
        RepositorioLancamentoSql(s).substituir_todos([Lancamento("Antigo", None, "", "IGDB")])
    amanha = lambda: atualizador._agora_sem_fuso() + timedelta(days=2)  # noqa: E731
    assert atualizador.atualizar_se_preciso(Config(), fabrica, 24, agora=amanha) is None
    assert _nomes(fabrica) == ["Antigo"]


def test_zero_horas_desliga_a_atualizacao():
    cfg = Config()
    cfg.atualizar_lancamentos_horas = 0
    assert atualizador.iniciar(cfg, None) is None
