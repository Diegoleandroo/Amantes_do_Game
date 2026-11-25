# Segurança do JogoTeca

O que protege o sistema, onde está no código e o que ainda depende da entrega.
A seção final, **Análise de 18/11/2026**, traz o modelo de ameaças, o que foi encontrado e o que foi corrigido.

## Já implementado (com teste)

| Ameaça | Defesa | Onde |
| --- | --- | --- |
| Senha vazada do banco | Hash scrypt com sal aleatório; a senha nunca é guardada nem devolvida | `adaptadores/hash_senha`, `rotas/formatos.py` |
| Adivinhar senhas (força bruta numa conta) | 5 falhas do mesmo IP + e-mail bloqueiam por 15 min (HTTP 429), mesmo com a senha certa | `adaptadores/limitador`, `casos_de_uso/usuarios.py` |
| Pulverização de senhas (uma senha comum em muitas contas) | 20 falhas do mesmo IP, somando todos os e-mails, bloqueiam o IP por 15 min | `FazerLogin` (trava `ip\|...`) |
| Descobrir quais e-mails existem pelo login | Mesma mensagem para e-mail ou senha errados, e mesmo tempo de resposta | `FazerLogin`, `HashScrypt.simular` |
| **Spam de requisições / DoS na aplicação** | Limite por IP em janela deslizante, com `429` + `Retry-After`: 300/min em geral, 60/min em escritas, 10/min no login, 10 contas/hora no cadastro, 20 uploads de foto de perfil/hora (`LIMITE_UPLOAD_FOTO_POR_HORA`). `/saude` é isento | `rotas/protecoes.py` (`LimiteDeTaxa`), `adaptadores/limitador` (`LimitadorDeTaxa`) |
| Encher a memória do servidor trocando de IP/e-mail | Limitadores com no máximo 50 mil chaves e limpeza das vencidas; consultar não cria entrada | `adaptadores/limitador` |
| **Upload ou corpo gigante para derrubar o servidor** | Recusa acima de 3 MB (HTTP 413) pelo `Content-Length` **e** contando os bytes enquanto chegam, o que cobre envio em partes (`chunked`) sem `Content-Length` | `rotas/protecoes.py` (`LimiteDeCorpo`) |
| Esgotar conexões (muitas simultâneas, "slowloris") | `--limit-concurrency 200` e `--timeout-keep-alive 5` no uvicorn; no nginx do site, `limit_req`, `limit_conn` e timeouts curtos | `backend/Dockerfile`, `frontend/nginx.conf` |
| **Injeção de SQL** | Todas as consultas usam o ORM com parâmetros (nenhum SQL montado com texto). Curingas `%` e `_` do LIKE são escapados (`autoescape`); a busca tem até 100 caracteres | `persistencia/repositorios.py`, `dominio/regras.py` |
| Números absurdos derrubando consultas (erro 500) | Ids entre 1 e 2³¹−1, listas de consoles com até 50 itens; fora da faixa volta 422 sem ecoar a entrada | `rotas/api.py` (`Id`, `IdFiltro`, `ConsolesForm`), `protecoes.resposta_de_validacao` |
| Textos enormes nos campos JSON | Teto de tamanho em cada campo (`Field(max_length=...)`) antes de chegar à regra de negócio ou ao hash | `rotas/api.py` |
| Roubo do token por script malicioso (XSS) | Token em cookie `HttpOnly`; o React não usa HTML cru | `rotas/api.py`, front sem `dangerouslySetInnerHTML` |
| Pedidos forjados por outro site (CSRF) | Cookie `SameSite=Lax`, CORS só para o front permitido (métodos e cabeçalhos restritos) e conferência do cabeçalho `Origin` | `main.py`, `protecoes.ConferirOrigem` |
| Token adulterado ou expirado | Assinatura HS256 verificada; expira em 60 min | `adaptadores/token_jwt` |
| Arquivo malicioso disfarçado de capa | Tipo conferido pelo conteúdo (JPG/PNG/WEBP), máximo 2 MB, nome do arquivo gerado pelo servidor; `nosniff` | `dominio/regras.py`, `armazenamento_capas` |
| Embutir a API em outra página, adivinhação de tipo | `X-Frame-Options`, `X-Content-Type-Options`, `CSP`, `Referrer-Policy`, e `HSTS` quando `COOKIE_SEGURO=true` — inclusive nas respostas 413/429 | `protecoes.CabecalhosDeSeguranca` |
| Subir em produção com configuração fraca | Com `AMBIENTE=producao`, a API recusa subir sem segredo próprio (32+), cookie seguro e origens `https` | `config.py` |
| Biblioteca com falha conhecida | `pip-audit` e `npm audit` sem vulnerabilidades na data da entrega | rodar de novo antes de cada entrega |
| Usar o "Jogar pelo PC" para rodar programas à distância (execução remota) | Só pedidos de `127.0.0.1`/`::1`, com login e Origem conferida; desligado em produção (a API recusa subir com `JOGAR_NESTE_PC=true`) e no Docker | `rotas/jogar.py`, `config.py` |
| Injeção de comando por caminho ou argumento (ex.: `jogo.iso" & calc.exe`) | Programa aberto sem shell, com o comando em lista; caminho absoluto, extensões permitidas e arquivo existente; janela "Procurar..." com script fixo | `dominio/jogar.py`, `adaptadores/neste_pc` |
| Usar o emulador de outra pessoa | Emuladores e instalações filtrados pelo dono em toda consulta | `persistencia/repositorios.py` |
| Abrir programa sem deixar rastro (repúdio) | Evento `jogo_aberto` no log com usuário, jogo e tipo (sem o caminho, que pode ter o nome do usuário do Windows) | `rotas/jogar.py` |
| Jogo que exige administrador | Não vira erro: o Windows mostra o aviso do UAC e o usuário decide; recusa vira a mensagem `admin_recusado`. Sem shell também nesse caminho | `adaptadores/neste_pc` |
| Travar a API com várias janelas "Procurar..." abertas | Uma janela por vez (as outras recebem 409 `janela_ja_aberta`), cada uma com tempo máximo de 5 min | `adaptadores/neste_pc` |
| Abrir jogo já excluído do catálogo | Recusado (404), mesmo que o vínculo com o PC tenha ficado | `casos_de_uso/jogar.py` |
| Usar o preenchimento automático para a API buscar endereços internos (SSRF) | O usuário só envia um id numérico; a URL da capa vem da fonte e só é baixada por HTTPS de `steamstatic.com`/`media.rawg.io`, sem seguir redirecionamento | `cliente_externo/fichas.py` |
| Capa externa gigante ou falsa | Leitura para em 2 MB + 1 byte; tipo real conferido como no upload (`capa_grande`, `capa_tipo`) | `cliente_externo/fichas.py`, `casos_de_uso/fichas.py` |
| Abusar das fontes externas pela JogoTeca (e ser bloqueado por elas) | Login obrigatório e limite próprio de 30 pedidos/min por IP em `/fichas*` | `rotas/protecoes.py` |

