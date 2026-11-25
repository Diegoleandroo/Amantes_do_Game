"""Testes das proteções contra injeção de SQL, excesso de requisições (spam / DoS) e corpos gigantes."""
import pytest
from fastapi.testclient import TestClient

from app.adaptadores.limitador import LimitadorDeTaxa, LimitadorEmMemoria
from app.config import Config
from app.main import criar_app
from tests.rotas.test_api import cadastrar_e_logar, dados_jogo


def _cliente(tmp_path, **limites):
    cfg = Config()
    cfg.database_url = f"sqlite:///{tmp_path / 'teste.db'}"
    cfg.pasta_capas = str(tmp_path / "capas")
    cfg.pasta_fotos = str(tmp_path / "fotos")
    for nome, valor in limites.items():
        setattr(cfg, nome, valor)
    return TestClient(criar_app(cfg), raise_server_exceptions=False)


# ---------------------------------------------------------------- injeção de SQL
@pytest.mark.parametrize("ataque", [
    "' OR 1=1 --", "'; DROP TABLE jogos; --", "\" OR \"\"=\"", "x' UNION SELECT senha_hash FROM usuarios --",
])
def test_busca_trata_injecao_de_sql_como_texto(cliente, ataque):
    cadastrar_e_logar(cliente)
    assert cliente.post("/jogos", data=dados_jogo()).status_code == 201
    r = cliente.get("/jogos", params={"texto": ataque})
    assert r.status_code == 200 and r.json() == []
    assert len(cliente.get("/jogos").json()) == 1  # tabela intacta


def test_curingas_do_like_sao_literais(cliente):
    cadastrar_e_logar(cliente)
    for nome in ("Zelda", "Mario", "100% Orange"):
        cliente.post("/jogos", data=dados_jogo(nome=nome))
    assert [j["nome"] for j in cliente.get("/jogos", params={"texto": "%"}).json()] == ["100% Orange"]
    assert cliente.get("/jogos", params={"texto": "M_rio"}).json() == []  # "_" não é "qualquer letra"
    assert [j["nome"] for j in cliente.get("/jogos", params={"texto": "zel"}).json()] == ["Zelda"]


def test_busca_longa_demais_e_recusada(cliente):
    cadastrar_e_logar(cliente)
    r = cliente.get("/jogos", params={"texto": "%_" * 60})
    assert r.status_code == 422 and r.json()["codigo"] == "busca_longa"
    assert cliente.get("/jogos", params={"texto": "a" * 5000}).status_code == 422


@pytest.mark.parametrize("caminho", [
    "/jogos/99999999999999999999999", "/jogos/0", "/jogos/-1",
    "/jogos?ano=99999999999999999999999", "/jogos?genero_id=99999999999999999999",
])
def test_numeros_fora_da_faixa_nao_viram_erro_500(tmp_path, caminho):
    c = _cliente(tmp_path)
    cadastrar_e_logar(c)
    r = c.get(caminho)
    assert r.status_code == 422 and r.json()["codigo"] == "requisicao_invalida"
    assert "99999" not in r.text  # não ecoa a entrada do atacante


def test_lista_enorme_de_consoles_e_recusada(cliente):
    cadastrar_e_logar(cliente)
    r = cliente.post("/jogos", data=dados_jogo(console_ids=[str(i) for i in range(1, 500)]))
    assert r.status_code == 422


def test_ano_invalido_continua_com_mensagem_do_dominio(cliente):
    cadastrar_e_logar(cliente)
    r = cliente.post("/jogos", data=dados_jogo(ano="1200"))
    assert r.status_code == 422 and r.json()["codigo"] == "jogo_ano"


# ---------------------------------------------------------------- spam / DoS de requisições
def test_excesso_de_requisicoes_recebe_429_com_retry_after(tmp_path):
    c = _cliente(tmp_path, limite_geral_por_minuto=20)
    # Relógio parado no meio de uma janela de 60 s. Com o relógio real, se os 25 pedidos atravessassem
    # a virada do minuto, a janela deslizante deixaria passar 1 a mais (21) e o teste falhava às vezes.
    c.app.state.limitador_taxa.relogio = lambda: 1_000_030.0
    respostas = [c.get("/referencias") for _ in range(25)]
    assert [r.status_code for r in respostas].count(200) == 20
    bloqueada = respostas[-1]
    assert bloqueada.status_code == 429 and bloqueada.json()["codigo"] == "muitas_requisicoes"
    assert 1 <= int(bloqueada.headers["retry-after"]) <= 60
    assert bloqueada.headers["x-content-type-options"] == "nosniff"  # cabeçalhos valem até no 429


def test_healthcheck_nunca_e_limitado(tmp_path):
    c = _cliente(tmp_path, limite_geral_por_minuto=2)
    assert all(c.get("/saude").status_code == 200 for _ in range(10))


