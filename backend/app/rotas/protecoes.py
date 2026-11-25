"""Proteções da camada HTTP (defesa em profundidade, antes de qualquer regra de negócio).

Ordem em que uma requisição atravessa as camadas (de fora para dentro):

    CORS → cabeçalhos de segurança → registro (logs) → limite de taxa → limite de corpo → origem → rotas

- O limite de taxa vem cedo: um pedido recusado custa quase nada (não lê corpo, não toca no banco).
- O registro fica por fora do limite: todo 429/413 aparece nos logs, com o IP.
- Os cabeçalhos de segurança ficam por fora de tudo: valem até para as respostas de erro.

As de proteção são middlewares ASGI "puras" (sem BaseHTTPMiddleware): recusam o pedido sem montar
Request e conseguem vigiar o corpo enquanto ele chega. Só o registro usa BaseHTTPMiddleware.
"""
import logging
import time
import uuid
from dataclasses import dataclass

from fastapi import Request
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.logs import evento

METODOS_SEGUROS = ("GET", "HEAD", "OPTIONS")


def _ip(scope) -> str:
    """IP de quem pediu. Atrás de proxy, rode o uvicorn com --proxy-headers e --forwarded-allow-ips
    apontando SÓ para o IP do proxy; assim este valor já vem do X-Forwarded-For confiável."""
    cliente = scope.get("client")
    return cliente[0] if cliente else "desconhecido"


def _erro(status: int, codigo: str, detalhe: str, cabecalhos: dict | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"codigo": codigo, "detalhe": detalhe}, headers=cabecalhos)


# ---------------------------------------------------------------- registro (logs)
class RegistrarRequisicao(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, chamar):
        """Dá um número a cada requisição, mede o tempo e registra o resultado. Erros inesperados viram 500 genérico."""
        numero = uuid.uuid4().hex[:12]
        inicio = time.perf_counter()
        try:
            resposta = await chamar(request)
        except Exception:
            logging.getLogger("jogoteca").exception(
                "erro_nao_tratado", extra={"dados": {"id": numero, "metodo": request.method, "caminho": request.url.path}})
            resposta = JSONResponse(status_code=500, content={
                "codigo": "erro_interno", "detalhe": "Erro interno. Informe o código ao suporte.", "id": numero})
        status = resposta.status_code
        resposta.headers["X-Request-ID"] = numero
        if request.url.path != "/saude":  # o Docker pergunta a cada 15 s; registrar seria ruído
            dados = {"id": numero, "metodo": request.method, "caminho": request.url.path, "status": status,
                     "ms": round((time.perf_counter() - inicio) * 1000)}
            codigo = getattr(request.state, "codigo_erro", None)
            if codigo:
                dados["codigo"] = codigo
            if status in (401, 403, 413, 429) and request.client:
                dados["ip"] = request.client.host  # só em eventos de segurança
            nivel = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
            evento(nivel, "requisicao", **dados)
        return resposta


# ---------------------------------------------------------------- limite de taxa (spam / DoS)
@dataclass(frozen=True)
class RegraDeTaxa:
    nome: str
    limite: int
    janela_segundos: int
    metodos: tuple[str, ...] | None = None  # None = todos
    caminho: str | None = None              # None = todos (exato, sem prefixo)
    prefixo: str | None = None              # ex.: "/fichas" vale para /fichas e /fichas/...

    def vale_para(self, metodo: str, caminho: str) -> bool:
        return ((self.metodos is None or metodo in self.metodos)
                and (self.caminho is None or caminho == self.caminho)
                and (self.prefixo is None or caminho == self.prefixo or caminho.startswith(self.prefixo + "/")))


def regras_padrao(cfg) -> list[RegraDeTaxa]:
    """Da mais ampla à mais específica. Um pedido precisa passar em TODAS as que valem para ele."""
    escrita = ("POST", "PUT", "PATCH", "DELETE")
    regras = [
        RegraDeTaxa("geral", cfg.limite_geral_por_minuto, 60),
        RegraDeTaxa("escrita", cfg.limite_escrita_por_minuto, 60, metodos=escrita),
        RegraDeTaxa("login", cfg.limite_login_por_minuto, 60, metodos=("POST",), caminho="/auth/login"),
        RegraDeTaxa("cadastro", cfg.limite_cadastro_por_hora, 3600, metodos=("POST",), caminho="/usuarios"),
        # Upload de foto grava arquivo em disco: limite próprio, bem menor, contra encher o disco.
        RegraDeTaxa("upload", cfg.limite_upload_foto_por_hora, 3600, metodos=("PUT",), caminho="/usuarios/eu/foto"),
        # Cada pedido de ficha vira pedidos à Steam/RAWG: limite próprio para não abusar delas (nem ser barrado).
        RegraDeTaxa("fichas", cfg.limite_fichas_por_minuto, 60, prefixo="/fichas"),
    ]
    return [r for r in regras if r.limite > 0]


