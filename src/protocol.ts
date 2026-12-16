// Contratto pannello <-> worker, dichiarato una volta: src/panel.tsx e src/worker.ts lo leggono.
export const MAX_RICERCA = 500
export const periodi = ['24h', '7d', '30d', 'all', 'custom'] as const
export type Periodo = typeof periodi[number]
export function periodoValido(v: unknown): v is Periodo {
  return periodi.some((p) => p === v)
}

export interface Intervallo {
  inizio: string
  fine: string
}

export function minutoLocale(d: Date): string {
  const due = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${due(d.getMonth() + 1)}-${due(d.getDate())} ${due(d.getHours())}:${due(d.getMinutes())}`
}

// Round-trip to reject impossible dates and minutes skipped by the local DST transition.
function istante(v: unknown): number {
  if (typeof v !== 'string' || !/^[1-9]\d{3}-\d\d-\d\d \d\d:\d\d$/.test(v)) return NaN
  const d = new Date(v.replace(' ', 'T') + ':00')
  return minutoLocale(d) === v ? d.getTime() : NaN
}

export function estremi(v: unknown) {
  if (!v || typeof v !== 'object' || Array.isArray(v)) return null
  const { inizio, fine } = v as Intervallo
  const a = istante(inizio)
  const b = istante(fine)
  if (!(a <= b) || new Date(b + 60000).getUTCFullYear() > 9999) return null
  return { da: new Date(a).toISOString(), finoEscluso: new Date(b + 60000).toISOString() }
}

export interface Ambito {
  value: string
  label: string
}

export interface FiltriTimeline {
  grafico?: boolean
  progetto?: string
  workspace?: string
  agente?: string
  esito?: string
  soloProblemi?: boolean
  ricerca?: string
  periodo?: Periodo
  intervallo?: Intervallo
  pagina?: number
  lingua?: LinguaUi
}

/** Una riga della timeline (ts_locale = ora del fuso di sistema, calcolata dal worker). */
export interface Riga {
  madre?: string
  delegata?: boolean
  delegante?: boolean
  id: number
  ts: string
  ts_locale: string
  agente: string
  strumento: string
  bersaglio: string
  url: string
  esito: string
}

/** Una riga di «chi ha aperto»: l'azione e la provenienza dell'URL. */
export interface RigaApertura {
  id: number
  ts_locale: string
  agente: string
  titolo: string
  strumento: string
  url: string
  esito: string
  prov_tipo: string
  prov_descr: string
  prov_ts_locale: string
}

/** Un URL aperto da un'azione, con la provenienza (dettaglio). */
export interface UrlAperto {
  url: string
  esito: string
  prov_tipo: string
  prov_descr: string
  prov_ts_locale: string
}

export interface PassoDelega {
  id: number
  agente: string
  strumento: string
  ts_locale: string
  esito: string
}

export interface Deleghe {
  origine: PassoDelega[]
  figlie: PassoDelega[]
  pagina: number
  totale: number
  limite: number
}

/** Un'azione per intero: il dettaglio che il pannello apre al tocco di una riga. */
export interface Azione {
  progetto?: string
  workspace?: string
  deleghe?: Deleghe
  id: number
  ts: string
  ts_locale: string
  agente: string
  runtime: string
  sessione: string
  titolo: string
  strumento: string
  /** Intero fino a 20.000 caratteri; `bersaglioTagliato` dice se c'era di più. */
  bersaglio: string
  bersaglioTagliato: boolean
  url: string
  esito: string
  urls: UrlAperto[]
}

export interface RispostaAzione {
  ok: true
  azione: Azione
}

/** Percorsi che il pannello accorcia: `casa` diventa `~`, i `rimuovi` spariscono. Letti dal worker, mai fissi nel pannello. */
export interface PrefissiPercorso {
  casa: string
  rimuovi: string[]
}

/** Lingua dell'interfaccia (da `env.locale` di Orca): il worker la usa per i messaggi d'errore. */
export type LinguaUi = 'it' | 'en'

export type Errore = { ok: false; errore: string }

export interface StatisticaAgente {
  agente: string
  totale: number
  problemi: number
  esiti: Record<string, number>
}

export interface RispostaTimeline {
  grafico?: { da: number; fino: number; barre: { totale: number; problemi: number }[] }
  ok: true
  /** Le più recenti per prime, al massimo `limite`. */
  righe: Riga[]
  /** Quante azioni passano i filtri nella finestra (può superare righe.length). */
  totale: number
  /** Quante azioni ci sono nella finestra dopo la ricerca, prima dei filtri agente ed esito. */
  totaleFinestra: number
  /** Same scope as totaleFinestra, across all pages, agents and outcomes. */
  statistiche?: StatisticaAgente[]
  limite: number
  progetti?: Ambito[]
  workspace?: Ambito[]
  agenti: string[]
  esiti: string[]
  /** Azioni per esito nella finestra, con il solo filtro agente; vuoto o assente = `senza-esito`. */
  conteggi: Record<string, number>
  /** Data di oggi nel fuso di sistema, `AAAA-MM-GG`: il pannello scrive l'ora senza data e «ieri» per il giorno prima. */
  oggi: string
  /** Prefissi di percorso da togliere dai bersagli: la cartella home dell'utente e quelli dell'impostazione `stripPrefixes`. */
  prefissi?: PrefissiPercorso
  /** ISO UTC dell'inizio della finestra, null per tutto lo storico. */
  da: string | null
  finoEscluso?: string
  pagina?: number
  generatoAl: string
}

export interface RispostaApertura {
  ok: true
  /** Le più recenti per prime, al massimo 50. */
  righe: RigaApertura[]
  /** true se oltre le 50 mostrate ce ne sono altre (review Codex 9 dic, R7). */
  troncato: boolean
  /** true se la ricerca si è fermata al limite di lavoro: le azioni più vecchie non sono state esaminate. */
  parziale?: boolean
  prefissi?: PrefissiPercorso
}

export type Formato = 'csv' | 'json'
export type Parte = { ok: true; dati: string; totale: number; prossimo?: string }

declare module 'orca' {
  interface PluginRequests {
    'registro.esporta': {
      input: FiltriTimeline & { formato: Formato; generatoAl: string }
      output: Parte | Errore
    }
    'registro.parte': {
      input: { token: string; lingua?: LinguaUi }
      output: Parte | Errore
    }
    /** Timeline del periodo scelto, filtri applicati prima del taglio. Sola lettura. */
    'registro.timeline': {
      /** `soloProblemi`: ogni esito diverso da `ok`, anche vuoto o assente. */
      input: FiltriTimeline
      output: RispostaTimeline | Errore
    }
    /** Un'azione per intero (dettaglio di una riga). Sola lettura. */
    'registro.azione': {
      input: { id: number; pagina?: number; lingua?: LinguaUi }
      output: RispostaAzione | Errore
    }
    /** Azioni che hanno aperto un URL, con la provenienza. Sola lettura. */
    'registro.chiHaAperto': {
      input: { url: string; lingua?: LinguaUi }
      output: RispostaApertura | Errore
    }
  }
}