Testes: `backend/tests/rotas/test_protecoes.py` (injeção, limites, corpo em partes, memória dos limitadores) e `test_seguranca.py`.

## Riscos conhecidos e aceitos por enquanto

- **Logout não invalida o token já emitido** (JWT não guarda estado). Mitigação: duração curta de 60 min. Para invalidar de verdade, é preciso uma lista de tokens revogados.
- **Os limitadores ficam na memória de um processo.** Com várias instâncias (ou `uvicorn --workers N`), cada uma conta sozinha e o limite real vira N vezes o configurado. Troque por adaptadores com Redis (as portas `LimitadorTentativas` e `LimitadorTaxa` não mudam).
- **Atrás de um proxy ou balanceador, o IP visto é o do proxy** e todos os usuários dividiriam o mesmo limite. Rode o uvicorn com `--forwarded-allow-ips <IP do proxy>` (nunca `*` com a API exposta direto).
- **O limite da aplicação não segura um DDoS volumétrico** (rede saturada antes de chegar à API). Isso é papel da borda: CDN/WAF com proteção anti-DDoS (ex.: Cloudflare) ou o serviço equivalente da hospedagem.
- **Listagens sem paginação** (`/jogos`, `/jogos/{id}/avaliacoes`): com muitos registros, cada pedido fica pesado. O limite por IP reduz o abuso; paginar é a correção definitiva.
- **O cadastro revela se um e-mail já existe** (409). É uma escolha comum para dar boa experiência; o login não revela.
- **Qualquer usuário logado pode editar e excluir qualquer jogo**: é regra de negócio decidida, com auditoria de quem fez.

## Para a fase de entrega

1. HTTPS obrigatório (certificado) e `COOKIE_SEGURO=true`, `AMBIENTE=producao`.
2. `JWT_SEGREDO` único e guardado no cofre de segredos da hospedagem, nunca no código.
3. Chaves da Twitch/IGDB também como segredos; gerar de novo qualquer chave que já tenha sido exibida em tela ou conversa.
4. Banco MySQL com usuário de permissões mínimas (só `SELECT/INSERT/UPDATE/DELETE` nas tabelas do sistema; migrações com outro usuário) e backup automático.
5. Capas em armazenamento em nuvem, com acesso de leitura pública só aos arquivos.
6. CDN/WAF na frente do site e da API (anti-DDoS volumétrico) e proxy reverso configurado como acima.
7. Alertas sobre os logs: picos de `429` (`codigo: muitas_requisicoes:*` ou `muitas_tentativas`) e de `413` por IP.
8. Rodar `pip-audit` e `npm audit` no pipeline a cada alteração.

