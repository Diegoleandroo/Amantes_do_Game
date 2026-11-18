import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ApiErro, json, req } from './api'
import { useAuth } from './auth'
import { Cabecalho, Erro, Icone, Janela } from './componentes'
import { useIdioma } from './i18n'

/** Jogar pelo PC: a API (rodando neste computador) abre o jogo ou o emulador com a ISO/ROM. */

export interface StatusPc { jogar: boolean; motivo: string | null; procurar_arquivo: boolean }
export interface Emulador { id: number; nome: string; caminho: string; argumentos: string }
export interface Instalacao { tipo: 'pc' | 'emulador'; caminho: string; emulador: { id: number; nome: string } | null }
type TipoArquivo = 'jogo' | 'emulador' | 'rom'

// Como cada emulador conhecido recebe o jogo. {rom} vira o caminho da ISO/ROM.
export const MODELOS = [
  { nome: 'PCSX2 (PlayStation 2)', argumentos: '-batch -- {rom}' },
  { nome: 'DuckStation (PlayStation)', argumentos: '-batch -- {rom}' },
  { nome: 'RPCS3 (PlayStation 3)', argumentos: '--no-gui {rom}' },
  { nome: 'PPSSPP (PSP)', argumentos: '{rom}' },
  { nome: 'Dolphin (GameCube / Wii)', argumentos: '-b -e {rom}' },
  { nome: 'Project64 (Nintendo 64)', argumentos: '{rom}' },
  { nome: 'Snes9x (Super Nintendo)', argumentos: '{rom}' },
  { nome: 'mGBA (Game Boy Advance)', argumentos: '{rom}' },
  { nome: 'melonDS (Nintendo DS)', argumentos: '{rom}' },
  { nome: 'Ryujinx (Nintendo Switch)', argumentos: '{rom}' },
  { nome: 'RetroArch', argumentos: '-L cores\\NOME_DO_CORE_libretro.dll {rom}' },
]

const SEM_JOGAR: StatusPc = { jogar: false, motivo: 'erro', procurar_arquivo: false }
const statusPorUsuario = new Map<number, Promise<StatusPc>>()
/** Pergunta à API (uma vez por usuário logado) se este navegador está no mesmo PC e se dá para abrir jogos. */
export function useNestePc(): StatusPc | null {
  const { usuario } = useAuth()
  const [status, setStatus] = useState<StatusPc | null>(null)
  useEffect(() => {
    if (!usuario) { setStatus(SEM_JOGAR); return }
    let pedido = statusPorUsuario.get(usuario.id)
    if (!pedido) {
      pedido = req<StatusPc>('/neste-pc/status').catch(() => { statusPorUsuario.delete(usuario.id); return SEM_JOGAR })
      statusPorUsuario.set(usuario.id, pedido)
    }
    let ativo = true
    pedido.then((s) => { if (ativo) setStatus(s) })
    return () => { ativo = false }
  }, [usuario])
  return status
}

function useMensagem() {
  const { erro } = useIdioma()
  const [msg, setMsg] = useState<string | null>(null)
  const falhou = useCallback((x: unknown) => setMsg(x instanceof ApiErro ? erro(x.codigo, x.message) : String(x)), [erro])
  return { msg, setMsg, falhou }
}

const EXEMPLOS = { jogo: 'caminho_exemplo_jogo', emulador: 'caminho_exemplo_emulador', rom: 'caminho_exemplo_rom' } as const

/** Campo de caminho com o botão "Procurar...", que abre a janela de arquivos do Windows neste PC. */
function CampoArquivo({ rotulo, tipo, valor, mudar, procurar, dica }: {
  rotulo: string; tipo: TipoArquivo; valor: string; mudar: (v: string) => void; procurar: boolean; dica?: string
}) {
  const { t } = useIdioma()
  const [abrindo, setAbrindo] = useState(false)
  const { msg, setMsg, falhou } = useMensagem()
  const procurarArquivo = async () => {
    setMsg(null); setAbrindo(true)
    try {
      const r = await req<{ caminho: string | null }>('/neste-pc/escolher-arquivo', json('POST', { tipo }))
      if (r.caminho) mudar(r.caminho)
    } catch (x) { falhou(x) } finally { setAbrindo(false) }
  }
  return (
    <label>{rotulo}
      <span className="campo-arquivo">
        <input value={valor} onChange={(e) => mudar(e.target.value)} placeholder={t(EXEMPLOS[tipo])}
          spellCheck={false} maxLength={1024} required />
        {procurar && <button type="button" className="btn secundario" onClick={procurarArquivo} disabled={abrindo}>
          <Icone nome="pasta" />{abrindo ? t('procurando') : t('procurar')}</button>}
      </span>
      {abrindo && <small>{t('procurar_dica')}</small>}
      {dica && !abrindo && <small>{dica}</small>}
      <Erro texto={msg} />
    </label>
  )
}

