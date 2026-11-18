def test_saude_responde_ok(cliente):
    resposta = cliente.get("/saude")
    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}


def test_front_end_local_pode_chamar_a_api(cliente):
    resposta = cliente.get("/saude", headers={"Origin": "http://localhost:5173"})
    assert resposta.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_documentacao_da_api_e_gerada(cliente):
    """/docs depende do /openapi.json; um parâmetro mal declarado já o derrubou (erro 500)."""
    r = cliente.get("/openapi.json")
    assert r.status_code == 200 and "/jogos/{jogo_id}/jogar" in r.json()["paths"]
