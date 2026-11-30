# 🎮 JogoTeca

Catálogo web de jogos clássicos: cadastre os jogos que marcaram época, avalie, acompanhe os próximos lançamentos do mercado e abra os jogos direto do PC, inclusive ISOs de console por emulador (como GTA San Andreas no PCSX2).

Back-end em **Python + FastAPI** e front-end em **React + TypeScript**, organizados com **Arquitetura Limpa** (portas e adaptadores).

## Funcionalidades

- **Contas:** cadastro, login, logout, idioma (PT/EN) e foto de perfil.
- **Catálogo:** cadastrar, editar, excluir (exclusão marcada), restaurar, buscar e filtrar jogos, com capa.
- **Ficha automática:** o botão "Preencher pela internet" busca ano, gênero, consoles, história e capa na Steam ou no RAWG.
- **Avaliações:** nota de 1 a 5 com comentário, uma por usuário em cada jogo.
- **Lançamentos:** próximos jogos do mercado (IGDB, RAWG ou Steam), atualizados sozinhos a cada 24 h.
- **Jogar pelo PC:** cadastre emuladores (11 modelos prontos), ligue cada jogo ao seu `.exe`, atalho ou ISO/ROM (54 extensões) e abra com um clique em **JOGAR**.
- **Segurança:** limites contra spam e força bruta, cookie `HttpOnly`, proteção contra injeção de SQL e de comandos, auditoria em log.

## Tecnologias

| Parte | Tecnologia |
| --- | --- |
| Back-end | Python 3.13, FastAPI 0.164, Uvicorn, SQLAlchemy 2.1, Alembic |
| Login | JWT (PyJWT) em cookie `HttpOnly`, senha com hash scrypt |
| Banco | SQLite (local) · MySQL/MariaDB (Docker e produção) |
| Front-end | React 19, TypeScript 7, Vite 8, React Router 7 |
| Integrações | Steam, RAWG e IGDB via httpx |
| Testes | pytest (175 testes) |
| Infra | Docker Compose, nginx, GitHub Actions |

## Arquitetura

As dependências só apontam para dentro: domínio e casos de uso não conhecem FastAPI, SQL nem HTTP.

```
backend/app/
├─ dominio/        entidades e regras de negócio puras
├─ casos_de_uso/   o que o sistema faz (CadastrarJogo, FazerLogin, JogarJogo...)
├─ portas/         contratos (Protocol) que o núcleo exige do mundo de fora
├─ adaptadores/    SQLAlchemy, JWT, scrypt, Steam/RAWG/IGDB, lançador do PC
└─ rotas/          HTTP com FastAPI e montagem das dependências
```

Diagramas (UML, C4 e ER) em [`docs/diagramas/`](docs/diagramas/).

## Como rodar

### Modo local (Windows)

Precisa de **Python 3.11+** e **Node.js LTS**.

1. Copie `.env.example` para `.env`.
2. Dê dois cliques em `iniciar.bat`. Na primeira vez ele cria o ambiente Python e instala o front.
3. Acesse:
   - Site: http://localhost:5173
   - API e documentação interativa: http://localhost:8000/docs

O "Jogar pelo PC" só funciona neste modo, acessando por `localhost` no próprio computador.

### Modo Docker

Precisa do **Docker Desktop**.

```bash
cp .env.example .env      # preencha as senhas e o JWT_SEGREDO
docker compose up -d --build
docker compose ps
```

Site em http://localhost:5173 (nginx) e API em http://localhost:8000. Backup com `fazer_backup.bat` e `restaurar_backup.bat`.

> ⚠️ Nunca use `docker compose down -v`: o `-v` apaga o banco e as capas.

## Variáveis de ambiente principais

| Variável | Padrão | Para quê |
| --- | --- | --- |
| `AMBIENTE` | `desenvolvimento` | `producao` ativa as travas de segurança |
| `DATABASE_URL` | `sqlite:///./jogoteca.db` | Endereço do banco |
| `JWT_SEGREDO` | valor de desenvolvimento | Segredo do login (32+ caracteres) |
| `JWT_MINUTOS` | `60` | Duração do login |
| `COOKIE_SEGURO` | `false` | `true` com HTTPS |
| `RAWG_API_KEY` | vazio | Ficha automática e lançamentos pelo RAWG |
| `TWITCH_CLIENT_ID` / `TWITCH_CLIENT_SECRET` | vazio | Lançamentos pelo IGDB |
| `ATUALIZAR_LANCAMENTOS_HORAS` | `24` | Intervalo da atualização automática |

O arquivo `.env` nunca vai para o GitHub.

## Testes

```bash
cd backend
.venv\Scripts\python.exe -m pytest
```

175 testes: domínio e casos de uso com adaptadores falsos (sem banco e sem rede), e a API de ponta a ponta com banco temporário. O CI (`.github/workflows/ci.yml`) roda os testes e as auditorias `pip-audit` e `npm audit` a cada push.

## Documentação

- [`docs/OPERACAO.md`](docs/OPERACAO.md): como rodar, atualizar, fazer backup e ver logs.
- [`docs/seguranca.md`](docs/seguranca.md): modelo de ameaças e onde cada defesa está no código.
- [`docs/diagramas/`](docs/diagramas/): 13 diagramas em `.drawio`, `.png` e `.svg`.

## Uso de IA no desenvolvimento

O projeto foi desenvolvido com o **Claude** (Anthropic) como par de programação. A IA propôs a arquitetura e escreveu e revisou código, testes, diagramas e documentação. O desenvolvedor definiu as regras de negócio, testou no PC real (por exemplo, GTA San Andreas abrindo no PCSX2 pelo botão JOGAR) e aprovou cada entrega antes do commit.

## Autor

**Diego Leandro** · [github.com/Diegoleandroo](https://github.com/Diegoleandroo)
