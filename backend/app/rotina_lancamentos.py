"""Busca os próximos lançamentos agora (Steam, sem chave) e grava no banco.

A API já faz isso sozinha ao ligar e a cada 24 h; esta rotina serve para forçar uma atualização.
Rodar:  python -m app.rotina_lancamentos
Agendar: Agendador de Tarefas do Windows ou cron, 1 vez por dia.
"""
import logging
import sys

from app.atualizador_lancamentos import escolher_fonte
from app.adaptadores.persistencia.banco import criar_fabrica_de_sessoes, preparar_banco
from app.adaptadores.persistencia.repositorios import RepositorioLancamentoSql
from app.casos_de_uso.lancamentos import AtualizarLancamentos
from app.config import Config
from app.dominio.erros import FonteExternaIndisponivel
from app.logs import configurar_logs, evento


def main() -> int:
    cfg = Config()
    configurar_logs(cfg.log_nivel)
    motor, fabrica = criar_fabrica_de_sessoes(cfg.database_url)
    preparar_banco(motor, fabrica)
    fonte = escolher_fonte(cfg)  # Steam; IGDB/RAWG só se as chaves deles estiverem definidas
    with fabrica() as sessao:
        caso = AtualizarLancamentos(fonte, RepositorioLancamentoSql(sessao))
        try:
            total = caso.executar()
        except FonteExternaIndisponivel as erro:
            print(f"Não atualizou (os lançamentos antigos foram mantidos): {erro.mensagem}")
            evento(logging.ERROR, "rotina_lancamentos_falhou", motivo=erro.mensagem)
            return 1
    print(f"{total} lançamentos atualizados.")
    evento(logging.INFO, "rotina_lancamentos_ok", total=total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
