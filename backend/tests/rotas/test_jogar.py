"""Jogar pelo PC: regras, travas de segurança e o fluxo completo pela API (com lançador falso)."""
import pytest
from fastapi.testclient import TestClient

from app.dominio import jogar as regras
from app.dominio.erros import DadosInvalidos
from tests.rotas.test_api import cadastrar_e_logar, dados_jogo

JOGO_EXE = r"C:\Jogos\Fifa 18\fifa18.exe"
ATALHO = r"C:\Users\eu\Desktop\Hades.url"
EMULADOR = r"C:\Emuladores\Dolphin\Dolphin.exe"
ROM = r"D:\ISOs\Zelda Wind Waker.rvz"


class LancadorFalso:
    def __init__(self):
        self.abertos = []

    def abrir(self, comando, pasta=None):
        self.abertos.append(("programa", comando, pasta))

    def abrir_atalho(self, caminho):
        self.abertos.append(("atalho", caminho, None))


class ArquivosFalsos:
    def __init__(self, *existentes):
        self.existentes = set(existentes)

    def existe(self, caminho):
        return caminho in self.existentes


class EscolhedorFalso:
    def __init__(self, resposta):
        self.resposta, self.pedidos = resposta, []

    def disponivel(self):
        return True

    def escolher(self, titulo, filtro):
        self.pedidos.append((titulo, filtro))
        return self.resposta


@pytest.fixture
def pc(cliente):
    """Cliente "no próprio PC": o TestClient se apresenta como host "testclient"."""
    estado = cliente.app.state
    estado.config.hosts_locais = ("testclient",)
    estado.lancador = LancadorFalso()
    estado.arquivos = ArquivosFalsos(JOGO_EXE, ATALHO, EMULADOR, ROM)
    estado.escolhedor = EscolhedorFalso(ROM)
    cadastrar_e_logar(cliente)
    jogo = cliente.post("/jogos", data=dados_jogo()).json()
    return cliente, jogo["id"]


# ---------------------------------------------------------------- regras puras
def test_comando_do_emulador_poe_a_rom_no_lugar_certo_sem_quebrar_espacos():
    assert regras.montar_comando_emulador(EMULADOR, "-b -e {rom}", ROM) == [EMULADOR, "-b", "-e", ROM]
    assert regras.montar_comando_emulador(EMULADOR, "", ROM) == [EMULADOR, ROM]  # sem {rom}: vai no fim
    assert regras.montar_comando_emulador(EMULADOR, '-L "C:\\Retro Arch\\cores\\snes.dll"', ROM) == [
        EMULADOR, "-L", "C:\\Retro Arch\\cores\\snes.dll", ROM]
    assert regras.montar_comando_emulador(EMULADOR, "--arquivo={rom}", ROM) == [EMULADOR, "--arquivo=" + ROM]


def test_caminho_malicioso_nunca_vira_outro_comando():
    rom = r'D:\ISOs\x" & calc.exe & ".iso'
    comando = regras.montar_comando_emulador(EMULADOR, "{rom}", rom)
    assert comando == [EMULADOR, rom]  # o "&" fica DENTRO de um argumento; não há shell para interpretá-lo


@pytest.mark.parametrize("caminho", [
    "fifa18.exe", r"Jogos\fifa.exe", r"C:\Jogos\virus.bat", r"C:\Jogos\script.ps1", "C:\\Jogos\\a\nb.exe", "",
    "/home/eu/jogo.exe", "https://site.com/jogo.exe"])
def test_caminhos_recusados(caminho):
    with pytest.raises(DadosInvalidos):
        regras.validar_caminho(caminho, regras.EXTENSOES_JOGO_PC, "x")


def test_caminhos_aceitos_inclusive_com_aspas_coladas():
    assert regras.validar_caminho(f'"{JOGO_EXE}"', regras.EXTENSOES_JOGO_PC, "x") == JOGO_EXE
    assert regras.validar_caminho(r"\\nas\jogos\x.iso", regras.EXTENSOES_ROM, "x") == r"\\nas\jogos\x.iso"


# ---------------------------------------------------------------- travas de segurança
def test_pedido_que_nao_vem_do_proprio_pc_e_recusado(cliente):
    cadastrar_e_logar(cliente)  # hosts_locais padrão: só 127.0.0.1 / ::1 (o TestClient é "testclient")
    assert cliente.get("/neste-pc/status").json() == {"jogar": False, "motivo": "somente_neste_pc", "procurar_arquivo": False}
    r = cliente.post("/jogos/1/jogar")
    assert r.status_code == 403 and r.json()["codigo"] == "somente_neste_pc"


