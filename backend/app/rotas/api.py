import logging

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Path, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field

from app.casos_de_uso.visoes import FiltroJogos
from app.dominio.entidades import DadosJogo
from app.dominio.regras import TAMANHO_MAX_BUSCA, TAMANHO_MAX_CAPA, TAMANHO_MAX_FOTO
from app.logs import evento
from app.rotas import formatos
from app.rotas.deps import COOKIE, Servicos, usuario_logado

router = APIRouter()

# Faixas aceitas na borda HTTP (a regra de negócio confere de novo, com mensagens próprias).
# Sem elas, um id como 99999999999999999999 estourava o inteiro do banco e virava erro 500.
INT_BANCO = 2**31 - 1
Id = Annotated[int, Path(ge=1, le=INT_BANCO)]
IdFiltro = Annotated[int | None, Query(ge=1, le=INT_BANCO)]
AnoFiltro = Annotated[int | None, Query(ge=-INT_BANCO, le=INT_BANCO)]
TextoBusca = Annotated[str | None, Query(max_length=TAMANHO_MAX_BUSCA * 2)]  # folga p/ espaços; o domínio corta
NomeForm = Annotated[str, Form(max_length=500)]
AnoForm = Annotated[int, Form(ge=-INT_BANCO, le=INT_BANCO)]
IdForm = Annotated[int, Form(ge=1, le=INT_BANCO)]
ConsolesForm = Annotated[list[Annotated[int, Field(ge=1, le=INT_BANCO)]], Form(max_length=50)]


# ---------- usuários e login ----------
# max_length aqui é só um teto contra corpos absurdos; os limites "de verdade" e as mensagens
# traduzidas ficam em dominio/regras.py (ex.: senha de 129 caracteres ainda recebe "senha_longa").
class NovoUsuario(BaseModel):
    nome: str = Field(max_length=200)
    email: str = Field(max_length=320)
    senha: str = Field(max_length=256)
    idioma: str = Field("pt", max_length=10)


class Credenciais(BaseModel):
    email: str = Field(max_length=320)
    senha: str = Field(max_length=256)


class NovoIdioma(BaseModel):
    idioma: str = Field(max_length=10)


@router.post("/usuarios", status_code=201)
def cadastrar_usuario(corpo: NovoUsuario, sv: Servicos = Depends()):
    return formatos.usuario(sv.cadastrar_usuario.executar(corpo.nome, corpo.email, corpo.senha, corpo.idioma))


@router.post("/auth/login")
def login(corpo: Credenciais, requisicao: Request, resposta: Response, sv: Servicos = Depends()):
    origem = requisicao.client.host if requisicao.client else ""
    usuario, token = sv.fazer_login.executar(corpo.email, corpo.senha, origem)
    evento(logging.INFO, "login_ok", usuario_id=usuario.id)
    resposta.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=sv.cfg.cookie_seguro,
                        max_age=sv.cfg.jwt_minutos * 60, path="/")
    return formatos.usuario(usuario)


@router.post("/auth/logout", status_code=204)
def logout(resposta: Response):
    resposta.delete_cookie(COOKIE, path="/")


@router.get("/auth/eu")
def quem_sou_eu(usuario=Depends(usuario_logado)):
    return formatos.usuario(usuario)