class LimiteDeTaxa:
    """Recusa com 429 + Retry-After quem passa do limite de pedidos por IP."""

    ISENTOS = ("/saude",)  # o healthcheck do Docker não pode ser barrado

    def __init__(self, app, limitador, regras: list[RegraDeTaxa]):
        self.app, self.limitador, self.regras = app, limitador, regras

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] in self.ISENTOS or scope["method"] == "OPTIONS":
            return await self.app(scope, receive, send)
        ip, metodo, caminho = _ip(scope), scope["method"], scope["path"]
        for regra in self.regras:
            if not regra.vale_para(metodo, caminho):
                continue
            permitido, espera = self.limitador.permitir(f"{regra.nome}|{ip}", regra.limite, regra.janela_segundos)
            if not permitido:
                scope.setdefault("state", {})["codigo_erro"] = f"muitas_requisicoes:{regra.nome}"
                resposta = _erro(429, "muitas_requisicoes", "Muitas requisições. Aguarde um pouco e tente de novo.",
                                 {"Retry-After": str(espera)})
                return await resposta(scope, receive, send)
        await self.app(scope, receive, send)


# ---------------------------------------------------------------- limite de tamanho do corpo
class CorpoGrandeDemais(HTTPException):
    """Lançada ao passar do limite lendo o corpo. É HTTPException para o FastAPI não a trocar por 400."""

    def __init__(self):
        super().__init__(status_code=413, detail="Requisição grande demais.")


class LimiteDeCorpo:
    """Barra corpos acima do limite, INCLUSIVE os enviados em partes (Transfer-Encoding: chunked),
    que não trazem Content-Length e passavam pela conferência antiga sem limite nenhum."""

    def __init__(self, app, max_bytes: int):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        recusa = _erro(413, "requisicao_grande", "Requisição grande demais.")
        tamanho = dict(scope["headers"]).get(b"content-length", b"")
        if tamanho.isdigit() and int(tamanho) > self.max_bytes:
            return await recusa(scope, receive, send)  # recusa sem ler um byte do corpo

        lidos, excedeu, respondeu = 0, False, False

        async def receber():
            nonlocal lidos, excedeu
            mensagem = await receive()
            if mensagem["type"] == "http.request":
                lidos += len(mensagem.get("body", b""))
                if lidos > self.max_bytes:
                    excedeu = True
                    raise CorpoGrandeDemais()
            return mensagem

        async def enviar(mensagem):
            nonlocal respondeu
            if excedeu:  # troca qualquer resposta de erro intermediária pela nossa 413
                if not respondeu:
                    respondeu = True
                    await recusa(scope, receive, send)
                return
            respondeu = respondeu or mensagem["type"] == "http.response.start"
            await send(mensagem)

        try:
            await self.app(scope, receber, enviar)
        except CorpoGrandeDemais:
            if not respondeu:
                respondeu = True
                await recusa(scope, receive, send)


# ---------------------------------------------------------------- origem (CSRF)
class ConferirOrigem:
    """Defesa extra contra CSRF: pedidos que alteram dados só valem se vierem do nosso front-end."""

    def __init__(self, app, origens_permitidas: list[str]):
        self.app, self.origens = app, set(origens_permitidas)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] not in METODOS_SEGUROS:
            origem = dict(scope["headers"]).get(b"origin")
            if origem is not None and origem.decode("latin-1") not in self.origens:
                return await _erro(403, "origem_invalida", "Origem não permitida.")(scope, receive, send)
        await self.app(scope, receive, send)


# ---------------------------------------------------------------- cabeçalhos de segurança
class CabecalhosDeSeguranca:
    PRIVADOS = ("/auth", "/usuarios")  # respostas com dados da conta nunca ficam em cache

    def __init__(self, app, hsts: bool = False):
        self.app, self.hsts = app, hsts

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def enviar(mensagem):
            if mensagem["type"] == "http.response.start":
                h = MutableHeaders(scope=mensagem)
                h["X-Content-Type-Options"] = "nosniff"  # o navegador não "adivinha" o tipo do arquivo
                h["X-Frame-Options"] = "DENY"  # ninguém embute a API em outra página
                h["Referrer-Policy"] = "no-referrer"
                h["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
                if self.hsts:  # só com HTTPS: obriga o navegador a nunca mais usar http://
                    h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
                if scope["path"].startswith(self.PRIVADOS):
                    h["Cache-Control"] = "no-store"
            await send(mensagem)

        await self.app(scope, receive, enviar)


def resposta_de_validacao(erro) -> JSONResponse:
    """Erro de formato (tipo errado, número fora da faixa, texto longo demais) no padrão da API.

    Não devolve o valor enviado (o padrão do FastAPI ecoa a entrada, o que vaza dados e
    infla a resposta quando o atacante manda textos enormes)."""
    campos = sorted({".".join(str(p) for p in e.get("loc", ())[1:]) or "corpo" for e in erro.errors()})
    return JSONResponse(status_code=422, content={
        "codigo": "requisicao_invalida", "detalhe": "Dados inválidos em: " + ", ".join(campos), "campos": campos})

