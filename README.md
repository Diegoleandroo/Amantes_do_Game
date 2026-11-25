# JogoTeca

Nostalgia para quem ama games: cadastre os jogos que marcaram época (ano, gênero, consoles, história, capa),
avalie, e veja os próximos lançamentos do mercado.

## Como rodar (Windows)

Dê dois cliques em **`iniciar.bat`**. Ele prepara tudo na primeira vez, liga a API e o front-end e abre
`http://localhost:5173`. Precisa de **Python 3.11+** e **Node.js (LTS)** instalados.

### Ou manualmente (dois terminais)

```
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1          # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload       # API em http://localhost:8000  (documentação em /docs)
```
```
cd frontend
npm install
npm run dev                          # http://localhost:5173
```

## Testes

```
cd backend && pytest
```

## O que o sistema faz

Usuário: cadastrar, entrar, sair, escolher idioma (PT/EN).
Usuário logado: cadastrar, editar, excluir (marcada) e restaurar jogo; enviar capa; listar e filtrar; avaliar (nota 1–5 + comentário); ver lançamentos do mercado.
Qualquer usuário logado pode editar/excluir qualquer jogo; o sistema guarda quem cadastrou, alterou e excluiu.

## Estrutura

```
backend/app   dominio/ · casos_de_uso/ · portas/ · adaptadores/ · rotas/   (Arquitetura Limpa)
backend/tests testes do núcleo (sem banco) e da API
frontend/     React + TypeScript (Vite)
docs/         decisões e diagramas
```

| Pasta do back-end | Papel | Pode conhecer |
| --- | --- | --- |
| `dominio/` | Entidades e regras (Usuario, Jogo...) | só ele mesmo |
| `casos_de_uso/` | O que o sistema faz | dominio, portas |
| `portas/` | Contratos que o núcleo exige | dominio, casos_de_uso (formatos de leitura) |
| `adaptadores/` | Implementações: SQL, hash, JWT, pasta de capas, RAWG | portas, dominio |
| `rotas/` | Entrada HTTP (FastAPI) e ligação dos casos de uso aos adaptadores | tudo |

Regra de ouro: `dominio` e `casos_de_uso` nunca importam FastAPI, SQL nem arquivos.

## Segurança

Veja `docs/seguranca.md`: defesas implementadas, riscos aceitos e o que fazer na entrega.

## Configuração (variáveis de ambiente)

| Variável | Padrão | Para quê |
| --- | --- | --- |
| `AMBIENTE` | `desenvolvimento` | Use `producao` no servidor real: a API então se recusa a subir com configuração insegura |
| `DATABASE_URL` | `sqlite:///./jogoteca.db` | Banco. MySQL: `mysql+pymysql://usuario:senha@localhost:3306/jogoteca` (veja `docker-compose.yml`) |
| `JWT_SEGREDO` | valor de desenvolvimento | **Troque em produção** (mínimo 32 caracteres) |
| `JWT_MINUTOS` | `60` | Duração do login |
| `COOKIE_SEGURO` | `false` | `true` quando usar HTTPS |
| `ORIGENS_FRONT` | `http://localhost:5173,...` | Endereços do front liberados (CORS) |
| `PASTA_CAPAS` | `armazenamento/capas` | Onde as capas são guardadas |
| `TWITCH_CLIENT_ID` / `TWITCH_CLIENT_SECRET` | vazio | Opcional: usar o IGDB no lugar da Steam nos lançamentos |
| `RAWG_API_KEY` | vazio | Opcional: usar o RAWG no lugar da Steam (nos lançamentos, se não houver IGDB, e no preenchimento automático da ficha) |
| `LIMITE_FICHAS_POR_MINUTO` | `30` | Pedidos de preenchimento automático por IP por minuto (`0` desliga) |
| `ATUALIZAR_LANCAMENTOS_HORAS` | `24` | De quantas em quantas horas a API atualiza os lançamentos (`0` desliga) |
| `LIMITE_GERAL_POR_MINUTO` | `300` | Pedidos por IP por minuto, em qualquer rota (`0` desliga) |
| `LIMITE_ESCRITA_POR_MINUTO` | `60` | Pedidos que alteram dados (POST/PUT/DELETE) por IP por minuto |
| `LIMITE_LOGIN_POR_MINUTO` | `10` | Tentativas de login por IP por minuto, certas ou erradas |
| `LIMITE_CADASTRO_POR_HORA` | `10` | Contas novas por IP por hora |
| `FALHAS_LOGIN_POR_EMAIL` / `FALHAS_LOGIN_POR_IP` | `5` / `20` | Senhas erradas (em 15 min) que bloqueiam IP+e-mail / o IP inteiro |