def test_desligado_por_configuracao(pc):
    cliente, jogo_id = pc
    cliente.app.state.config.jogar_neste_pc = False
    r = cliente.post(f"/jogos/{jogo_id}/jogar")
    assert r.status_code == 403 and r.json()["codigo"] == "jogar_desligado"


def test_exige_login(pc):
    cliente, jogo_id = pc
    assert TestClient(cliente.app).post(f"/jogos/{jogo_id}/jogar").status_code == 401


def test_emulador_de_outro_usuario_nao_pode_ser_usado(pc):
    cliente, jogo_id = pc
    emu = cliente.post("/neste-pc/emuladores", json={"nome": "Dolphin", "caminho": EMULADOR}).json()
    outro = TestClient(cliente.app)
    cadastrar_e_logar(outro, email="outra@mail.com", nome="Outra")
    r = outro.put(f"/jogos/{jogo_id}/instalacao", json={"tipo": "emulador", "caminho": ROM, "emulador_id": emu["id"]})
    assert r.status_code == 422 and r.json()["codigo"] == "instalacao_emulador"
    assert outro.get("/neste-pc/emuladores").json() == []
    assert outro.delete(f"/neste-pc/emuladores/{emu['id']}").status_code == 404


# ---------------------------------------------------------------- fluxo completo
def test_jogo_de_pc_abre_o_executavel_na_pasta_dele(pc):
    cliente, jogo_id = pc
    assert cliente.post(f"/jogos/{jogo_id}/jogar").json()["codigo"] == "instalacao_nao_encontrada"
    r = cliente.put(f"/jogos/{jogo_id}/instalacao", json={"tipo": "pc", "caminho": JOGO_EXE})
    assert r.status_code == 200 and r.json() == {"tipo": "pc", "caminho": JOGO_EXE, "emulador": None}
    assert cliente.get("/neste-pc/instalados").json() == [jogo_id]
    assert cliente.post(f"/jogos/{jogo_id}/jogar").status_code == 202
    assert cliente.app.state.lancador.abertos == [("programa", [JOGO_EXE], r"C:\Jogos\Fifa 18")]


def test_atalho_e_aberto_pelo_windows(pc):
    cliente, jogo_id = pc
    cliente.put(f"/jogos/{jogo_id}/instalacao", json={"tipo": "pc", "caminho": ATALHO})
    cliente.post(f"/jogos/{jogo_id}/jogar")
    assert cliente.app.state.lancador.abertos == [("atalho", ATALHO, None)]


def test_iso_abre_no_emulador_com_os_argumentos(pc):
    cliente, jogo_id = pc
    emu = cliente.post("/neste-pc/emuladores", json={"nome": "Dolphin", "caminho": EMULADOR, "argumentos": "-b -e {rom}"})
    assert emu.status_code == 201
    r = cliente.put(f"/jogos/{jogo_id}/instalacao",
                    json={"tipo": "emulador", "caminho": ROM, "emulador_id": emu.json()["id"]})
    assert r.json()["emulador"] == {"id": emu.json()["id"], "nome": "Dolphin"}
    cliente.post(f"/jogos/{jogo_id}/jogar")
    assert cliente.app.state.lancador.abertos == [("programa", [EMULADOR, "-b", "-e", ROM], r"C:\Emuladores\Dolphin")]
    # emulador em uso não pode ser apagado; depois de desligar o jogo, pode
    assert cliente.delete(f"/neste-pc/emuladores/{emu.json()['id']}").json()["codigo"] == "emulador_em_uso"
    assert cliente.delete(f"/jogos/{jogo_id}/instalacao").status_code == 204
    assert cliente.delete(f"/neste-pc/emuladores/{emu.json()['id']}").status_code == 204


def test_arquivo_que_sumiu_do_pc_avisa_em_vez_de_abrir(pc):
    cliente, jogo_id = pc
    cliente.put(f"/jogos/{jogo_id}/instalacao", json={"tipo": "pc", "caminho": JOGO_EXE})
    cliente.app.state.arquivos.existentes.clear()  # o jogo foi desinstalado
    r = cliente.post(f"/jogos/{jogo_id}/jogar")
    assert r.status_code == 422 and r.json()["codigo"] == "arquivo_nao_encontrado"
    assert cliente.app.state.lancador.abertos == []
    r = cliente.put(f"/jogos/{jogo_id}/instalacao", json={"tipo": "pc", "caminho": r"C:\Nao\Existe.exe"})
    assert r.json()["codigo"] == "arquivo_nao_encontrado"


