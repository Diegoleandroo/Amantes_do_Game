export const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export interface Usuario { id: number; nome: string; email: string; idioma: 'pt' | 'en'; foto_url: string | null }
export interface Genero { id: number; nome: string }
export interface Faixa { id: number; descricao: string }
export interface Console { id: number; nome: string }
export interface Referencias { generos: Genero[]; faixas_etarias: Faixa[]; consoles: Console[] }
export interface Jogo {
  id: number; nome: string; ano: number; historia: string | null; capa_url: string | null
  genero: Genero; faixa_etaria: { id: number; descricao: string }; consoles: Console[]
  cadastrado_por: string; cadastrado_em: string | null; alterado_por: string | null
  excluido: boolean; excluido_em: string | null; excluido_por: string | null
  nota_media: number | null; total_avaliacoes: number
}
export interface Avaliacao { usuario_id: number; usuario: string; nota: number; comentario: string | null; criada_em: string | null }
export interface FichaResumo { id_externo: number; nome: string; ano: number | null; capa_url: string | null }
export interface SugestaoFicha {
  id_externo: number; origem: string; nome: string; ano: number | null; genero_id: number | null
  faixa_etaria_id: number | null; console_ids: number[]; historia: string | null; tem_capa: boolean
}
export interface Lancamento { id: number; nome: string; capa_url: string | null; trailer_url: string | null; pagina_url: string | null; plataformas: string; origem: string; data_lancamento: string | null; atualizado_em: string | null }

export class ApiErro extends Error {
  status: number
  codigo: string
  constructor(status: number, codigo: string, mensagem: string) {
    super(mensagem)
    this.status = status
    this.codigo = codigo
  }
}

/** Faz o pedido; qualquer resposta de erro vira ApiErro com o código estável da API. */
async function chamar(caminho: string, opcoes: RequestInit = {}): Promise<Response> {
  let resposta: Response
  try {
    resposta = await fetch(API + caminho, { credentials: 'include', ...opcoes })
  } catch {
    throw new ApiErro(0, 'sem_conexao', 'Sem conexão com a API.')
  }
  if (!resposta.ok) {
    const corpo = await resposta.json().catch(() => null)
    const detalhe = typeof corpo?.detalhe === 'string' ? corpo.detalhe : 'Erro inesperado.'
    throw new ApiErro(resposta.status, corpo?.codigo ?? 'erro', detalhe)
  }
  return resposta
}

export async function req<T>(caminho: string, opcoes: RequestInit = {}): Promise<T> {
  const resposta = await chamar(caminho, opcoes)
  if (resposta.status === 204) return null as T
  return (await resposta.json().catch(() => null)) as T
}

/** Baixa um arquivo da API (ex.: a capa sugerida) já como File, pronto para ir num FormData. */
export async function reqArquivo(caminho: string, nome: string): Promise<File> {
  const blob = await (await chamar(caminho)).blob()
  const extensao = blob.type.split('/')[1]?.replace('jpeg', 'jpg') || 'img'
  return new File([blob], `${nome}.${extensao}`, { type: blob.type })
}

export const json = (metodo: string, dados: unknown): RequestInit => ({
  method: metodo,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(dados),
})

export const capaUrl = (j: { capa_url: string | null }) => (j.capa_url ? API + j.capa_url : null)
export const fotoUrl = (u: { foto_url: string | null }) => (u.foto_url ? API + u.foto_url : null)