## Lançamentos do mercado

A tela "Lançamentos" mostra os **20 jogos mais desejados da Steam que ainda não foram lançados** (lista de desejos), por data de lançamento. **Não precisa de chave nem de cadastro em lugar nenhum.**

- A API busca a lista sozinha ao ligar (se estiver vazia ou com mais de 24 h) e depois a cada 24 h. Para mudar: `ATUALIZAR_LANCAMENTOS_HORAS` (`0` desliga).
- Clicar em um jogo abre o **trailer** numa janela dentro da JogoTeca (o vídeo oficial da Steam). Se o navegador não conseguir tocar (ex.: Firefox) ou o jogo não tiver trailer, o clique abre a página do jogo na Steam, onde o trailer toca no topo.
- Para forçar uma atualização na hora: dois cliques em **`atualizar_lancamentos.bat`** (ou `python -m app.rotina_lancamentos` dentro de `backend`).
- Se a Steam estiver fora do ar, a lista anterior continua e a API tenta de novo depois.

Alternativas opcionais (precisam de chave): IGDB (`TWITCH_CLIENT_ID` e `TWITCH_CLIENT_SECRET`) ou RAWG (`RAWG_API_KEY`). Se alguma estiver definida, ela é usada no lugar da Steam.

## Preenchimento automático da ficha

No cadastro (e na edição) de um jogo, digite o nome e clique em **Preencher pela internet**. Aparece uma lista de jogos; ao escolher um, a JogoTeca preenche ano, gênero, consoles, faixa etária, história e capa. **Nada é salvo sozinho**: você confere, ajusta e clica em Salvar, como sempre.