def test_janela_procurar_devolve_o_caminho(pc):
    cliente, _ = pc
    assert cliente.post("/neste-pc/escolher-arquivo", json={"tipo": "rom"}).json() == {"caminho": ROM}
    titulo, filtro = cliente.app.state.escolhedor.pedidos[0]
    assert "ISO" in titulo and "*.iso" in filtro
    assert cliente.post("/neste-pc/escolher-arquivo", json={"tipo": "qualquer"}).status_code == 422


# ---------------------------------------------------------------- revisão de 25/11: lacunas encontradas
def test_jogo_excluido_do_catalogo_nao_abre(pc):
    cliente, jogo_id = pc
    cliente.put(f"/jogos/{jogo_id}/instalacao", json={"tipo": "pc", "caminho": JOGO_EXE})
    cliente.delete(f"/jogos/{jogo_id}")
    r = cliente.post(f"/jogos/{jogo_id}/jogar")
    assert r.status_code == 404 and r.json()["codigo"] == "jogo_nao_encontrado"
    assert cliente.app.state.lancador.abertos == []


def test_abrir_jogo_fica_registrado_sem_o_caminho(pc, caplog):
    import logging
    cliente, jogo_id = pc
    cliente.put(f"/jogos/{jogo_id}/instalacao", json={"tipo": "pc", "caminho": JOGO_EXE})
    with caplog.at_level(logging.INFO, logger="jogoteca"):
        cliente.post(f"/jogos/{jogo_id}/jogar")
    registro = next(r for r in caplog.records if r.getMessage() == "jogo_aberto")
    assert registro.dados["jogo_id"] == jogo_id and registro.dados["tipo"] == "pc"
    assert "Fifa" not in str(registro.dados)  # o caminho (que pode ter o nome do usuário do Windows) fica de fora


def test_formatos_de_emulador_comuns_sao_aceitos():
    for rom in (r"D:\PS1\FF7.m3u", r"D:\DC\Sonic.gdi", r"D:\WiiU\game\code\jogo.rpx", r"D:\WiiU\Zelda.wua"):
        assert regras.validar_caminho(rom, regras.EXTENSOES_ROM, "x") == rom


# ---------------------------------------------------------------- adaptadores do Windows (sem abrir nada de verdade)
def test_jogo_que_pede_administrador_abre_pelo_aviso_do_uac(monkeypatch):
    import subprocess
    from app.adaptadores import neste_pc
    chamadas = []

    def popen_recusa(*a, **k):
        raise OSError(None, "A operação solicitada requer elevação", None, neste_pc.ERRO_PRECISA_ADMIN)

    monkeypatch.setattr(neste_pc, "WINDOWS", True)
    monkeypatch.setattr(subprocess, "Popen", popen_recusa)
    monkeypatch.setattr(neste_pc.os, "startfile", lambda *a: chamadas.append(a), raising=False)
    neste_pc.LancadorLocal().abrir([EMULADOR, "-b", ROM], r"C:\Emuladores\Dolphin")
    assert chamadas == [(EMULADOR, "runas", f'-b "{ROM}"', r"C:\Emuladores\Dolphin")]  # argumentos escapados, sem shell


def test_usuario_que_nega_o_uac_recebe_mensagem_clara(monkeypatch):
    import subprocess
    from app.adaptadores import neste_pc

    def popen_recusa(*a, **k):
        raise OSError(None, "elevação", None, neste_pc.ERRO_PRECISA_ADMIN)

    def uac_negado(*a):
        raise OSError(None, "cancelado", None, neste_pc.ERRO_USUARIO_CANCELOU)

    monkeypatch.setattr(neste_pc, "WINDOWS", True)
    monkeypatch.setattr(subprocess, "Popen", popen_recusa)
    monkeypatch.setattr(neste_pc.os, "startfile", uac_negado, raising=False)
    with pytest.raises(DadosInvalidos) as erro:
        neste_pc.LancadorLocal().abrir([JOGO_EXE])
    assert erro.value.codigo == "admin_recusado"


def test_so_uma_janela_procurar_por_vez(monkeypatch):
    from app.adaptadores import neste_pc
    from app.dominio.erros import Conflito
    monkeypatch.setattr(neste_pc, "WINDOWS", True)
    escolhedor = neste_pc.EscolhedorWindows()
    escolhedor._uma_por_vez.acquire()  # simula uma janela já aberta
    with pytest.raises(Conflito) as erro:
        escolhedor.escolher("t", "f")
    assert erro.value.codigo == "janela_ja_aberta"
    escolhedor._uma_por_vez.release()
    monkeypatch.setattr(escolhedor, "_mostrar", lambda t, f: ROM)
    assert escolhedor.escolher("t", "f") == ROM  # liberada, volta a funcionar