---

## Análise de 18/11/2026: injeção de SQL, DDoS e spam de requisições

### Escopo e ativos

API FastAPI (`backend/app`), site estático (nginx) e banco (SQLite em desenvolvimento, MariaDB no Docker).
Ativos mais valiosos: **hashes de senha e e-mails** (confidencialidade), **cadastro de jogos e avaliações** (integridade)
e **a API no ar** (disponibilidade). Superfície exposta: 15 rotas HTTP, 4 delas sem login (`/usuarios`, `/auth/login`, `/auth/logout`, `/referencias`) mais `/saude` e `/capas`.

### Modelo de ameaças (STRIDE) e técnicas MITRE ATT&CK

| STRIDE | Ameaça no JogoTeca | ATT&CK | Situação |
| --- | --- | --- | --- |
| Tampering / Info. disclosure | Injeção de SQL pela busca ou pelos ids | T1190 Exploit Public-Facing Application | Protegido (ORM parametrizado + escape do LIKE + faixas) |
| Spoofing | Força bruta e pulverização de senhas | T1110.001 / T1110.003 | Protegido (duas travas + limite de login) |
| Denial of service | Inundação de pedidos na aplicação | T1499.002 Service Exhaustion Flood | Protegido na API e no nginx; volumétrico depende de CDN |
| Denial of service | Corpo enorme / envio em partes | T1499.003 Application Exhaustion Flood | Protegido (`LimiteDeCorpo`) |
| Denial of service | Encher a RAM pelos próprios limitadores | T1499 Endpoint DoS | Protegido (teto de chaves) |
| Tampering (dados) | Spam de contas e de cadastros de jogos | T1585 Establish Accounts | Protegido (10 contas/h, 60 escritas/min por IP) |
| Repudiation | Negar um abuso | — | Logs JSON com id da requisição, IP e regra violada em 401/403/413/429 |

### O que foi encontrado (testado contra a API rodando, antes da correção)

| # | Achado | Risco | Prova | Correção |
| --- | --- | --- | --- | --- |
| 1 | Injeção de SQL clássica (`' OR 1=1 --`) | — | Devolveu `[]`: o ORM já parametrizava tudo | Mantido; teste de regressão com 4 cargas |
| 2 | Curingas do LIKE não escapados: buscar `%` listava todos os jogos; `%_%_…` gera padrões caros | Médio | `texto=%` → 3 de 3 jogos | `icontains(..., autoescape=True)` e no máximo 100 caracteres |
| 3 | Id ou ano gigante (`/jogos/99999999999999999999999`) estourava o inteiro do banco | Médio (500 em série, ruído nos logs) | HTTP 500 | Faixas no FastAPI → 422 sem ecoar a entrada |
| 4 | Nenhum limite de requisições fora do login | **Alto** | 300 de 300 cadastros e 500 de 500 leituras aceitos | `LimiteDeTaxa` com 4 regras configuráveis |
| 5 | Corpo em partes (`chunked`) driblava o limite de 3 MB | **Alto** (memória) | 4 MB aceitos e processados | `LimiteDeCorpo` conta os bytes conforme chegam |
| 6 | Limitador de login criava uma entrada a cada consulta | Médio (memória) | 5.000 consultas → 5.001 chaves | Consulta não cria; teto de 50 mil chaves |
| 7 | Pulverização de senhas não era detectada (a trava era só IP + e-mail) | Médio | — | Segunda trava só por IP (20 falhas/15 min) |
| 8 | Erros de validação ecoavam a entrada do atacante | Baixo | Padrão do FastAPI | `resposta_de_validacao` devolve só os nomes dos campos |

### Reestruturação

As proteções HTTP saíram de funções soltas dentro de `main.py` para `app/rotas/protecoes.py`, como middlewares ASGI
independentes e em ordem explícita (taxa → corpo → origem), cada uma testável sozinha. Os limites viraram configuração
(`LIMITE_*`, `FALHAS_LOGIN_*`) e o novo limitador entrou como adaptador atrás da porta `LimitadorTaxa`, seguindo a
Arquitetura Limpa do projeto. O front-end ganhou as mensagens `muitas_requisicoes`, `requisicao_invalida` e `busca_longa` (PT/EN).

### Próximos passos, por prioridade

1. **Alta:** CDN/WAF com anti-DDoS e proxy reverso com `--forwarded-allow-ips` antes de publicar.
2. **Alta:** Redis para os limitadores quando houver mais de um processo da API.
3. **Média:** paginação em `/jogos` e nas avaliações.
4. **Média:** usuário do MySQL com permissões mínimas; `max_execution_time` no banco para cortar consultas longas.
5. **Baixa:** alertas automáticos sobre os logs de 429/413; lista de tokens revogados no logout.
