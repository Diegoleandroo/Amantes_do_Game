import os
from pathlib import Path


SEGREDO_PADRAO = "troque-este-segredo-em-producao-0123456789"


def carregar_env() -> None:
    """Lê os arquivos .env (backend/.env e o da raiz do projeto), sem sobrescrever variáveis já definidas.
    Assim as chaves do IGDB ficam salvas uma vez só, fora do código e fora do Git (.gitignore)."""
    backend = Path(__file__).resolve().parents[1]
    for arquivo in (backend / ".env", backend.parent / ".env"):
        if not arquivo.is_file():
            continue
        for linha in arquivo.read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            if not linha or linha.startswith("#") or "=" not in linha:
                continue
            chave, valor = (p.strip() for p in linha.split("=", 1))
            if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
                valor = valor[1:-1]
            if chave and valor:
                os.environ.setdefault(chave, valor)


carregar_env()


class Config:
    """Configurações lidas do ambiente (variáveis de ambiente ou arquivo .env)."""

    # Por padrão usa um arquivo SQLite (roda sem instalar nada).
    # Para MySQL: DATABASE_URL=mysql+pymysql://usuario:senha@localhost:3306/jogoteca
    ambiente = os.getenv("AMBIENTE", "desenvolvimento")  # use "producao" no servidor real
    database_url = os.getenv("DATABASE_URL", "sqlite:///./jogoteca.db")
    jwt_segredo = os.getenv("JWT_SEGREDO", SEGREDO_PADRAO)
    jwt_minutos = int(os.getenv("JWT_MINUTOS", "60"))
    cookie_seguro = os.getenv("COOKIE_SEGURO", "false").lower() == "true"
    origens_front = [o.strip() for o in os.getenv(
        "ORIGENS_FRONT", "http://localhost:5173,http://127.0.0.1:5173").split(",")]
    pasta_capas = os.getenv("PASTA_CAPAS", "armazenamento/capas")
    pasta_fotos = os.getenv("PASTA_FOTOS", "armazenamento/fotos")  # fotos de perfil
    log_nivel = os.getenv("LOG_NIVEL", "INFO")  # DEBUG, INFO, WARNING ou ERROR
    rawg_chave = os.getenv("RAWG_API_KEY", "")
    # IGDB (pertence à Twitch): crie o aplicativo em https://dev.twitch.tv/console
    twitch_client_id = os.getenv("TWITCH_CLIENT_ID", "")
    twitch_client_secret = os.getenv("TWITCH_CLIENT_SECRET", "")
    # A API atualiza os lançamentos sozinha a cada N horas ("0" desliga). Fonte: Steam (sem chave);
    # IGDB ou RAWG só são usados se as chaves acima forem definidas.
    atualizar_lancamentos_horas = int(os.getenv("ATUALIZAR_LANCAMENTOS_HORAS", "24"))
    # Jogar pelo PC: a API abre jogos e emuladores no computador ONDE ELA ESTÁ RODANDO. Só faz sentido
    # em uso local; por isso vem desligado em produção e só aceita pedidos do próprio PC (hosts_locais).
    jogar_neste_pc = os.getenv("JOGAR_NESTE_PC", "false" if ambiente == "producao" else "true").lower() == "true"
    hosts_locais = ("127.0.0.1", "::1")
    # Limites de requisições por IP (contra spam e DoS na aplicação). "0" desliga o limite.
    limite_geral_por_minuto = int(os.getenv("LIMITE_GERAL_POR_MINUTO", "300"))
    limite_escrita_por_minuto = int(os.getenv("LIMITE_ESCRITA_POR_MINUTO", "60"))
    limite_login_por_minuto = int(os.getenv("LIMITE_LOGIN_POR_MINUTO", "10"))
    limite_cadastro_por_hora = int(os.getenv("LIMITE_CADASTRO_POR_HORA", "10"))
    limite_upload_foto_por_hora = int(os.getenv("LIMITE_UPLOAD_FOTO_POR_HORA", "20"))  # cada troca grava um arquivo
    limite_fichas_por_minuto = int(os.getenv("LIMITE_FICHAS_POR_MINUTO", "30"))  # preenchimento automático (Steam/RAWG)
    # Senhas erradas: por IP + e-mail (força bruta) e só por IP, somando e-mails (pulverização de senhas)
    falhas_login_por_email = int(os.getenv("FALHAS_LOGIN_POR_EMAIL", "5"))
    falhas_login_por_ip = int(os.getenv("FALHAS_LOGIN_POR_IP", "20"))

    def validar(self) -> None:
        """Em produção, o sistema se recusa a subir com configuração insegura."""
        if self.ambiente != "producao":
            return
        problemas = []
        if self.jwt_segredo == SEGREDO_PADRAO or len(self.jwt_segredo) < 32:
            problemas.append("JWT_SEGREDO precisa ser próprio e ter 32+ caracteres")
        if not self.cookie_seguro:
            problemas.append("COOKIE_SEGURO precisa ser true (HTTPS)")
        if any(o.startswith("http://") for o in self.origens_front):
            problemas.append("ORIGENS_FRONT precisa usar https://")
        if self.jogar_neste_pc:  # atrás de proxy, todo pedido parece vir de 127.0.0.1: a trava local não vale
            problemas.append("JOGAR_NESTE_PC precisa ser false (abre programas no servidor)")
        if problemas:
            raise RuntimeError("Configuração insegura para produção: " + "; ".join(problemas))
