import { useState, type InputHTMLAttributes, type ReactNode } from 'react'
import { Link, NavLink, Navigate, Outlet, useLocation } from 'react-router-dom'
import { fotoUrl } from './api'
import { useAuth } from './auth'
import { useNestePc } from './pagina_jogar'
import { useIdioma } from './i18n'

export function SeletorIdioma() {
  const { idioma, trocar } = useIdioma()
  return (
    <div className="idioma" role="group" aria-label="Idioma / Language">
      {(['pt', 'en'] as const).map((i) => (
        <button key={i} className={idioma === i ? 'ativo' : ''} aria-pressed={idioma === i} onClick={() => trocar(i)}>{i.toUpperCase()}</button>
      ))}
    </div>
  )
}

const ANO = new Date().getFullYear()

const FLUTUANTES = [['🕹️', 6, 62, 4.2], ['👾', 88, 55, 3.6], ['🎮', 14, 22, 5], ['🏆', 80, 18, 4.6], ['🚀', 92, 80, 3.9], ['⭐', 4, 84, 4.4], ['💾', 70, 70, 5.2]] as const

/** Cenário dos visitantes (abertura, login e cadastro): céu, sol, grade e ícones flutuando. */
export function Palco({ children, inicio = false }: { children: ReactNode; inicio?: boolean }) {
  const { t } = useIdioma()
  return (
    <div className="palco">
      <div className="sol" aria-hidden />
      <div className="chao" aria-hidden />
      <div className="flutuantes" aria-hidden>
        {FLUTUANTES.map(([ic, x, y, d], i) => <span key={i} style={{ left: `${x}%`, top: `${y}%`, animationDuration: `${d}s`, animationDelay: `${i * -0.7}s` }}>{ic}</span>)}
      </div>
      {!inicio && <Link className="voltar-inicio" to="/">◀ {t('voltar_inicio')}</Link>}
      <SeletorIdioma />
      {children}
    </div>
  )
}

/** Foto de perfil quando houver; senão, a inicial do nome. */
export function Avatar({ nome, foto = null, className = '' }: { nome: string; foto?: string | null; className?: string }) {
  if (foto) return <img className={'avatar ' + className} src={foto} alt="" aria-hidden />
  return <span className={'avatar ' + className} aria-hidden>{(nome.trim()[0] ?? '?').toUpperCase()}</span>
}

export function Layout() {
  const { usuario, sair } = useAuth()
  const { t } = useIdioma()
  const { pathname } = useLocation()
  const nestePc = useNestePc()
  // Visitante: só a tela de abertura, o login e o cadastro (nada do sistema aparece)
  if (!usuario) return <Palco inicio={pathname === '/'}><Outlet /></Palco>
  return (
    <div className="app">
      <header className="topo">
        <Link to="/jogos" className="logo" aria-label="JogoTeca">Jogo<span>Teca</span></Link>
        <nav aria-label={t('nav_principal')}>
          <NavLink to="/jogos">{t('nav_jogos')}</NavLink>
          <NavLink to="/lancamentos">{t('nav_lancamentos')}</NavLink>
          {nestePc?.jogar && <NavLink to="/emuladores">{t('nav_emuladores')}</NavLink>}
        </nav>
        <div className="topo-direita">
          <SeletorIdioma />
          <Link to="/perfil" className="jogador" title={t('meu_perfil')}>
            <Avatar nome={usuario.nome} foto={fotoUrl(usuario)} />
            <span className="jogador-nome"><small>{t('aperte_start')}</small><strong>{usuario.nome}</strong></span>
          </Link>
          <button className="btn fantasma pequeno" onClick={sair}><Icone nome="sair" />{t('sair')}</button>
        </div>
      </header>
      <main className="conteudo"><Outlet /></main>
      <footer className="rodape">JOGOTECA © {ANO} · <b>♥</b> {t('rodape')}</footer>
      <div className="scanlines" aria-hidden />
    </div>
  )
}