/** Painel da ficha do jogo: botão JOGAR e, na primeira vez, onde o jogo está neste PC. */
export function JogarNestePc({ jogoId }: { jogoId: number }) {
  const { t } = useIdioma()
  const status = useNestePc()
  const [instalacao, setInstalacao] = useState<Instalacao | null | undefined>(undefined)
  const [emuladores, setEmuladores] = useState<Emulador[]>([])
  const [editando, setEditando] = useState(false)
  const [tipo, setTipo] = useState<'pc' | 'emulador'>('pc')
  const [caminho, setCaminho] = useState('')
  const [emuladorId, setEmuladorId] = useState('')
  const [abriu, setAbriu] = useState(false)
  const [ocupado, setOcupado] = useState(false)
  const { msg, setMsg, falhou } = useMensagem()

  useEffect(() => {
    if (!status?.jogar) return
    Promise.all([req<Instalacao | null>(`/jogos/${jogoId}/instalacao`), req<Emulador[]>('/neste-pc/emuladores')])
      .then(([i, e]) => { setInstalacao(i); setEmuladores(e); setEditando(!i) })
      .catch(falhou)
  }, [status?.jogar, jogoId, falhou])

  if (!status) return null
  if (!status.jogar) {
    return status.motivo === 'somente_neste_pc'
      ? <Janela titulo={t('janela_jogar')}><p className="sub">{t('jogar_so_neste_pc')}</p></Janela>
      : null
  }
  if (instalacao === undefined) return null

  const comecarEdicao = () => {
    setTipo(instalacao?.tipo ?? 'pc'); setCaminho(instalacao?.caminho ?? '')
    setEmuladorId(String(instalacao?.emulador?.id ?? emuladores[0]?.id ?? '')); setMsg(null); setEditando(true)
  }
  const salvar = async (e: FormEvent) => {
    e.preventDefault()
    setMsg(null); setOcupado(true)
    try {
      const corpo = { tipo, caminho, emulador_id: tipo === 'emulador' && emuladorId ? Number(emuladorId) : null }
      setInstalacao(await req<Instalacao>(`/jogos/${jogoId}/instalacao`, json('PUT', corpo)))
      setEditando(false)
    } catch (x) { falhou(x) } finally { setOcupado(false) }
  }
  const jogar = async () => {
    setMsg(null); setAbriu(false); setOcupado(true)
    try { await req(`/jogos/${jogoId}/jogar`, { method: 'POST' }); setAbriu(true) }
    catch (x) { falhou(x) } finally { setOcupado(false) }
  }
  const remover = async () => {
    setOcupado(true)
    try { await req(`/jogos/${jogoId}/instalacao`, { method: 'DELETE' }); setInstalacao(null); setCaminho(''); setEditando(true) }
    catch (x) { falhou(x) } finally { setOcupado(false) }
  }

  return (
    <Janela titulo={t('janela_jogar')} className="jogar-pc">
      {!editando && instalacao ? (
        <div className="jogar-pronto">
          <button className="btn jogar-botao" type="button" onClick={jogar} disabled={ocupado}>
            <Icone nome="entrar" />{ocupado ? t('abrindo') : t('jogar')}</button>
          <div className="jogar-info">
            <small>{instalacao.tipo === 'pc' ? t('tipo_pc') : `${t('tipo_emulador')}: ${instalacao.emulador?.nome ?? '?'}`}</small>
            <code title={instalacao.caminho}>{instalacao.caminho}</code>
            {abriu && <p className="ok" role="status">✔ {t('jogo_aberto')}</p>}
            <Erro texto={msg} />
            <div className="botoes">
              <button className="btn secundario pequeno" type="button" onClick={comecarEdicao}><Icone nome="editar" />{t('alterar')}</button>
              <button className="btn perigo pequeno" type="button" onClick={remover} disabled={ocupado}><Icone nome="fechar" />{t('desvincular')}</button>
            </div>
          </div>
        </div>
      ) : (
        <form className="formulario" onSubmit={salvar}>
          <h2>{t('jogar_titulo')}</h2>
          <p className="sub">{t('jogar_explicacao')}</p>
          <div className="escolha-tipo" role="radiogroup" aria-label={t('jogar_titulo')}>
            {(['pc', 'emulador'] as const).map((op) => (
              <button key={op} type="button" role="radio" aria-checked={tipo === op} className={tipo === op ? 'ativo' : ''}
                onClick={() => { setTipo(op); setCaminho(''); if (op === 'emulador' && !emuladorId && emuladores[0]) setEmuladorId(String(emuladores[0].id)) }}>
                <b>{op === 'pc' ? '🖥️' : '💿'}</b>{t(op === 'pc' ? 'tipo_pc' : 'tipo_emulador')}
              </button>))}
          </div>
          {tipo === 'pc' ? (
            <CampoArquivo rotulo={t('caminho_jogo')} tipo="jogo" valor={caminho} mudar={setCaminho}
              procurar={status.procurar_arquivo} dica={t('caminho_jogo_dica')} />
          ) : emuladores.length === 0 ? (
            <p className="aviso-emulador">{t('sem_emuladores')} <Link to="/emuladores">{t('cadastrar_emulador')} →</Link></p>
          ) : (<>
            <label>{t('emulador')}
              <select value={emuladorId} onChange={(e) => setEmuladorId(e.target.value)} required>
                {emuladores.map((e) => <option key={e.id} value={e.id}>{e.nome}</option>)}
              </select>
              <small><Link to="/emuladores">{t('gerenciar_emuladores')}</Link></small>
            </label>
            <CampoArquivo rotulo={t('caminho_rom')} tipo="rom" valor={caminho} mudar={setCaminho}
              procurar={status.procurar_arquivo} dica={t('caminho_rom_dica')} />
          </>)}
          <Erro texto={msg} />
          <div className="botoes">
            <button className="btn" type="submit" disabled={ocupado || !caminho || (tipo === 'emulador' && !emuladorId)}>
              <Icone nome="salvar" />{t('salvar')}</button>
            {instalacao && <button className="btn secundario" type="button" onClick={() => setEditando(false)}>{t('cancelar')}</button>}
          </div>
        </form>
      )}
    </Janela>
  )
}

