"""Mantém a lista de lançamentos em dia sozinha, enquanto a API está ligada.

Fonte padrão: a loja Steam (não precisa de chave). A API busca os lançamentos ao ligar (se os dados
guardados estiverem velhos ou vazios) e depois a cada N horas. Se a fonte falhar, os dados antigos
ficam e ela tenta de novo na próxima volta.
"""
import logging
import threading
from datetime import datetime, timedelta, timezone

from app.adaptadores.cliente_externo import FonteIgdb, FonteRawg, FonteSteam
from app.adaptadores.persistencia.repositorios import RepositorioLancamentoSql
from app.casos_de_uso.lancamentos import AtualizarLancamentos
from app.dominio.erros import FonteExternaIndisponivel
from app.logs import evento

INTERVALO_CONFERENCIA = 3600  # de hora em hora confere se já passou o tempo de atualizar


def escolher_fonte(cfg):
    """Steam por padrão, sem chave nenhuma. IGDB ou RAWG só se alguém configurar as chaves deles."""
    if cfg.twitch_client_id and cfg.twitch_client_secret:
        return FonteIgdb(cfg.twitch_client_id, cfg.twitch_client_secret)
    if cfg.rawg_chave:
        return FonteRawg(cfg.rawg_chave)
    return FonteSteam()


def _agora_sem_fuso() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)  # o banco guarda em UTC, sem fuso


def atualizar_se_preciso(cfg, fabrica, horas: int, agora=_agora_sem_fuso) -> int | None:
    """Atualiza se não houver dados ou se os guardados tiverem mais de `horas`. Devolve quantos gravou."""
    with fabrica() as sessao:
        repositorio = RepositorioLancamentoSql(sessao)
        datas = [l.atualizado_em for l in repositorio.listar() if l.atualizado_em]
        if datas and agora() - max(datas) < timedelta(hours=horas):
            return None
        try:
            total = AtualizarLancamentos(escolher_fonte(cfg), repositorio).executar()
        except FonteExternaIndisponivel as erro:
            evento(logging.ERROR, "lancamentos_auto_falhou", motivo=erro.mensagem)
            return None
    evento(logging.INFO, "lancamentos_auto_ok", total=total)
    return total


def iniciar(cfg, fabrica) -> threading.Event | None:
    """Liga a atualização em segundo plano. Devolve o sinal para pará-la (ou None se estiver desligada)."""
    horas = cfg.atualizar_lancamentos_horas
    if horas <= 0:
        return None
    parar = threading.Event()

    def laco():
        while not parar.is_set():
            try:
                atualizar_se_preciso(cfg, fabrica, horas)
            except Exception:  # nunca derruba a API por causa da atualização
                logging.getLogger("jogoteca").exception("lancamentos_auto_erro")
            parar.wait(INTERVALO_CONFERENCIA)

    threading.Thread(target=laco, name="atualizador-lancamentos", daemon=True).start()
    return parar