def test_spam_de_cadastro_e_barrado(tmp_path):
    c = _cliente(tmp_path, limite_cadastro_por_hora=3)
    codigos = [c.post("/usuarios", json={"nome": "Spam", "email": f"s{i}@x.com", "senha": "senha-forte"}).status_code
               for i in range(6)]
    assert codigos == [201, 201, 201, 429, 429, 429]


def test_spam_de_login_e_barrado_mesmo_com_emails_diferentes(tmp_path):
    c = _cliente(tmp_path, limite_login_por_minuto=5, falhas_login_por_ip=1000)
    codigos = [c.post("/auth/login", json={"email": f"u{i}@x.com", "senha": "x"}).status_code for i in range(8)]
    assert codigos[:5] == [401] * 5 and codigos[5:] == [429] * 3


def test_pulverizacao_de_senhas_bloqueia_o_ip(tmp_path):
    """Uma senha comum testada em muitas contas: cada conta tem poucas falhas, mas o IP soma todas."""
    c = _cliente(tmp_path, falhas_login_por_ip=4, limite_login_por_minuto=0)
    cadastrar_e_logar(c, email="vitima@mail.com")
    for i in range(4):
        assert c.post("/auth/login", json={"email": f"conta{i}@mail.com", "senha": "123456"}).status_code == 401
    r = c.post("/auth/login", json={"email": "vitima@mail.com", "senha": "senha-forte"})
    assert r.status_code == 429 and r.json()["codigo"] == "muitas_tentativas"


def test_escritas_tem_limite_proprio_mais_baixo(tmp_path):
    c = _cliente(tmp_path, limite_escrita_por_minuto=4)
    cadastrar_e_logar(c)  # 2 escritas
    codigos = [c.post("/jogos", data=dados_jogo(nome=f"Jogo {i}")).status_code for i in range(4)]
    assert codigos == [201, 201, 429, 429]
    assert c.get("/jogos").status_code == 200  # leitura segue liberada


def test_limite_zero_desliga_a_regra(tmp_path):
    c = _cliente(tmp_path, limite_geral_por_minuto=0)
    assert all(c.get("/referencias").status_code == 200 for _ in range(50))


# ---------------------------------------------------------------- corpos gigantes
def test_corpo_em_partes_sem_content_length_tambem_e_barrado(tmp_path):
    c = _cliente(tmp_path)

    def corpo():
        yield b'{"email": "a@b.com", "senha": "'
        for _ in range(40):
            yield b"x" * 100_000  # 4 MB em pedaços (Transfer-Encoding: chunked)
        yield b'"}'

    r = c.post("/auth/login", content=corpo(), headers={"content-type": "application/json"})
    assert r.status_code == 413 and r.json()["codigo"] == "requisicao_grande"


def test_senha_gigante_e_recusada_antes_do_hash(cliente):
    r = cliente.post("/auth/login", json={"email": "a@b.com", "senha": "x" * 100_000})
    assert r.status_code == 422 and r.json()["codigo"] == "requisicao_invalida"


# ---------------------------------------------------------------- adaptadores
def test_limitador_de_taxa_janela_deslizante():
    agora = [1200.0]  # início exato de uma janela de 60 s
    lim = LimitadorDeTaxa(relogio=lambda: agora[0])
    assert all(lim.permitir("ip", 3, 60)[0] for _ in range(3))
    permitido, espera = lim.permitir("ip", 3, 60)
    assert not permitido and 1 <= espera <= 60
    agora[0] += 60  # janela nova, mas a anterior ainda pesa ~100%: sem rajada dupla na virada
    assert not lim.permitir("ip", 3, 60)[0]
    agora[0] += 120  # passou tudo
    assert lim.permitir("ip", 3, 60)[0]
    assert lim.permitir("outro-ip", 3, 60)[0]  # chaves independentes


def test_limitadores_tem_memoria_limitada():
    taxa = LimitadorDeTaxa(max_chaves=100)
    for i in range(10_000):
        taxa.permitir(f"ip{i}", 10, 60)
    assert len(taxa._contas) <= 100

    falhas = LimitadorEmMemoria(max_chaves=100)
    for i in range(10_000):
        falhas.bloqueado(f"1.2.3.4|u{i}")  # só consultar não guarda nada
        falhas.registrar_falha(f"1.2.3.4|u{i}")
    assert len(falhas._falhas) <= 100


def test_upload_de_foto_tem_limite_proprio(tmp_path):
    """O limite vem antes do login: nem um anônimo consegue martelar a rota de upload."""
    c = _cliente(tmp_path, limite_upload_foto_por_hora=2)
    codigos = [c.put("/usuarios/eu/foto", files={"foto": ("f.png", b"x", "image/png")}).status_code for _ in range(4)]
    assert codigos[2:] == [429, 429] and 429 not in codigos[:2]
