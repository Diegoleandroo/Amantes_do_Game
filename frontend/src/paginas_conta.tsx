import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { ApiErro, fotoUrl, req, type Usuario } from './api'
import { useAuth } from './auth'
import { Avatar, Cabecalho, CampoSenha, Erro, Icone, Janela } from './componentes'
import { useIdioma } from './i18n'

export function Login() {
  const { usuario, entrar } = useAuth()
  const { t, erro } = useIdioma()
  const nav = useNavigate()
  const [email, setEmail] = useState('')
  const [senha, setSenha] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)
  if (usuario) return <Navigate to="/jogos" replace />

  const enviar = async (e: FormEvent) => {
    e.preventDefault()
    setMsg(null); setEnviando(true)
    try { await entrar(email, senha); nav('/jogos') }
    catch (x) { setMsg(x instanceof ApiErro ? erro(x.codigo, x.message) : String(x)) }
    finally { setEnviando(false) }
  }
  return (
    <div className="conta">
      <Janela titulo={t('janela_login')}>
        <form className="formulario" onSubmit={enviar}>
          <div>
            <h1>{t('login_titulo')}</h1>
            <p className="lema">{t('lema')}</p>
          </div>
          <label>{t('email')}<input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus /></label>
          <label>{t('senha')}<CampoSenha autoComplete="current-password" value={senha} onChange={(e) => setSenha(e.target.value)} required /></label>
          <Erro texto={msg} />
          <button className="btn" type="submit" disabled={enviando}><Icone nome="entrar" />{t('entrar')}</button>
          <p className="rodape-form">{t('login_sem_conta')} <Link to="/cadastro">{t('cadastrar_se')}</Link></p>
        </form>
      </Janela>
    </div>
  )
}

export function Cadastro() {
  const { usuario, cadastrar } = useAuth()
  const { t, erro } = useIdioma()
  const nav = useNavigate()
  const [nome, setNome] = useState('')
  const [email, setEmail] = useState('')
  const [senha, setSenha] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)
  if (usuario) return <Navigate to="/jogos" replace />

  const enviar = async (e: FormEvent) => {
    e.preventDefault()
    setMsg(null); setEnviando(true)
    try { await cadastrar(nome, email, senha); nav('/jogos') }
    catch (x) { setMsg(x instanceof ApiErro ? erro(x.codigo, x.message) : String(x)) }
    finally { setEnviando(false) }
  }
  return (
    <div className="conta">
      <Janela titulo={t('janela_cadastro')}>
        <form className="formulario" onSubmit={enviar}>
          <div>
            <h1>{t('cadastro_titulo')}</h1>
            <p className="lema">{t('cadastro_lema')}</p>
          </div>
          <label>{t('nome')}<input autoComplete="nickname" value={nome} onChange={(e) => setNome(e.target.value)} required minLength={2} maxLength={80} autoFocus /></label>
          <label>{t('email')}<input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
          <label>{t('senha')}<CampoSenha autoComplete="new-password" value={senha} onChange={(e) => setSenha(e.target.value)} required minLength={8} maxLength={128} />
            <small>{t('senha_dica')}</small></label>
          <Erro texto={msg} />
          <button className="btn" type="submit" disabled={enviando}><Icone nome="jogador" />{t('cadastrar_se')}</button>
          <p className="rodape-form">{t('cadastro_com_conta')} <Link to="/login">{t('entrar')}</Link></p>
        </form>
      </Janela>
    </div>
  )
}

const TAMANHO_MAX_FOTO = 2 * 1024 * 1024

/** Perfil do jogador: escolher, trocar ou remover a foto. Ela fica salva no servidor (pasta + banco). */
export function Perfil() {
  const { usuario, atualizar } = useAuth()
  const { t, erro } = useIdioma()
  const [arquivo, setArquivo] = useState<File | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [ok, setOk] = useState(false)
  const [enviando, setEnviando] = useState(false)
  const previaLocal = useMemo(() => (arquivo ? URL.createObjectURL(arquivo) : null), [arquivo])
  useEffect(() => () => { if (previaLocal) URL.revokeObjectURL(previaLocal) }, [previaLocal])
  if (!usuario) return null
  const previa = previaLocal ?? fotoUrl(usuario)

  const escolher = (f: File | null) => {
    setMsg(null); setOk(false)
    if (f && f.size > TAMANHO_MAX_FOTO) { setMsg(erro('foto_grande', t('erro.foto_grande'))); return }
    setArquivo(f)
  }
  const executar = async (acao: () => Promise<Usuario>) => {
    setMsg(null); setOk(false); setEnviando(true)
    try { atualizar(await acao()); setArquivo(null); setOk(true) }
    catch (x) { setMsg(x instanceof ApiErro ? erro(x.codigo, x.message) : String(x)) }
    finally { setEnviando(false) }
  }
  const salvar = (e: FormEvent) => {
    e.preventDefault()
    if (!arquivo) return
    const corpo = new FormData()
    corpo.append('foto', arquivo)
    executar(() => req<Usuario>('/usuarios/eu/foto', { method: 'PUT', body: corpo }))
  }
  const remover = () => executar(() => req<Usuario>('/usuarios/eu/foto', { method: 'DELETE' }))

  return (
    <>
      <Cabecalho kicker={t('kicker_perfil')} titulo={usuario.nome} sub={usuario.email} />
      <Janela titulo={t('janela_perfil')} className="perfil">
        <form className="perfil-form" onSubmit={salvar}>
          <label className="perfil-foto">
            <Avatar nome={usuario.nome} foto={previa} className="grande" />
            <span className="troca" aria-hidden>{previa ? t('foto_trocar') : t('foto_escolher')}</span>
            <input type="file" accept="image/jpeg,image/png,image/webp" aria-label={t('foto_perfil')}
              onChange={(e) => escolher(e.target.files?.[0] ?? null)} />
          </label>
          <div className="perfil-acoes">
            <h2>{t('foto_perfil')}</h2>
            <p className="sub">{t('foto_dica')}</p>
            <Erro texto={msg} />
            {ok && <p className="ok" role="status">{t('salvo')}</p>}
            <div className="botoes">
              <button className="btn" type="submit" disabled={!arquivo || enviando}><Icone nome="salvar" />{t('salvar')}</button>
              {arquivo && <button className="btn secundario" type="button" onClick={() => setArquivo(null)} disabled={enviando}>{t('cancelar')}</button>}
              {!arquivo && usuario.foto_url && <button className="btn perigo" type="button" onClick={remover} disabled={enviando}><Icone nome="excluir" />{t('foto_remover')}</button>}
            </div>
          </div>
        </form>
      </Janela>
    </>
  )
}
