import pytest

from app.dominio.entidades import Console, FaixaEtaria, Genero
from app.dominio.erros import DadosInvalidos
from app.dominio.fichas import (ano_aceito, escolher_consoles, escolher_faixa, escolher_genero, limpar_historia,
                                limpar_nome, validar_busca_ficha)

GENEROS = [Genero(1, "Ação"), Genero(2, "Aventura"), Genero(3, "RPG"), Genero(6, "Luta"), Genero(12, "Tiro")]
CONSOLES = [Console(1, "PC"), Console(4, "Super Nintendo"), Console(5, "Mega Drive"), Console(7, "PlayStation"),
            Console(15, "Xbox Series"), Console(19, "Game Boy")]
FAIXAS = [FaixaEtaria(1, "Livre"), FaixaEtaria(2, "10 anos"), FaixaEtaria(3, "12 anos"), FaixaEtaria(4, "14 anos"),
          FaixaEtaria(5, "16 anos"), FaixaEtaria(6, "18 anos")]


def test_genero_especifico_ganha_de_acao_e_aventura():
    assert escolher_genero(["Action", "Adventure", "Fighting"], GENEROS) == 6
    assert escolher_genero(["Role-Playing Games (RPG)", "Action"], GENEROS) == 3


def test_genero_generico_quando_e_o_unico_e_nenhum_quando_nao_ha_correspondencia():
    assert escolher_genero(["Action", "Indie"], GENEROS) == 1
    assert escolher_genero(["Indie", "Casual"], GENEROS) is None
    assert escolher_genero([], GENEROS) is None


def test_genero_com_mesmo_nome_casa_sem_acento_e_sem_maiusculas():
    assert escolher_genero(["rpg"], GENEROS) == 3
    assert escolher_genero(["acao"], GENEROS) == 1


def test_plataformas_viram_consoles_da_jogoteca_sem_repetir():
    nomes = ["PC", "Windows", "macOS", "SNES", "Genesis", "PlayStation", "Xbox Series S/X", "Game Boy Advance", "Jaguar"]
    assert escolher_consoles(nomes, CONSOLES) == [1, 4, 5, 7, 15, 19]
    assert escolher_consoles([], CONSOLES) == []


def test_faixa_e_a_menor_que_cobre_a_idade():
    assert escolher_faixa(0, FAIXAS) == 1
    assert escolher_faixa(13, FAIXAS) == 4  # ESRB Teen (13+) -> 14 anos, nunca abaixo
    assert escolher_faixa(18, FAIXAS) == 6
    assert escolher_faixa(21, FAIXAS) == 6  # acima de tudo: a maior que existe
    assert escolher_faixa(None, FAIXAS) is None  # sem informação não chuta "Livre"


def test_historia_sem_html_e_dentro_do_limite():
    assert limpar_historia("<p>Um &quot;clássico&quot;</p>\n\n<br>  de   1995 ") == 'Um "clássico"\nde 1995'
    longa = limpar_historia("a" * 6000)
    assert len(longa) == 5000 and longa.endswith("…")
    assert limpar_historia("") is None and limpar_historia("<br>") is None


def test_nome_sem_marcas_registradas():
    assert limpar_nome("CHRONO TRIGGER®") == "CHRONO TRIGGER"
    assert limpar_nome("Street Fighter™  6") == "Street Fighter 6"
    assert len(limpar_nome("x" * 300)) == 120


def test_ano_fora_da_faixa_do_cadastro_fica_vazio():
    assert ano_aceito(1995) == 1995
    assert ano_aceito(1900) is None and ano_aceito(9999) is None and ano_aceito(None) is None


def test_busca_precisa_de_duas_letras_e_no_maximo_cem():
    assert validar_busca_ficha("  Chrono Trigger ") == "Chrono Trigger"
    with pytest.raises(DadosInvalidos) as erro:
        validar_busca_ficha(" a ")
    assert erro.value.codigo == "ficha_busca_curta"
    with pytest.raises(DadosInvalidos) as erro:
        validar_busca_ficha("x" * 101)
    assert erro.value.codigo == "busca_longa"
