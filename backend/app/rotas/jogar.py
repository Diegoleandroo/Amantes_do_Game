"""Rotas de "jogar pelo PC": a JogoTeca como ponte entre o catálogo e os jogos/emuladores do computador.

Abrir programas a partir de uma página web é perigoso, então há três travas antes de qualquer caso de uso:
1. Liga/desliga (JOGAR_NESTE_PC): desligado em produção, onde o servidor não é o PC do jogador.
2. Só pedidos do próprio PC (127.0.0.1 / ::1): ninguém na rede abre programas no seu computador.
3. Login, conferência de Origem (CSRF) e limite de taxa, que valem para a API toda.
Os caminhos são validados (absolutos, com extensão aceita, existentes) e os programas abertos sem shell.
"""
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request
from pydantic import BaseModel, Field

from app.dominio.erros import Proibido
from app.logs import evento
from app.rotas.deps import Servicos, usuario_logado

router = APIRouter()
Id = Annotated[int, Path(ge=1, le=2**31 - 1)]


def _motivo_bloqueio(request: Request) -> str | None:
    cfg = request.app.state.config
    if not cfg.jogar_neste_pc:
        return "jogar_desligado"
    if not request.client or request.client.host not in cfg.hosts_locais:
        return "somente_neste_pc"
    return None


def somente_neste_pc(request: Request) -> None:
    motivo = _motivo_bloqueio(request)
    if motivo == "jogar_desligado":
        raise Proibido(motivo, "Jogar pelo PC está desligado neste servidor.")
    if motivo:
        raise Proibido(motivo, "Abrir jogos só funciona no próprio PC onde a JogoTeca está rodando.")


NestePc = Depends(somente_neste_pc)


def _emulador(e) -> dict:
    return {"id": e.id, "nome": e.nome, "caminho": e.caminho, "argumentos": e.argumentos}


def _instalacao(par) -> dict | None:
    if not par:
        return None
    i, e = par
    return {"tipo": i.tipo, "caminho": i.caminho, "emulador": {"id": e.id, "nome": e.nome} if e else None}


@router.get("/neste-pc/status")
def status(request: Request, _=Depends(usuario_logado)):
    """O front pergunta antes de mostrar o botão Jogar."""
    motivo = _motivo_bloqueio(request)
    return {"jogar": motivo is None, "motivo": motivo,
            "procurar_arquivo": motivo is None and request.app.state.escolhedor.disponivel()}


class PedidoArquivo(BaseModel):
    tipo: str = Field(max_length=20)  # "jogo", "emulador" ou "rom"


@router.post("/neste-pc/escolher-arquivo", dependencies=[NestePc])
def escolher_arquivo(corpo: PedidoArquivo, _=Depends(usuario_logado), sv: Servicos = Depends()):
    """Abre a janela "Procurar..." do Windows no PC e devolve o caminho escolhido (ou null se cancelar)."""
    return {"caminho": sv.escolher_arquivo.executar(corpo.tipo)}


class DadosEmulador(BaseModel):
    nome: str = Field(max_length=200)
    caminho: str = Field(max_length=2048)
    argumentos: str = Field("", max_length=600)


@router.get("/neste-pc/emuladores", dependencies=[NestePc])
def listar_emuladores(usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    return [_emulador(e) for e in sv.emuladores.listar(usuario.id)]


@router.post("/neste-pc/emuladores", status_code=201, dependencies=[NestePc])
def cadastrar_emulador(corpo: DadosEmulador, usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    return _emulador(sv.emuladores.salvar(usuario.id, corpo.nome, corpo.caminho, corpo.argumentos))


@router.put("/neste-pc/emuladores/{emulador_id}", dependencies=[NestePc])
def editar_emulador(emulador_id: Id, corpo: DadosEmulador, usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    return _emulador(sv.emuladores.salvar(usuario.id, corpo.nome, corpo.caminho, corpo.argumentos, emulador_id))


@router.delete("/neste-pc/emuladores/{emulador_id}", status_code=204, dependencies=[NestePc])
def remover_emulador(emulador_id: Id, usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    sv.emuladores.remover(usuario.id, emulador_id)


@router.get("/neste-pc/instalados", dependencies=[NestePc])
def jogos_instalados(usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    """Ids dos jogos que o usuário já ligou a um arquivo deste PC (para mostrar "Jogar" na lista)."""
    return sorted(sv.instalacoes.ids_jogos_instalados(usuario.id))


class DadosInstalacao(BaseModel):
    tipo: str = Field(max_length=20)  # "pc" ou "emulador"
    caminho: str = Field(max_length=2048)
    emulador_id: int | None = Field(None, ge=1, le=2**31 - 1)


@router.get("/jogos/{jogo_id}/instalacao", dependencies=[NestePc])
def obter_instalacao(jogo_id: Id, usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    return _instalacao(sv.instalacao.obter(usuario.id, jogo_id))


@router.put("/jogos/{jogo_id}/instalacao", dependencies=[NestePc])
def salvar_instalacao(jogo_id: Id, corpo: DadosInstalacao, usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    return _instalacao(sv.instalacao.salvar(usuario.id, jogo_id, corpo.tipo, corpo.caminho, corpo.emulador_id))


@router.delete("/jogos/{jogo_id}/instalacao", status_code=204, dependencies=[NestePc])
def remover_instalacao(jogo_id: Id, usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    sv.instalacao.remover(usuario.id, jogo_id)


@router.post("/jogos/{jogo_id}/jogar", status_code=202, dependencies=[NestePc])
def jogar(jogo_id: Id, usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    instalacao = sv.jogar.executar(usuario.id, jogo_id)
    # Auditoria: abrir programa no PC é ação sensível. Registra quem, qual jogo e o tipo (não o caminho:
    # ele pode conter o nome de usuário do Windows).
    evento(logging.INFO, "jogo_aberto", usuario_id=usuario.id, jogo_id=jogo_id, tipo=instalacao.tipo)
    return {"aberto": True, "tipo": instalacao.tipo}