/** Botão "▶" do cartucho na lista: abre direto o jogo já ligado a este PC. */
export function BotaoJogarRapido({ jogoId, nome }: { jogoId: number; nome: string }) {
  const { t } = useIdioma()
  const [estado, setEstado] = useState<'parado' | 'abrindo' | 'ok' | 'erro'>('parado')
  const jogar = async () => {
    setEstado('abrindo')
    try { await req(`/jogos/${jogoId}/jogar`, { method: 'POST' }); setEstado('ok') }
    catch { setEstado('erro') }
    setTimeout(() => setEstado('parado'), 2500)
  }
  return (
    <button type="button" className={'jogar-rapido ' + estado} onClick={jogar} disabled={estado === 'abrindo'}
      aria-label={`${t('jogar')}: ${nome}`} title={estado === 'erro' ? t('jogar_falhou') : t('jogar')}>
      {estado === 'ok' ? '✔' : estado === 'erro' ? '!' : '▶'}
    </button>
  )
}

/** Ids dos jogos já ligados a este PC (para o botão ▶ na lista). */
export function useJogosInstalados(): Set<number> {
  const status = useNestePc()
  const [ids, setIds] = useState<Set<number>>(new Set())
  useEffect(() => {
    if (status?.jogar) req<number[]>('/neste-pc/instalados').then((l) => setIds(new Set(l))).catch(() => {})
  }, [status?.jogar])
  return ids
}

const VAZIO = { nome: '', caminho: '', argumentos: '' }

