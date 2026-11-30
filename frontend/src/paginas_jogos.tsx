import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApiErro, capaUrl, json, req, reqArquivo, type Avaliacao, type FichaResumo, type Jogo, type Lancamento,
  type Referencias, type SugestaoFicha } from './api'
import { useAuth } from './auth'
import { Avatar, Cabecalho, Erro, Estrelas, Icone, IconeControle, Janela } from './componentes'
import { useIdioma } from './i18n'
import { BotaoJogarRapido, JogarNestePc, useJogosInstalados } from './pagina_jogar'

const ANO_MAX = new Date().getFullYear() + 1

function useReferencias() {
  const [refs, setRefs] = useState<Referencias | null>(null)
  useEffect(() => { req<Referencias>('/referencias').then(setRefs).catch(() => {}) }, [])
  return refs
}

function SemCapa() {
  const { t } = useIdioma()
  return <div className="capa sem-capa" aria-hidden><IconeControle /><span>{t('sem_capa')}</span></div>
}

function Capa({ jogo }: { jogo: Jogo }) {
  const url = capaUrl(jogo)
  return url ? <img className="capa" src={url} alt={jogo.nome} /> : <SemCapa />
}

// ---------- lista + filtros ----------
const FILTRO_VAZIO = { texto: '', genero_id: '', faixa_etaria_id: '', console_id: '', ano: '', incluir_excluidos: false }

function Placar({ jogos }: { jogos: Jogo[] }) {
  const { t } = useIdioma()
  const ativos = jogos.filter((j) => !j.excluido)
  const notas = ativos.filter((j) => j.nota_media).map((j) => j.nota_media!)
  const media = notas.length ? (notas.reduce((a, b) => a + b, 0) / notas.length).toFixed(1) : '--'
  const consoles = new Set(ativos.flatMap((j) => j.consoles.map((c) => c.id))).size
  const dois = (n: number) => String(n).padStart(2, '0')
  return (
    <div className="placar" aria-label={`${ativos.length} ${t('placar_jogos')}, ${t('placar_media')} ${media}, ${consoles} ${t('placar_consoles')}`}>
      <div><b>{dois(ativos.length)}</b><small>{t('placar_jogos')}</small></div>
      <div><b>{media}</b><small>{t('placar_media')}</small></div>
      <div><b>{dois(consoles)}</b><small>{t('placar_consoles')}</small></div>
    </div>
  )
}