- **Sem chave (padrão): Steam.** Funciona na hora, mas só conhece jogos de PC. Para clássicos relançados no PC, o ano é o do relançamento (ex.: Chrono Trigger aparece como 2018) e o console vem como PC.
- **Recomendado para jogos antigos: RAWG** (`RAWG_API_KEY`, cadastro gratuito em https://rawg.io/apidocs). Traz o ano original e consoles como Super Nintendo, Mega Drive e PlayStation. Com a chave definida, ele é usado no lugar da Steam.
- Gêneros, plataformas e classificação etária vêm em inglês e são traduzidos para os cadastrados na JogoTeca (`app/dominio/fichas.py`). O que não tiver correspondência fica para você escolher.
- A capa é baixada pela API, só dos servidores de imagem da Steam/RAWG, e passa pelas mesmas checagens do envio manual (até 2 MB, JPG/PNG/WEBP).
- Limite próprio: `LIMITE_FICHAS_POR_MINUTO` (30 por IP, por padrão), para não abusar das fontes externas.

Rotas: `GET /fichas?texto=` (busca), `GET /fichas/{id}` (ficha já traduzida para os ids da JogoTeca), `GET /fichas/{id}/capa` (imagem).

## Jogar pelo PC

A JogoTeca pode abrir os jogos do catálogo no seu computador: um jogo de PC (`.exe`, ou atalho `.lnk`/`.url`, como os da Steam) ou uma ISO/ROM num emulador instalado.

1. **Emuladores** (menu de cima): cadastre cada emulador. Escolha um modelo da lista (PCSX2, DuckStation, Dolphin, RPCS3, PPSSPP, RetroArch...) para preencher os argumentos; `{rom}` vira o caminho do jogo.
2. Na **ficha do jogo**, no painel *JOGAR.EXE*, diga onde ele está: escolha *Jogo de PC* ou *Emulador*, clique em **Procurar...** (abre a janela de arquivos do Windows) ou cole o caminho, e salve.
3. Clique em **JOGAR**. Na lista de jogos, os que já estão ligados ao PC ganham um botão ▶.

Funciona só quando a JogoTeca roda **no mesmo PC** (o `iniciar.bat`, acessando por `localhost`). Por segurança:
- a API só aceita esses pedidos vindos do próprio computador (`127.0.0.1`), com login;
- os programas são abertos sem shell (o caminho nunca vira comando) e só arquivos com extensão de jogo/emulador são aceitos;
- em produção (`AMBIENTE=producao`) e no Docker o recurso fica desligado (`JOGAR_NESTE_PC=false`).

## Página inicial
`/` é só uma tela de abertura (sem dados do sistema). Tudo o que o sistema mostra exige login. Quem já está logado vai direto para `/jogos`.

## Rodando com Docker
1. Instale o Docker Desktop e deixe-o aberto ("Engine running").
2. (Opcional) copie `.env.example` para `.env` e preencha.
3. Na pasta do projeto: `docker compose up --build`. Site em http://localhost:5173, API em http://localhost:8000/docs.
4. Lançamentos: a API busca sozinha na Steam; para forçar, `docker compose run --rm rotina`.
5. Parar: `docker compose down` (os dados ficam nos volumes; para apagar tudo: `docker compose down -v`).

## Banco de dados e migrações (Alembic)

A estrutura das tabelas tem histórico versionado em `backend/app/adaptadores/persistencia/migracoes/versions/`.
O sistema aplica as migrações sozinho ao iniciar (só o que falta, sem apagar dados). Bancos criados antes do Alembic são adotados automaticamente.

Quando mudar `modelos.py`, crie a migração correspondente (dentro de `backend/`):

```
alembic revision --autogenerate -m "o que mudou"
```

Revise o arquivo gerado, rode os testes (há um teste que falha se o modelo e as migrações divergirem) e faça o commit junto com a mudança do modelo.

## Backup e restauração

- `fazer_backup.bat` (duplo clique): salva o banco (`banco.sql`) e as capas em `backups\AAAA-MM-DD_HH-MM\`. O sistema precisa estar ligado.
- `restaurar_backup.bat`: lista os backups, pede o nome da pasta e a confirmação (`SIM`), faz um backup de segurança do estado atual e restaura.
- A pasta `backups/` não vai para o GitHub (contém dados de usuários). Copie-a também para outro lugar (pen drive, nuvem pessoal): backup só no mesmo computador não protege contra perda do computador.
- Teste a restauração de vez em quando: um backup nunca restaurado não é garantia.

## Logs e alertas

A API escreve um evento por linha, em JSON, na saída padrão (`app/logs.py`). Cada requisição tem um número (`id`, também enviado no cabeçalho `X-Request-ID`), método, caminho, status e tempo em ms.

- Ver: `ver_logs.bat` (erros, avisos e os últimos eventos) ou `docker compose logs -f api`.
- Nível: variável `LOG_NIVEL` (`INFO` por padrão; `DEBUG`, `WARNING`, `ERROR`).
- Nunca entram nos logs: senha, token, e-mail, cookie, conteúdo enviado. O IP só aparece em eventos de segurança (401, 403, 429).
- O Docker verifica a saúde da API a cada 15 s (`/saude`); se ela parar de responder, o container fica `unhealthy`.

O que observar (base para alertas quando houver hospedagem):

| Sinal | Significa |
| --- | --- |
| `"nivel": "ERROR"` | Algo quebrou; o `id` liga a resposta de erro ao registro com o detalhe |
| Vários `401` seguidos do mesmo `ip` | Tentativa de adivinhar senha |
| `429` (`limite_excedido`) | O limitador de tentativas barrou alguém |
| `rotina_lancamentos_falhou` | A rotina diária não atualizou (os lançamentos antigos ficaram) |

## Operação

Guia completo de como ligar, atualizar, fazer backup, ler logs e resolver problemas: [docs/OPERACAO.md](docs/OPERACAO.md).
