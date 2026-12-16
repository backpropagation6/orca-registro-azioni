// Contratto pannello <-> worker, dichiarato una volta: src/panel.tsx e src/worker.ts lo leggono.
export const MAX_RICERCA = 500
export const periodi = ['24h', '7d', '30d', 'all'] as const
export type Periodo = typeof periodi[number]
export function periodoValido(v: unknown): v is Periodo {
  return periodi.some((p) => p === v)
}

export interface Ambito {
  value: string
  label: string
}

export interface FiltriTimeline {
  progetto?: string
  workspace?: string
  agente?: string
  esito?: string
  soloProblemi?: boolean
  ricerca?: string
  periodo?: Periodo
  pagina?: number
  lingua?: LinguaUi
}

/** Una riga della timeline (ts_locale = ora del fuso di sistema, calcolata dal worker). */
export interface Riga {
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

export interface RispostaTimeline {
  ok: true
  /** Le più recenti per prime, al massimo `limite`. */
  righe: Riga[]
  /** Quante azioni passano i filtri nella finestra (può superare righe.length). */
  totale: number
  /** Quante azioni ci sono nella finestra dopo la ricerca, prima dei filtri agente ed esito. */
  totaleFinestra: number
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

declare module 'orca' {
  interface PluginRequests {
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