export function ListaJogos() {
  const { t, erro } = useIdioma()
  const refs = useReferencias()
  const [jogos, setJogos] = useState<Jogo[] | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [f, setF] = useState(FILTRO_VAZIO)
  const filtrando = Object.entries(f).some(([k, v]) => k !== 'incluir_excluidos' && v !== '')
  const instalados = useJogosInstalados()

  const carregar = useCallback(() => {
    const p = new URLSearchParams()
    Object.entries(f).forEach(([k, v]) => { if (v !== '' && v !== false) p.set(k, String(v)) })
    req<Jogo[]>('/jogos?' + p).then((j) => { setJogos(j); setMsg(null) })
      .catch((x) => setMsg(x instanceof ApiErro ? erro(x.codigo, x.message) : String(x)))
  }, [f, erro])
  useEffect(() => { const id = setTimeout(carregar, 200); return () => clearTimeout(id) }, [carregar])

  const acao = async (jogo: Jogo, tipo: 'excluir' | 'restaurar') => {
    if (tipo === 'excluir' && !window.confirm(t('confirmar_excluir'))) return
    try {
      await (tipo === 'excluir' ? req(`/jogos/${jogo.id}`, { method: 'DELETE' }) : req(`/jogos/${jogo.id}/restaurar`, { method: 'POST' }))
      carregar()
    } catch (x) { setMsg(x instanceof ApiErro ? erro(x.codigo, x.message) : String(x)) }
  }
  const set = (campo: string, valor: string | boolean) => setF({ ...f, [campo]: valor })

  return (
    <div className="surge">
      <Cabecalho titulo={<h1 className="marca marca-pagina">Jogo<span>Teca</span></h1>}>
        <div className="cabecalho-lado">
          {jogos && jogos.length > 0 && <Placar jogos={jogos} />}
          <Link className="btn" to="/jogos/novo"><Icone nome="mais" />{t('novo_jogo')}</Link>
        </div>
      </Cabecalho>

      <div className="filtros" role="search">
        <label className="busca">
          <span className="visualmente-oculto">{t('buscar')}</span>
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden><circle cx="7" cy="7" r="5.2" stroke="currentColor" strokeWidth="2" /><path d="M11 11l3.5 3.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>
          <input type="search" placeholder={t('buscar')} maxLength={100} value={f.texto} onChange={(e) => set('texto', e.target.value)} />
        </label>
        <select aria-label={t('genero')} value={f.genero_id} onChange={(e) => set('genero_id', e.target.value)}>
          <option value="">{t('todos_generos')}</option>{refs?.generos.map((g) => <option key={g.id} value={g.id}>{g.nome}</option>)}
        </select>
        <select aria-label={t('faixa')} value={f.faixa_etaria_id} onChange={(e) => set('faixa_etaria_id', e.target.value)}>
          <option value="">{t('todas_faixas')}</option>{refs?.faixas_etarias.map((x) => <option key={x.id} value={x.id}>{x.descricao}</option>)}
        </select>
        <select aria-label={t('consoles')} value={f.console_id} onChange={(e) => set('console_id', e.target.value)}>
          <option value="">{t('todos_consoles')}</option>{refs?.consoles.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
        </select>
        <input type="number" aria-label={t('ano')} placeholder={t('ano')} min={1950} max={ANO_MAX} value={f.ano} onChange={(e) => set('ano', e.target.value)} />
      </div>
      <div className="filtros-rodape">
        <span className="contagem" aria-live="polite">{jogos && <><b>{String(jogos.length).padStart(2, '0')}</b> {t('cartuchos')}</>}</span>
        <div className="filtros-rodape-acoes">
          {filtrando && <button className="btn fantasma pequeno" onClick={() => setF({ ...FILTRO_VAZIO, incluir_excluidos: f.incluir_excluidos })}><Icone nome="fechar" />{t('limpar_filtros')}</button>}
          <label className="ficha"><input type="checkbox" checked={f.incluir_excluidos} onChange={(e) => set('incluir_excluidos', e.target.checked)} /> {t('mostrar_excluidos')}</label>
        </div>
      </div>

      <Erro texto={msg} />
      {jogos === null ? <p className="aviso">{t('carregando')}</p> : jogos.length === 0 ? (
        <div className="vazio">
          {filtrando ? <p>{t('vazio_filtro')}</p> : <>
            <p className="grande">{t('vazio_titulo')}<span>_</span></p>
            <p>{t('nenhum_jogo')}</p>
            <Link className="btn" to="/jogos/novo"><Icone nome="mais" />{t('novo_jogo')}</Link>
          </>}
        </div>
      ) : (
        <div className="grade">
          {jogos.map((j) => (
            <article key={j.id} className={'cartucho' + (j.excluido ? ' excluido' : '')}>
              <Link className="rotulo" to={`/jogos/${j.id}`} tabIndex={-1} aria-hidden>
                <Capa jogo={j} />
                {j.nota_media ? <span className="nota-selo">★ {j.nota_media}</span> : null}
              </Link>
              {!j.excluido && instalados.has(j.id) && <BotaoJogarRapido jogoId={j.id} nome={j.nome} />}
              {j.excluido && <span className="selo">{t('excluido')}</span>}
              <div className="cartucho-info">
                <h2><Link to={`/jogos/${j.id}`}>{j.nome}</Link></h2>
                <p className="meta"><span className="ano">{j.ano}</span> {j.genero.nome} <span className="faixa">{j.faixa_etaria.descricao}</span></p>
                <p className="chips">{j.consoles.map((c) => <span key={c.id}>{c.nome}</span>)}</p>
                <div className="acoes">
                  {j.excluido
                    ? <button className="btn secundario pequeno" onClick={() => acao(j, 'restaurar')}><Icone nome="restaurar" />{t('restaurar')}</button>
                    : <><Link className="btn secundario pequeno" to={`/jogos/${j.id}/editar`}><Icone nome="editar" />{t('editar')}</Link>
                      <button className="btn perigo pequeno" onClick={() => acao(j, 'excluir')}><Icone nome="excluir" />{t('excluir')}</button></>}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}

// ---------- preenchimento automático da ficha (Steam ou RAWG, pela API) ----------
function PreencherFicha({ texto, aplicar }: { texto: string; aplicar: (s: SugestaoFicha, capa: File | null) => void }) {
  const { t, erro } = useIdioma()
  const [itens, setItens] = useState<FichaResumo[] | null>(null)
  const [ocupado, setOcupado] = useState<number | 'busca' | null>(null)  // o que está carregando
  const [msg, setMsg] = useState<string | null>(null)
  const falhar = (x: unknown) => setMsg(x instanceof ApiErro ? erro(x.codigo, x.message) : String(x))

  const buscar = async () => {
    setMsg(null); setItens(null); setOcupado('busca')
    try {
      setItens(await req<FichaResumo[]>(`/fichas?texto=${encodeURIComponent(texto.trim())}`))
    } catch (x) { falhar(x) } finally { setOcupado(null) }
  }
  const escolher = async (f: FichaResumo) => {
    setMsg(null); setOcupado(f.id_externo)
    try {
      const s = await req<SugestaoFicha>(`/fichas/${f.id_externo}`)
      // Sem capa (ou com falha nela) a ficha vale do mesmo jeito: a capa é só um extra
      const capa = s.tem_capa ? await reqArquivo(`/fichas/${f.id_externo}/capa`, `capa-${f.id_externo}`).catch(() => null) : null
      aplicar(s, capa); setItens(null)
    } catch (x) { falhar(x) } finally { setOcupado(null) }
  }

  return (
    <div className="preencher">
      <button type="button" className="btn secundario" onClick={buscar} disabled={texto.trim().length < 2 || ocupado !== null}>
        <Icone nome="buscar" />{ocupado === 'busca' ? t('ficha_buscando') : t('ficha_buscar')}
      </button>
      <small>{t('ficha_dica')}</small>
      <Erro texto={msg} />
      {itens?.length === 0 && <small>{t('ficha_nada')}</small>}
      {itens && itens.length > 0 && (
        <ul className="sugestoes">{itens.map((f) => (
          <li key={f.id_externo}>
            <button type="button" onClick={() => escolher(f)} disabled={ocupado !== null} aria-busy={ocupado === f.id_externo}>
              {f.capa_url ? <img src={f.capa_url} alt="" loading="lazy" referrerPolicy="no-referrer" /> : <span className="sem-miniatura" />}
              <span>{f.nome}</span>{f.ano && <small>{f.ano}</small>}
            </button>
          </li>))}
        </ul>)}
    </div>
  )
}

// ---------- cadastrar / editar ----------
export function FormJogo() {
  const { id } = useParams()
  const editando = Boolean(id)
  const { t, erro } = useIdioma()
  const nav = useNavigate()
  const refs = useReferencias()
  const [msg, setMsg] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)
  const [c, setC] = useState({ nome: '', ano: '', historia: '', genero_id: '', faixa_etaria_id: '' })
  const [consoles, setConsoles] = useState<number[]>([])
  const [arquivo, setArquivo] = useState<File | null>(null)
  const [capaAtual, setCapaAtual] = useState<string | null>(null)

  useEffect(() => {
    if (!id) return
    req<Jogo>(`/jogos/${id}`).then((j) => {
      setC({ nome: j.nome, ano: String(j.ano), historia: j.historia ?? '', genero_id: String(j.genero.id), faixa_etaria_id: String(j.faixa_etaria.id) })
      setConsoles(j.consoles.map((x) => x.id)); setCapaAtual(capaUrl(j))
    }).catch((x) => setMsg(x instanceof ApiErro ? erro(x.codigo, x.message) : String(x)))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  // Prévia do arquivo escolhido; o endereço temporário é liberado ao trocar de arquivo
  const previaLocal = useMemo(() => (arquivo ? URL.createObjectURL(arquivo) : null), [arquivo])
  useEffect(() => () => { if (previaLocal) URL.revokeObjectURL(previaLocal) }, [previaLocal])
  const previa = previaLocal ?? capaAtual

  const enviar = async (e: FormEvent) => {
    e.preventDefault()
    setMsg(null); setEnviando(true)
    const dados = new FormData()
    dados.set('nome', c.nome); dados.set('ano', c.ano); dados.set('genero_id', c.genero_id)
    dados.set('faixa_etaria_id', c.faixa_etaria_id); dados.set('historia', c.historia)
    consoles.forEach((x) => dados.append('console_ids', String(x)))
    if (arquivo) dados.set('capa', arquivo)
    try {
      const salvo = await req<Jogo>(editando ? `/jogos/${id}` : '/jogos', { method: editando ? 'PUT' : 'POST', body: dados })
      nav(`/jogos/${salvo.id}`)
    } catch (x) {
      setMsg(x instanceof ApiErro ? erro(x.codigo, x.message) : String(x))
    } finally { setEnviando(false) }
  }
  const alternar = (cid: number) => setConsoles(consoles.includes(cid) ? consoles.filter((x) => x !== cid) : [...consoles, cid])
  // Só troca o que a base externa trouxe; o que ela não sabe continua como o usuário deixou
  const [origemFicha, setOrigemFicha] = useState<string | null>(null)
  const aplicarFicha = (s: SugestaoFicha, capa: File | null) => {
    setC((atual) => ({
      nome: s.nome || atual.nome,
      ano: s.ano ? String(s.ano) : atual.ano,
      historia: s.historia ?? atual.historia,
      genero_id: s.genero_id ? String(s.genero_id) : atual.genero_id,
      faixa_etaria_id: s.faixa_etaria_id ? String(s.faixa_etaria_id) : atual.faixa_etaria_id,
    }))
    if (s.console_ids.length) setConsoles(s.console_ids)
    if (capa) setArquivo(capa)
    setOrigemFicha(s.origem)
  }

  return (
    <div className="surge">
      <Link className="voltar" to={editando ? `/jogos/${id}` : '/jogos'}>◀ {t('voltar')}</Link>
      <Cabecalho kicker={t(editando ? 'kicker_editar' : 'kicker_novo')} titulo={editando ? (c.nome || t('editar_jogo')) : t('novo_jogo')} />
      <form className="form-jogo" onSubmit={enviar}>
        <div>
          <label className="soltar-capa">
            <span className="visualmente-oculto">{t('capa')}</span>
            {previa ? <img className="capa" src={previa} alt="" /> : <SemCapa />}
            <span className="troca" aria-hidden>{previa ? t('capa_trocar') : t('capa_escolher')}</span>
            <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setArquivo(e.target.files?.[0] ?? null)} />
          </label>
          <p className="dica-capa">{t('capa_dica')}</p>
        </div>
        <Janela titulo={t('janela_jogo')}>
          <div className="formulario">
            <label>{t('nome')}<input value={c.nome} onChange={(e) => setC({ ...c, nome: e.target.value })} required maxLength={120} autoFocus /></label>
            <PreencherFicha texto={c.nome} aplicar={aplicarFicha} />
            {origemFicha && <p className="aviso-ficha" role="status">{t('ficha_preenchida')} <strong>{origemFicha}</strong>. {t('ficha_confira')}</p>}
            <div className="linha">
              <label>{t('ano')}<input type="number" min={1950} max={ANO_MAX} value={c.ano} onChange={(e) => setC({ ...c, ano: e.target.value })} required /></label>
              <label>{t('genero')}<select value={c.genero_id} onChange={(e) => setC({ ...c, genero_id: e.target.value })} required>
                <option value="">{t('escolha')}</option>{refs?.generos.map((g) => <option key={g.id} value={g.id}>{g.nome}</option>)}</select></label>
              <label>{t('faixa')}<select value={c.faixa_etaria_id} onChange={(e) => setC({ ...c, faixa_etaria_id: e.target.value })} required>
                <option value="">{t('escolha')}</option>{refs?.faixas_etarias.map((x) => <option key={x.id} value={x.id}>{x.descricao}</option>)}</select></label>
            </div>
            <fieldset><legend>{t('consoles')}</legend>
              <div className="consoles">{refs?.consoles.map((x) => (
                <label key={x.id} className="ficha"><input type="checkbox" checked={consoles.includes(x.id)} onChange={() => alternar(x.id)} /> {x.nome}</label>))}</div>
            </fieldset>
            <label>{t('historia')}<textarea rows={6} maxLength={5000} value={c.historia} onChange={(e) => setC({ ...c, historia: e.target.value })} /></label>
            <Erro texto={msg} />
            <div className="acoes-form">
              <button className="btn" type="submit" disabled={enviando}><Icone nome="salvar" />{t('salvar')}</button>
              <Link className="btn secundario" to={editando ? `/jogos/${id}` : '/jogos'}><Icone nome="fechar" />{t('cancelar')}</Link>
            </div>
          </div>
        </Janela>
      </form>
    </div>
  )
}

// ---------- detalhe + avaliações ----------
// A chave recria a ficha a cada jogo: sem ela, ir de /jogos/1 para /jogos/2 (voltar/avançar ou URL digitada)
// mantinha o jogo, a nota e o comentário anteriores na tela, inclusive quando o novo jogo não existia.
export function DetalheJogo() {
  const { id } = useParams()
  return <FichaJogo key={id} id={id!} />
}

function FichaJogo({ id }: { id: string }) {
  const { usuario } = useAuth()
  const { t, erro } = useIdioma()
  const [jogo, setJogo] = useState<Jogo | null>(null)
  const [avals, setAvals] = useState<Avaliacao[]>([])
  const [nota, setNota] = useState(0)
  const [comentario, setComentario] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  const [ok, setOk] = useState(false)

  const carregar = useCallback(async () => {
    try {
      const [j, a] = await Promise.all([req<Jogo>(`/jogos/${id}`), req<Avaliacao[]>(`/jogos/${id}/avaliacoes`)])
      setJogo(j); setAvals(a)
      const minha = a.find((x) => x.usuario_id === usuario?.id)
      if (minha) { setNota(minha.nota); setComentario(minha.comentario ?? '') }
    } catch (x) { setMsg(x instanceof ApiErro ? erro(x.codigo, x.message) : String(x)) }
  }, [id, usuario?.id, erro])
  useEffect(() => { carregar() }, [carregar])

  const avaliar = async (e: FormEvent) => {
    e.preventDefault()
    setMsg(null); setOk(false)
    try { await req(`/jogos/${id}/avaliacao`, json('PUT', { nota, comentario })); setOk(true); carregar() }
    catch (x) { setMsg(x instanceof ApiErro ? erro(x.codigo, x.message) : String(x)) }
  }

  if (!jogo) return <><Erro texto={msg} /><p className="aviso">{msg ? '' : t('carregando')}</p></>
  const url = capaUrl(jogo)
  return (
    <div className="surge">
      <Link className="voltar" to="/jogos">◀ {t('voltar')}</Link>
      <section className="detalhe">
        {url && <div className="detalhe-fundo" style={{ backgroundImage: `url("${url}")` }} aria-hidden />}
        <Capa jogo={jogo} />
        <div>
          <p className="kicker">{t('kicker_detalhe')}</p>
          <h1>{jogo.nome} {jogo.excluido && <span className="selo">{t('excluido')}</span>}</h1>
          <p className="meta"><span className="ano">{jogo.ano}</span> {jogo.genero.nome} <span className="faixa">{jogo.faixa_etaria.descricao}</span></p>
          <p className="chips">{jogo.consoles.map((c) => <span key={c.id}>{c.nome}</span>)}</p>
          <div className="media">
            {jogo.nota_media ? <>
              <b>{jogo.nota_media}</b>
              <div><Estrelas nota={jogo.nota_media} /><small>{jogo.total_avaliacoes} {t(jogo.total_avaliacoes === 1 ? 'avaliacao' : 'avaliacoes')}</small></div>
            </> : <small>{t('sem_avaliacao')}</small>}
          </div>
          {jogo.historia && <><h3>{t('historia')}</h3><p className="historia">{jogo.historia}</p></>}
          <p className="autoria">{t('cadastrado_por')} {jogo.cadastrado_por}
            {jogo.alterado_por && <> · {t('alterado_por')} {jogo.alterado_por}</>}
            {jogo.excluido_por && <> · {t('excluido_por')} {jogo.excluido_por}</>}</p>
          {!jogo.excluido && <Link className="btn secundario" to={`/jogos/${jogo.id}/editar`}><Icone nome="editar" />{t('editar')}</Link>}
        </div>
      </section>

      {!jogo.excluido && <JogarNestePc jogoId={jogo.id} />}

      <div className="detalhe-baixo">
        {!jogo.excluido && (
          <Janela titulo={t('janela_avaliar')}>
            <form className="formulario" onSubmit={avaliar}>
              <h2>{t('avaliar')}</h2>
              <div className="nota" role="radiogroup" aria-label={t('sua_nota')}>
                {[1, 2, 3, 4, 5].map((n) => (
                  <button type="button" key={n} role="radio" aria-checked={n === nota} className={n <= nota ? 'ligada' : ''} onClick={() => setNota(n)} aria-label={`${n}/5`}>★</button>))}
              </div>
              <label>{t('comentario')}<textarea rows={3} maxLength={1000} value={comentario} onChange={(e) => setComentario(e.target.value)} /></label>
              <Erro texto={msg} />
              {ok && <p className="ok" role="status">✔ {t('salvo')}</p>}
              <div><button className="btn" type="submit" disabled={nota === 0}><Icone nome="enviar" />{t('enviar_avaliacao')}</button></div>
            </form>
          </Janela>
        )}

        <section className="lista-aval">
          <h2>{t('avaliacoes_titulo')} ({avals.length})</h2>
          {avals.length === 0 ? <div className="vazio"><p>{t('sem_avaliacoes_ainda')}</p></div> : avals.map((a) => (
            <article className="aval" key={a.usuario_id}>
              <Avatar nome={a.usuario} />
              <div className="aval-topo">
                <strong>{a.usuario_id === usuario?.id ? `${a.usuario} (${t('sua_avaliacao')})` : a.usuario}</strong>
                <Estrelas nota={a.nota} />
              </div>
              {a.comentario && <p>{a.comentario}</p>}
            </article>))}
        </section>
      </div>
    </div>
  )
}

// ---------- lançamentos ----------
function CapaLancamento({ url, nome }: { url: string | null; nome: string }) {
  const [falhou, setFalhou] = useState(false)
  return url && !falhou
    ? <img className="capa" src={url} alt={nome} loading="lazy" referrerPolicy="no-referrer" onError={() => setFalhou(true)} />
    : <SemCapa />
}

const HLS_STEAM = /^https:\/\/video\.[a-z]+\.steamstatic\.com\/.+\.m3u8(\?.*)?$/
const tocaHls = () => typeof document !== 'undefined' && document.createElement('video').canPlayType('application/vnd.apple.mpegurl') !== ''

/** Para onde o clique leva quando o trailer não toca aqui dentro: YouTube, página da loja ou busca do trailer. */
function linkExterno(l: Lancamento) {
  if (l.trailer_url?.startsWith('https://www.youtube.com/watch?v=')) return l.trailer_url
  if (l.pagina_url?.startsWith('https://store.steampowered.com/app/')) return l.pagina_url
  return 'https://www.youtube.com/results?search_query=' + encodeURIComponent(`${l.nome} trailer`)
}

/** Janela com o trailer tocando dentro da JogoTeca (streaming HLS da Steam, tocado pelo próprio navegador). */
function PlayerTrailer({ lancamento, fechar }: { lancamento: Lancamento; fechar: () => void }) {
  const { t } = useIdioma()
  const janela = useRef<HTMLDialogElement>(null)
  const video = useRef<HTMLVideoElement>(null)
  const [falhou, setFalhou] = useState(false)
  useEffect(() => {
    const d = janela.current
    if (d && !d.open) d.showModal()
    // autoPlay sozinho nem sempre dispara; play() logo após o clique do usuário é aceito pelo navegador
    video.current?.play().catch(() => {})
  }, [])
  return (
    <dialog ref={janela} className="player-trailer" aria-label={`${t('ver_trailer')}: ${lancamento.nome}`} onClose={fechar}
      onClick={(e) => { if (e.target === janela.current) janela.current?.close() }}>
      <div className="player-barra">
        <strong>{lancamento.nome}</strong>
        <button className="btn fantasma pequeno" type="button" onClick={() => janela.current?.close()} aria-label={t('fechar')}><Icone nome="fechar" /></button>
      </div>
      {falhou
        ? <p className="player-erro">{t('trailer_falhou')}</p>
        : <video ref={video} src={lancamento.trailer_url!} controls autoPlay playsInline poster={lancamento.capa_url ?? undefined} onError={() => setFalhou(true)} />}
      {lancamento.pagina_url && (
        <a className="player-loja" href={linkExterno(lancamento)} target="_blank" rel="noopener noreferrer">{t('abrir_loja')} ↗</a>)}
    </dialog>
  )
}

function CartaoLancamento({ l, selo, abrir }: { l: Lancamento; selo: ReactNode; abrir: (l: Lancamento) => void }) {
  const { t } = useIdioma()
  const conteudo = (
    <>
      <span className="capa-trailer">
        <CapaLancamento url={l.capa_url} nome={l.nome} />
        <span className="play" aria-hidden><span>▶</span>{t('ver_trailer')}</span>
      </span>
      {selo}
      <h2>{l.nome}</h2>
      {l.plataformas && <p className="chips">{l.plataformas.split(', ').map((p) => <span key={p}>{p}</span>)}</p>}
    </>
  )
  const rotulo = `${l.nome}: ${t('ver_trailer')}`
  if (l.trailer_url && HLS_STEAM.test(l.trailer_url) && tocaHls()) {
    return <button type="button" className="lancamento" aria-label={rotulo} onClick={() => abrir(l)}>{conteudo}</button>
  }
  return <a className="lancamento" href={linkExterno(l)} target="_blank" rel="noopener noreferrer" aria-label={rotulo}>{conteudo}</a>
}

export function Lancamentos() {
  const { t, idioma, erro } = useIdioma()
  const [itens, setItens] = useState<Lancamento[] | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [tocando, setTocando] = useState<Lancamento | null>(null)
  useEffect(() => {
    req<Lancamento[]>('/lancamentos').then(setItens)
      .catch((x) => setMsg(x instanceof ApiErro ? erro(x.codigo, x.message) : String(x)))
  }, [erro])
  const origem = itens?.[0]?.origem ?? 'Steam'
  const local = idioma === 'pt' ? 'pt-BR' : 'en-US'
  const seloData = (d: string | null) => {
    if (!d) return <span className="data tbd">{t('data_a_definir')}</span>
    const dia = new Date(d + 'T00:00:00')
    const mes = dia.toLocaleDateString(local, { month: 'short' }).replace('.', '').toUpperCase()
    return (
      <time className="data" dateTime={d} title={dia.toLocaleDateString(local)}>
        <b>{String(dia.getDate()).padStart(2, '0')}</b><small>{mes} {String(dia.getFullYear()).slice(2)}</small>
      </time>
    )
  }
  return (
    <div className="surge">
      <Cabecalho kicker={t('kicker_lancamentos')} titulo={t('lancamentos_titulo')} sub={t('lancamentos_sub')} />
      <Erro texto={msg} />
      {itens === null && !msg && <p className="aviso">{t('carregando')}</p>}
      {itens && itens.length === 0 && <div className="vazio"><p>{t('lancamentos_vazio')}</p></div>}
      <div className="grade lancamentos">
        {itens?.map((l) => <CartaoLancamento key={l.id} l={l} selo={seloData(l.data_lancamento)} abrir={setTocando} />)}
      </div>
      {tocando && <PlayerTrailer key={tocando.id} lancamento={tocando} fechar={() => setTocando(null)} />}
      {itens && itens.length > 0 && <p className="atribuicao">{t('fonte_dados')} <a href={({ RAWG: 'https://rawg.io', Steam: 'https://store.steampowered.com' } as Record<string, string>)[origem] ?? 'https://www.igdb.com'} target="_blank" rel="noreferrer">{origem}</a></p>}
    </div>
  )
}
