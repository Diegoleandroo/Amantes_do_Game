from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import atualizador_lancamentos
from app.adaptadores.armazenamento_capas import CapasEmPasta
from app.adaptadores.cliente_externo.fichas import escolher_fonte_fichas
from app.adaptadores.limitador import LimitadorDeTaxa, LimitadorEmMemoria
from app.adaptadores.persistencia.banco import criar_fabrica_de_sessoes, preparar_banco
from app.config import Config
from app.dominio import erros
from app.logs import configurar_logs
from app.adaptadores.neste_pc import ArquivosLocais, EscolhedorWindows, LancadorLocal
from app.rotas.api import router
from app.rotas.jogar import router as router_jogar
from app.rotas.protecoes import (CabecalhosDeSeguranca, ConferirOrigem, LimiteDeCorpo, LimiteDeTaxa,
                                 RegistrarRequisicao, regras_padrao, resposta_de_validacao)

STATUS = {
    erros.DadosInvalidos: 422,
    erros.Conflito: 409,
    erros.NaoEncontrado: 404,
    erros.NaoAutenticado: 401,
    erros.FonteExternaIndisponivel: 503,
    erros.LimiteExcedido: 429,
    erros.Proibido: 403,
}
TAMANHO_MAX_REQUISICAO = 3 * 1024 * 1024  # a capa tem no máximo 2 MB; sobra folga para o formulário


def criar_app(config=None) -> FastAPI:
    cfg = config or Config()
    cfg.validar()
    configurar_logs(cfg.log_nivel)
    motor, fabrica = criar_fabrica_de_sessoes(cfg.database_url)

    @asynccontextmanager
    async def ciclo_de_vida(_app):
        # Só quando o servidor sobe de verdade (uvicorn): busca lançamentos no IGDB em segundo plano.
        parar = atualizador_lancamentos.iniciar(cfg, fabrica)
        yield
        if parar:
            parar.set()

    app = FastAPI(title="JogoTeca API", lifespan=ciclo_de_vida)
    preparar_banco(motor, fabrica)
    capas = CapasEmPasta(cfg.pasta_capas)
    app.state.config, app.state.fabrica, app.state.capas = cfg, fabrica, capas
    app.state.fotos = CapasEmPasta(cfg.pasta_fotos)  # fotos de perfil: arquivos no disco, outra pasta
    app.state.arquivos, app.state.lancador, app.state.escolhedor = ArquivosLocais(), LancadorLocal(), EscolhedorWindows()
    app.state.limitador = LimitadorEmMemoria(max_falhas=cfg.falhas_login_por_email)
    app.state.limitador_ip = LimitadorEmMemoria(max_falhas=cfg.falhas_login_por_ip)
    app.state.limitador_taxa = LimitadorDeTaxa()
    app.state.fichas = escolher_fonte_fichas(cfg)  # preenchimento automático da ficha (Steam ou RAWG)

    # Camadas de proteção. Starlette põe a ÚLTIMA adicionada por fora; ordem e motivos em rotas/protecoes.py.
    app.add_middleware(ConferirOrigem, origens_permitidas=cfg.origens_front)
    app.add_middleware(LimiteDeCorpo, max_bytes=TAMANHO_MAX_REQUISICAO)
    app.add_middleware(LimiteDeTaxa, limitador=app.state.limitador_taxa, regras=regras_padrao(cfg))
    app.add_middleware(RegistrarRequisicao)
    app.add_middleware(CabecalhosDeSeguranca, hsts=cfg.cookie_seguro)
    app.add_middleware(
        CORSMiddleware, allow_origins=cfg.origens_front, allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type"],
        expose_headers=["Retry-After", "X-Request-ID"], max_age=600,
    )

    @app.exception_handler(RequestValidationError)
    async def erro_de_validacao(request: Request, erro: RequestValidationError):
        request.state.codigo_erro = "requisicao_invalida"
        return resposta_de_validacao(erro)

    @app.exception_handler(erros.ErroDeDominio)
    async def erro_de_dominio(request: Request, erro: erros.ErroDeDominio):
        request.state.codigo_erro = erro.codigo
        status = next((s for t, s in STATUS.items() if isinstance(erro, t)), 400)
        return JSONResponse(status_code=status, content={"codigo": erro.codigo, "detalhe": erro.mensagem})

    @app.get("/saude")
    def saude() -> dict:
        """Confere se a API está de pé."""
        return {"status": "ok"}

    app.include_router(router)
    app.include_router(router_jogar)
    app.mount("/capas", StaticFiles(directory=cfg.pasta_capas), name="capas")
    app.mount("/fotos", StaticFiles(directory=cfg.pasta_fotos), name="fotos")
    return app


app = criar_app()
