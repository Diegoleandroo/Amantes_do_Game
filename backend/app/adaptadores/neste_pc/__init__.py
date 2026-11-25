"""Adaptadores que agem no PC onde a API está rodando: abrir jogos e mostrar a janela "Procurar...".

Só fazem sentido quando a API roda no MESMO computador do jogador (uso local). As rotas só os chamam
para pedidos vindos do próprio PC (127.0.0.1); veja app/rotas/jogar.py.
"""
import base64
import os
import subprocess
import sys
import threading
from pathlib import Path

from app.dominio.erros import Conflito, DadosInvalidos

WINDOWS = sys.platform == "win32"
ERRO_PRECISA_ADMIN = 740  # ERROR_ELEVATION_REQUIRED: o .exe pede "Executar como administrador"
ERRO_USUARIO_CANCELOU = 1223  # ERROR_CANCELLED: o usuário disse "Não" no aviso do UAC


class ArquivosLocais:
    def existe(self, caminho: str) -> bool:
        return Path(caminho).is_file()


class LancadorLocal:
    """Abre programas sem shell: o comando é uma lista, então nada no caminho vira outro comando."""

    def abrir(self, comando: list[str], pasta: str | None = None) -> None:
        opcoes = {}
        if WINDOWS:  # o jogo segue aberto mesmo se a API for desligada
            opcoes["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            opcoes["start_new_session"] = True
        try:
            subprocess.Popen(comando, cwd=pasta, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, close_fds=True, **opcoes)
        except OSError as erro:
            if WINDOWS and getattr(erro, "winerror", None) == ERRO_PRECISA_ADMIN:
                return self._abrir_como_admin(comando, pasta)
            raise DadosInvalidos("falha_ao_abrir", f"Não consegui abrir o programa: {erro.strerror or erro}") from erro

    @staticmethod
    def _abrir_como_admin(comando: list[str], pasta: str | None) -> None:
        """Jogos que exigem administrador: o Windows mostra o aviso de permissão (UAC) e o usuário decide.
        Continua sem shell: o ShellExecute recebe o programa e os argumentos já escapados (list2cmdline)."""
        try:
            os.startfile(comando[0], "runas", subprocess.list2cmdline(comando[1:]), pasta)  # noqa: S606
        except OSError as erro:
            if getattr(erro, "winerror", None) == ERRO_USUARIO_CANCELOU:
                raise DadosInvalidos("admin_recusado", "O jogo precisa de permissão de administrador e ela foi negada.") from erro
            raise DadosInvalidos("falha_ao_abrir", f"Não consegui abrir o programa: {erro.strerror or erro}") from erro

    def abrir_atalho(self, caminho: str) -> None:
        """Atalhos (.lnk/.url) são abertos pelo Windows, como um duplo clique."""
        if not WINDOWS:
            raise DadosInvalidos("falha_ao_abrir", "Atalhos só abrem no Windows.")
        try:
            os.startfile(caminho)  # noqa: S606 — caminho já validado (extensão e existência)
        except OSError as erro:
            raise DadosInvalidos("falha_ao_abrir", f"Não consegui abrir o atalho: {erro.strerror or erro}") from erro


# Janela "Abrir arquivo" do próprio Windows, via PowerShell. O script é FIXO: título e filtro vêm
# só das constantes abaixo (nunca do que o usuário digita), e vai codificado (-EncodedCommand).
_SCRIPT = r"""
Add-Type -AssemblyName System.Windows.Forms
$dono = New-Object System.Windows.Forms.Form -Property @{ TopMost = $true; ShowInTaskbar = $false }
$janela = New-Object System.Windows.Forms.OpenFileDialog
$janela.Title = '__TITULO__'
$janela.Filter = '__FILTRO__'
$janela.Multiselect = $false
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
if ($janela.ShowDialog($dono) -eq [System.Windows.Forms.DialogResult]::OK) { [Console]::Out.Write($janela.FileName) }
$dono.Dispose()
"""


class EscolhedorWindows:
    TEMPO_MAXIMO = 300  # segundos com a janela aberta

    def __init__(self):
        # Uma janela por vez: cliques repetidos não empilham janelas nem prendem vários trabalhadores da API.
        self._uma_por_vez = threading.Lock()

    def disponivel(self) -> bool:
        return WINDOWS

    def escolher(self, titulo: str, filtro: str) -> str | None:
        if not WINDOWS:
            raise DadosInvalidos("escolher_indisponivel", "A janela de procurar arquivo só existe no Windows.")
        if not self._uma_por_vez.acquire(blocking=False):
            raise Conflito("janela_ja_aberta", "A janela de procurar arquivo já está aberta no seu PC.")
        try:
            return self._mostrar(titulo, filtro)
        finally:
            self._uma_por_vez.release()

    def _mostrar(self, titulo: str, filtro: str) -> str | None:
        script = _SCRIPT.replace("__TITULO__", titulo.replace("'", "''")).replace("__FILTRO__", filtro.replace("'", "''"))
        codificado = base64.b64encode(script.encode("utf-16-le")).decode()
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-EncodedCommand", codificado],
                               capture_output=True, timeout=self.TEMPO_MAXIMO, creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired):
            return None
        caminho = r.stdout.decode("utf-8", errors="replace").strip().lstrip("﻿")
        return caminho or None