@router.put("/usuarios/eu/idioma")
def escolher_idioma(corpo: NovoIdioma, usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    return formatos.usuario(sv.escolher_idioma.executar(usuario.id, corpo.idioma))


@router.put("/usuarios/eu/foto")
def trocar_foto(foto: UploadFile = File(...), usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    conteudo = foto.file.read(TAMANHO_MAX_FOTO + 1)  # +1 para detectar arquivo grande demais
    return formatos.usuario(sv.trocar_foto.executar(usuario.id, conteudo))


@router.delete("/usuarios/eu/foto")
def remover_foto(usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    return formatos.usuario(sv.remover_foto.executar(usuario.id))


# ---------- jogos ----------
@router.get("/referencias")
def referencias(sv: Servicos = Depends()):
    return formatos.referencias(sv.referencias.executar())


@router.get("/jogos")
def listar_jogos(texto: TextoBusca = None, genero_id: IdFiltro = None, faixa_etaria_id: IdFiltro = None,
                 console_id: IdFiltro = None, ano: AnoFiltro = None, incluir_excluidos: bool = False,
                 _=Depends(usuario_logado), sv: Servicos = Depends()):
    filtro = FiltroJogos(texto, genero_id, faixa_etaria_id, console_id, ano, incluir_excluidos)
    return [formatos.jogo(v) for v in sv.listar_jogos.executar(filtro)]


def _ler_capa(capa: UploadFile | None) -> bytes | None:
    if capa is None or not capa.filename:
        return None
    conteudo = capa.file.read(TAMANHO_MAX_CAPA + 1)  # +1 para detectar arquivo grande demais
    return conteudo or None


@router.post("/jogos", status_code=201)
def cadastrar_jogo(nome: NomeForm, ano: AnoForm, genero_id: IdForm,
                   faixa_etaria_id: IdForm, console_ids: ConsolesForm,
                   historia: str | None = Form(None, max_length=10000), capa: UploadFile | None = File(None),
                   usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    dados = DadosJogo(nome, ano, genero_id, faixa_etaria_id, console_ids, historia)
    return formatos.jogo(sv.cadastrar_jogo.executar(usuario.id, dados, _ler_capa(capa)))


@router.get("/jogos/{jogo_id}")
def obter_jogo(jogo_id: Id, _=Depends(usuario_logado), sv: Servicos = Depends()):
    return formatos.jogo(sv.obter_jogo.executar(jogo_id))


@router.put("/jogos/{jogo_id}")
def editar_jogo(jogo_id: Id, nome: NomeForm, ano: AnoForm, genero_id: IdForm,
                faixa_etaria_id: IdForm, console_ids: ConsolesForm,
                historia: str | None = Form(None, max_length=10000), capa: UploadFile | None = File(None),
                usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    dados = DadosJogo(nome, ano, genero_id, faixa_etaria_id, console_ids, historia)
    return formatos.jogo(sv.editar_jogo.executar(usuario.id, jogo_id, dados, _ler_capa(capa)))


@router.delete("/jogos/{jogo_id}")
def excluir_jogo(jogo_id: Id, usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    return formatos.jogo(sv.excluir_jogo.executar(usuario.id, jogo_id))


@router.post("/jogos/{jogo_id}/restaurar")
def restaurar_jogo(jogo_id: Id, usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    return formatos.jogo(sv.restaurar_jogo.executar(usuario.id, jogo_id))


# ---------- avaliações (feedback) ----------
class NovaAvaliacao(BaseModel):
    nota: int = Field(ge=-1000, le=1000)  # a faixa 1–5 (com mensagem própria) é conferida no domínio
    comentario: str | None = Field(None, max_length=4000)


@router.put("/jogos/{jogo_id}/avaliacao")
def avaliar_jogo(jogo_id: Id, corpo: NovaAvaliacao, usuario=Depends(usuario_logado), sv: Servicos = Depends()):
    sv.avaliar_jogo.executar(usuario.id, jogo_id, corpo.nota, corpo.comentario)
    return formatos.jogo(sv.obter_jogo.executar(jogo_id))


@router.get("/jogos/{jogo_id}/avaliacoes")
def listar_avaliacoes(jogo_id: Id, _=Depends(usuario_logado), sv: Servicos = Depends()):
    return [formatos.avaliacao(a) for a in sv.listar_avaliacoes.executar(jogo_id)]


# ---------- preenchimento automático da ficha ----------
# Só consulta: o jogo é gravado pelo POST/PUT /jogos de sempre, depois que o usuário confere os campos.
@router.get("/fichas")
def buscar_fichas(texto: TextoBusca = None, _=Depends(usuario_logado), sv: Servicos = Depends()):
    return [formatos.ficha_resumo(f) for f in sv.buscar_fichas.executar(texto)]


@router.get("/fichas/{id_externo}")
def sugerir_ficha(id_externo: Id, _=Depends(usuario_logado), sv: Servicos = Depends()):
    return formatos.sugestao(sv.sugerir_ficha.executar(id_externo))


@router.get("/fichas/{id_externo}/capa")
def capa_da_ficha(id_externo: Id, _=Depends(usuario_logado), sv: Servicos = Depends()):
    conteudo, extensao = sv.capa_ficha.executar(id_externo)
    tipo = "image/jpeg" if extensao == "jpg" else f"image/{extensao}"
    return Response(conteudo, media_type=tipo, headers={"Cache-Control": "private, max-age=600"})


# ---------- lançamentos do mercado ----------
@router.get("/lancamentos")
def lancamentos(_=Depends(usuario_logado), sv: Servicos = Depends()):
    return [formatos.lancamento(l) for l in sv.listar_lancamentos.executar()]

