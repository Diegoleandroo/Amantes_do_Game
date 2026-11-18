from app.dominio.entidades import Usuario
from app.dominio.erros import Conflito, DadosInvalidos, LimiteExcedido, NaoAutenticado, NaoEncontrado
from app.dominio.regras import (
    descobrir_extensao_foto,
    normalizar_email,
    validar_idioma,
    validar_nome_usuario,
    validar_senha,
)


class CadastrarUsuario:
    def __init__(self, usuarios, hash_senha):
        self.usuarios = usuarios
        self.hash_senha = hash_senha

    def executar(self, nome: str, email: str, senha: str, idioma: str = "pt") -> Usuario:
        nome = validar_nome_usuario(nome)
        email = normalizar_email(email)
        validar_senha(senha)
        validar_idioma(idioma)
        if self.usuarios.obter_por_email(email):
            raise Conflito("email_em_uso", "Já existe um usuário com este e-mail.")
        usuario = Usuario(nome=nome, email=email, senha_hash=self.hash_senha.gerar(senha), idioma=idioma)
        return self.usuarios.salvar(usuario)


class FazerLogin:
    """Duas travas contra adivinhação de senha:
    - por IP + e-mail (força bruta numa conta): poucas falhas bloqueiam;
    - só por IP, somando todos os e-mails (pulverização: uma senha comum testada em muitas contas).
    Não há trava só por e-mail: ela deixaria qualquer um bloquear a conta de outra pessoa de propósito.
    """

    def __init__(self, usuarios, hash_senha, tokens, limitador, limitador_ip=None):
        self.usuarios = usuarios
        self.hash_senha = hash_senha
        self.tokens = tokens
        self.limitador = limitador
        self.limitador_ip = limitador_ip

    def executar(self, email: str, senha: str, origem: str = "") -> tuple[Usuario, str]:
        email = (email or "").strip().lower()[:254]
        chave, chave_ip = f"{origem}|{email}", f"ip|{origem}"
        if self.limitador.bloqueado(chave) or (self.limitador_ip and self.limitador_ip.bloqueado(chave_ip)):
            raise LimiteExcedido("muitas_tentativas", "Muitas tentativas. Aguarde alguns minutos e tente de novo.")
        usuario = self.usuarios.obter_por_email(email)
        if usuario:
            senha_certa = self.hash_senha.conferir(senha or "", usuario.senha_hash)
        else:
            self.hash_senha.simular(senha or "")  # mesmo tempo de resposta, exista o e-mail ou não
            senha_certa = False
        # Mesma resposta para e-mail inexistente e senha errada: não revela qual e-mail existe.
        if not senha_certa:
            self.limitador.registrar_falha(chave)
            if self.limitador_ip:
                self.limitador_ip.registrar_falha(chave_ip)
            raise NaoAutenticado("credenciais_invalidas", "E-mail ou senha incorretos.")
        self.limitador.limpar(chave)
        return usuario, self.tokens.gerar(usuario.id)


class IdentificarUsuario:
    """Transforma o token da requisição no usuário logado."""

    def __init__(self, usuarios, tokens):
        self.usuarios = usuarios
        self.tokens = tokens

    def executar(self, token: str | None) -> Usuario:
        usuario_id = self.tokens.ler(token) if token else None
        usuario = self.usuarios.obter_por_id(usuario_id) if usuario_id else None
        if not usuario:
            raise NaoAutenticado("nao_autenticado", "Faça login para continuar.")
        return usuario


class EscolherIdioma:
    def __init__(self, usuarios):
        self.usuarios = usuarios

    def executar(self, usuario_id: int, idioma: str) -> Usuario:
        validar_idioma(idioma)
        usuario = self.usuarios.obter_por_id(usuario_id)
        if not usuario:
            raise NaoEncontrado("usuario_nao_encontrado", "Usuário não encontrado.")
        usuario.idioma = idioma
        return self.usuarios.salvar(usuario)


class _CasoDeUsoFoto:
    def __init__(self, usuarios, fotos):
        self.usuarios = usuarios
        self.fotos = fotos

    def _obter(self, usuario_id: int) -> Usuario:
        usuario = self.usuarios.obter_por_id(usuario_id)
        if not usuario:
            raise NaoEncontrado("usuario_nao_encontrado", "Usuário não encontrado.")
        return usuario


class TrocarFoto(_CasoDeUsoFoto):
    """Guarda a nova foto de perfil e só então apaga a anterior."""

    def executar(self, usuario_id: int, conteudo: bytes | None) -> Usuario:
        if not conteudo:
            raise DadosInvalidos("foto_vazia", "Escolha uma imagem.")
        extensao = descobrir_extensao_foto(conteudo)
        usuario = self._obter(usuario_id)
        antiga = usuario.foto
        usuario.foto = self.fotos.guardar(conteudo, extensao)
        usuario = self.usuarios.salvar(usuario)
        if antiga:
            self.fotos.remover(antiga)
        return usuario


class RemoverFoto(_CasoDeUsoFoto):
    def executar(self, usuario_id: int) -> Usuario:
        usuario = self._obter(usuario_id)
        if usuario.foto:
            antiga, usuario.foto = usuario.foto, None
            usuario = self.usuarios.salvar(usuario)
            self.fotos.remover(antiga)
        return usuario