export function Protegida({ children }: { children: ReactNode }) {
  const { usuario, carregando } = useAuth()
  const { t } = useIdioma()
  if (carregando) return <p className="aviso">{t('carregando')}</p>
  return usuario ? <>{children}</> : <Navigate to="/login" replace />
}

/** Título de página: rótulo em pixel, título grande e, à direita, ações ou placar. */
export function Cabecalho({ kicker, titulo, sub, children }: { kicker?: string; titulo: ReactNode; sub?: string; children?: ReactNode }) {
  return (
    <header className="cabecalho">
      <div>
        {kicker && <p className="kicker">{kicker}</p>}
        {typeof titulo === 'string' ? <h1>{titulo}</h1> : titulo}
        {sub && <p className="sub">{sub}</p>}
      </div>
      {children}
    </header>
  )
}

/** Painel no estilo janela de computador dos anos 90. */
export function Janela({ titulo, children, className = '' }: { titulo: string; children: ReactNode; className?: string }) {
  return (
    <section className={'janela ' + className}>
      <div className="janela-barra" aria-hidden><span>{titulo}</span><i><span /></i></div>
      <div className="janela-corpo">{children}</div>
    </section>
  )
}

export function CampoSenha(props: InputHTMLAttributes<HTMLInputElement>) {
  const { t } = useIdioma()
  const [ver, setVer] = useState(false)
  return (
    <span className="senha-campo">
      <input {...props} type={ver ? 'text' : 'password'} />
      <button type="button" onClick={() => setVer(!ver)} aria-pressed={ver}>{t(ver ? 'ocultar' : 'mostrar')}</button>
    </span>
  )
}

export function Estrelas({ nota }: { nota: number | null }) {
  const n = Math.round(nota ?? 0)
  return <span className="estrelas" role="img" aria-label={nota ? `${nota}/5` : ''}>{'★'.repeat(n)}<i>{'★'.repeat(5 - n)}</i></span>
}

export function Erro({ texto }: { texto: string | null }) {
  return texto ? <p className="erro" role="alert">{texto}</p> : null
}

// Símbolos minimalistas dos botões: traço reto, desenhados em preto pelo CSS (.ic)
const ICONES = {
  mais: <path d="M12 5v14M5 12h14" />,
  entrar: <path d="M7 4l12 8-12 8z" fill="currentColor" />,
  jogador: <><circle cx="9" cy="8" r="4" /><path d="M2 21c0-4 3-7 7-7s7 3 7 7M19 8v6M16 11h6" /></>,
  salvar: <path d="M4 3h12l4 4v14H4zM8 3v5h7V3M7 21v-7h10v7" />,
  editar: <path d="M4 20l1-5L16 4l4 4L9 19zM13 7l4 4" />,
  fechar: <path d="M6 6l12 12M18 6L6 18" />,
  excluir: <path d="M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14" />,
  restaurar: <path d="M9 14L4 9l5-5M4 9h11a5 5 0 0 1 0 10h-4" />,
  sair: <path d="M10 4H5v16h5M14 8l4 4-4 4M18 12H9" />,
  enviar: <path d="M3 11l18-8-8 18-2-8z" />,
  pasta: <path d="M3 6h7l2 2h9v11H3z" />,
  buscar: <><circle cx="10" cy="10" r="6" /><path d="M15 15l6 6" /></>,
} as const

export function Icone({ nome }: { nome: keyof typeof ICONES }) {
  return (
    <span className="ic" aria-hidden>
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="square" strokeLinejoin="miter">{ICONES[nome]}</svg>
    </span>
  )
}

export function IconeControle() {
  return (
    <svg viewBox="0 0 64 40" fill="none" aria-hidden>
      <path d="M14 4h36c7 0 11 8 12 20 1 8-5 11-9 7l-6-6H17l-6 6c-4 4-10 1-9-7C3 12 7 4 14 4Z" stroke="currentColor" strokeWidth="2.5" />
      <path d="M17 13v10M12 18h10" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
      <circle cx="44" cy="14" r="2.6" fill="currentColor" /><circle cx="50" cy="20" r="2.6" fill="currentColor" />
    </svg>
  )
}