/** Página dos emuladores instalados neste PC. */
export function Emuladores() {
  const { t } = useIdioma()
  const status = useNestePc()
  const [lista, setLista] = useState<Emulador[] | null>(null)
  const [form, setForm] = useState(VAZIO)
  const [editandoId, setEditandoId] = useState<number | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const { msg, setMsg, falhou } = useMensagem()
  const carregar = useCallback(() => { req<Emulador[]>('/neste-pc/emuladores').then(setLista).catch(falhou) }, [falhou])
  useEffect(() => { if (status?.jogar) carregar() }, [status?.jogar, carregar])

  if (!status) return <p className="aviso">{t('carregando')}</p>
  if (!status.jogar) return <><Cabecalho kicker={t('kicker_emuladores')} titulo={t('emuladores_titulo')} /><p className="aviso">{t('jogar_so_neste_pc')}</p></>

  const usarModelo = (nome: string) => {
    const m = MODELOS.find((x) => x.nome === nome)
    setForm((f) => ({ ...f, nome, argumentos: m ? m.argumentos : f.argumentos }))
  }
  const salvar = async (e: FormEvent) => {
    e.preventDefault()
    setMsg(null); setOcupado(true)
    try {
      await req(editandoId ? `/neste-pc/emuladores/${editandoId}` : '/neste-pc/emuladores', json(editandoId ? 'PUT' : 'POST', form))
      setForm(VAZIO); setEditandoId(null); carregar()
    } catch (x) { falhou(x) } finally { setOcupado(false) }
  }
  const remover = async (id: number) => {
    setMsg(null)
    try { await req(`/neste-pc/emuladores/${id}`, { method: 'DELETE' }); carregar() } catch (x) { falhou(x) }
  }

  return (
    <div className="surge">
      <Cabecalho kicker={t('kicker_emuladores')} titulo={t('emuladores_titulo')} sub={t('emuladores_sub')} />
      <div className="emuladores">
        <Janela titulo={t('janela_emulador')}>
          <form className="formulario" onSubmit={salvar}>
            <h2>{editandoId ? t('editar_emulador') : t('novo_emulador')}</h2>
            <label>{t('nome')}
              <input list="modelos-emulador" value={form.nome} onChange={(e) => usarModelo(e.target.value)} maxLength={80} required
                placeholder="PCSX2 (PlayStation 2)" />
              <datalist id="modelos-emulador">{MODELOS.map((m) => <option key={m.nome} value={m.nome} />)}</datalist>
              <small>{t('emulador_modelo_dica')}</small>
            </label>
            <CampoArquivo rotulo={t('caminho_emulador')} tipo="emulador" valor={form.caminho}
              mudar={(caminho) => setForm((f) => ({ ...f, caminho }))} procurar={status.procurar_arquivo} />
            <label>{t('argumentos')}
              <input value={form.argumentos} onChange={(e) => setForm((f) => ({ ...f, argumentos: e.target.value }))}
                maxLength={300} spellCheck={false} placeholder="{rom}" />
              <small>{t('argumentos_dica')}</small>
            </label>
            <Erro texto={msg} />
            <div className="botoes">
              <button className="btn" type="submit" disabled={ocupado}><Icone nome="salvar" />{t('salvar')}</button>
              {editandoId && <button className="btn secundario" type="button" onClick={() => { setEditandoId(null); setForm(VAZIO) }}>{t('cancelar')}</button>}
            </div>
          </form>
        </Janela>
        <section className="lista-emuladores">
          <h2>{t('seus_emuladores')} ({lista?.length ?? 0})</h2>
          {lista?.length === 0 && <div className="vazio"><p>{t('sem_emuladores')}</p></div>}
          {lista?.map((e) => (
            <article className="emulador" key={e.id}>
              <span className="emulador-icone" aria-hidden>💿</span>
              <div>
                <strong>{e.nome}</strong>
                <code title={e.caminho}>{e.caminho}</code>
                {e.argumentos && <small>{t('argumentos')}: <code>{e.argumentos}</code></small>}
              </div>
              <div className="botoes">
                <button className="btn secundario pequeno" type="button" aria-label={`${t('editar')}: ${e.nome}`}
                  onClick={() => { setEditandoId(e.id); setForm({ nome: e.nome, caminho: e.caminho, argumentos: e.argumentos }); setMsg(null) }}>
                  <Icone nome="editar" />{t('editar')}</button>
                <button className="btn perigo pequeno" type="button" aria-label={`${t('excluir')}: ${e.nome}`} onClick={() => remover(e.id)}>
                  <Icone nome="excluir" />{t('excluir')}</button>
              </div>
            </article>))}
        </section>
      </div>
    </div>
  )
}
