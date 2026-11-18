"""Limitadores em memória: contra força bruta no login e contra excesso de requisições (spam / DoS).

Ficam na memória de UM processo: servem para uma instância só. Com várias instâncias da API,
troque por adaptadores com Redis (as portas são as mesmas: `LimitadorTentativas` e `LimitadorTaxa`).

Os dois têm memória limitada (`max_chaves`): um atacante que troca de IP ou de e-mail a cada pedido
não consegue encher a RAM do servidor.
"""
import math
import threading
import time
from collections import deque

MAX_CHAVES_PADRAO = 50_000


class LimitadorEmMemoria:
    """Bloqueia uma chave (ex.: IP + e-mail) após várias falhas seguidas, por um tempo."""

    def __init__(self, max_falhas: int = 5, janela_segundos: int = 900, relogio=time.monotonic,
                 max_chaves: int = MAX_CHAVES_PADRAO):
        self.max_falhas = max_falhas
        self.janela = janela_segundos
        self.relogio = relogio
        self.max_chaves = max_chaves
        self._falhas: dict[str, deque] = {}
        self._trava = threading.Lock()

    def _podar(self, fila: deque) -> deque:
        limite = self.relogio() - self.janela
        while fila and fila[0] <= limite:
            fila.popleft()
        return fila

    def _abrir_espaco(self) -> None:
        """Remove chaves vencidas; se ainda faltar espaço, descarta as mais antigas."""
        for chave in [c for c, f in self._falhas.items() if not self._podar(f)]:
            del self._falhas[chave]
        while len(self._falhas) >= self.max_chaves:
            del self._falhas[next(iter(self._falhas))]

    def bloqueado(self, chave: str) -> bool:
        with self._trava:
            fila = self._falhas.get(chave)  # só consultar NÃO cria entrada (evita encher a memória)
            if fila is None:
                return False
            if not self._podar(fila):
                del self._falhas[chave]
                return False
            return len(fila) >= self.max_falhas

    def registrar_falha(self, chave: str) -> None:
        with self._trava:
            fila = self._falhas.get(chave)
            if fila is None:
                if len(self._falhas) >= self.max_chaves:
                    self._abrir_espaco()
                fila = self._falhas[chave] = deque()
            self._podar(fila).append(self.relogio())

    def limpar(self, chave: str) -> None:
        with self._trava:
            self._falhas.pop(chave, None)


class LimitadorDeTaxa:
    """Conta requisições por chave numa janela deslizante (algoritmo "sliding window counter").

    Guarda só 3 números por chave (início da janela, contagem atual, contagem anterior): memória
    constante, mesmo com milhares de pedidos por segundo. A janela anterior pesa proporcionalmente
    ao tempo que ainda se sobrepõe à atual, o que evita a rajada dupla na virada da janela fixa.
    """

    def __init__(self, relogio=time.monotonic, max_chaves: int = MAX_CHAVES_PADRAO):
        self.relogio = relogio
        self.max_chaves = max_chaves
        self._contas: dict[str, list] = {}
        self._trava = threading.Lock()

    def _abrir_espaco(self, agora: float) -> None:
        vencidas = [c for c, (inicio, _, _, janela) in self._contas.items() if agora - inicio >= 2 * janela]
        for chave in vencidas:
            del self._contas[chave]
        while len(self._contas) >= self.max_chaves:
            del self._contas[next(iter(self._contas))]

    def permitir(self, chave: str, limite: int, janela_segundos: int) -> tuple[bool, int]:
        """Registra um pedido. Devolve (permitido, segundos até poder tentar de novo)."""
        with self._trava:
            agora = self.relogio()
            inicio_atual = agora - (agora % janela_segundos)
            conta = self._contas.get(chave)
            if conta is None:
                if len(self._contas) >= self.max_chaves:
                    self._abrir_espaco(agora)
                conta = self._contas[chave] = [inicio_atual, 0, 0, janela_segundos]
            inicio, atual, anterior, _ = conta
            if inicio_atual != inicio:  # a janela virou
                anterior = atual if inicio_atual - inicio == janela_segundos else 0
                inicio, atual = inicio_atual, 0
            peso_anterior = 1 - (agora - inicio) / janela_segundos
            estimado = anterior * peso_anterior + atual
            if estimado >= limite:
                conta[:3] = [inicio, atual, anterior]
                return False, max(1, math.ceil((inicio + janela_segundos) - agora))  # até a janela virar
            conta[:3] = [inicio, atual + 1, anterior]
            return True, 0
