// Worker del plugin: legge il registro azioni in SOLA LETTURA e risponde al pannello.
//
// Accesso: nessuna capability oltre a `settings:own` (il percorso del database). Il database
// si apre con `node:sqlite` in `readOnly` più `PRAGMA query_only`; non si lancia nessun processo,
// non c'è rete, non si scrive nulla. Le query sono la copia, in TypeScript, di quelle di
// collector/ingest.py (lo schema del database): se lì cambia lo schema, va aggiornato anche qui.
import type { OrcaWorkerApi } from 'orca/worker'
import { estremi, MAX_RICERCA, periodoValido, type FiltriTimeline } from './protocol'
import { senzaPrefissi } from './paths'
import type { StatisticaAgente, Formato, Parte, Deleghe, PassoDelega, Azione, Errore, PrefissiPercorso, Riga, RigaApertura, RispostaTimeline } from './protocol'
import { type Lingua, linguaDa, linguaValida, testi } from './testi'

export const DB_PREDEFINITO = '~/.local/state/registro-azioni/azioni.db'
export const LIMITE_RIGHE = 200
export const FINESTRA_MS = 24 * 3600 * 1000
const MAX_FILTRO = 200
const MAX_URL = 2000
const MAX_APERTURE = 50
export const MAX_BERSAGLIO = 20000
/** Come il pannello chiama un esito vuoto o assente nei conteggi. */
export const SENZA_ESITO = 'senza-esito'

// Specificatori in variabile: niente tipi di Node nel progetto, e il modulo si carica solo qui.
const MOD_SQLITE = 'node:sqlite'
const MOD_FS = 'node:fs'
const MOD_OS = 'node:os'

interface Stmt {
  iterate(...params: unknown[]): Iterable<Record<string, unknown>>
  all(...params: unknown[]): Record<string, unknown>[]
  get(...params: unknown[]): Record<string, unknown> | undefined
}
export interface Db {
  function(name: string, fn: (folder: unknown, orca: unknown) => number): void
  prepare(sql: string): Stmt
  exec(sql: string): void
  close(): void
}

/** Lingua dei messaggi quando il pannello non ne manda una (richiesta diretta, senza interfaccia). */
const LINGUA_PREDEFINITA: Lingua = linguaDa(undefined)
const MAX_PREFISSI = 20
const MAX_LUNGHEZZA_PREFISSO = 300

/** Errore con un messaggio già leggibile per chi guarda il pannello. */
class ErroreRegistro extends Error {}

function msg(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

async function espandi(percorso: string): Promise<string> {
  if (percorso === '~' || percorso.startsWith('~/')) {
    const os = await import(MOD_OS)
    return os.homedir() + percorso.slice(1)
  }
  return percorso
}

export async function apriDb(percorsoImpostato: string, lingua: Lingua = LINGUA_PREDEFINITA): Promise<Db> {
  const T = testi(lingua)
  const percorso = await espandi(percorsoImpostato)
  const fs = await import(MOD_FS)
  if (!fs.existsSync(percorso)) {
    throw new ErroreRegistro(T.dbAssente(percorso))
  }
  let sqlite: { DatabaseSync: new (p: string, o: object) => Db }
  try {
    sqlite = await import(MOD_SQLITE)
  } catch (e) {
    throw new ErroreRegistro(T.sqliteNonDisponibile(msg(e)))
  }
  try {
    const db = new sqlite.DatabaseSync(percorso, { readOnly: true, timeout: 5000 })
    db.exec('PRAGMA query_only = ON')
    return db
  } catch (e) {
    throw new ErroreRegistro(T.dbIllegibile(percorso, msg(e)))
  }
}

// `sv-SE` dà `AAAA-MM-GG HH:MM:SS`. Senza `timeZone` vale il fuso del computer; un fuso esplicito
// serve ai test. Un formattatore per fuso, creato alla prima richiesta.
const FORMATI_ORA = new Map<string, Intl.DateTimeFormat>()

function formatoOra(fuso: string | undefined): Intl.DateTimeFormat {
  const chiave = fuso ?? ''
  let f = FORMATI_ORA.get(chiave)
  if (!f) {
    f = new Intl.DateTimeFormat('sv-SE', {
      ...(fuso ? { timeZone: fuso } : {}),
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hourCycle: 'h23'
    })
    FORMATI_ORA.set(chiave, f)
  }
  return f
}

/** UTC ISO -> ora locale `AAAA-MM-GG HH:MM:SS` (fuso del computer o `fuso`, senza offset). */
export function tsLocale(ts: unknown, fuso?: string): string {
  if (typeof ts !== 'string' || !ts) return '?'
  const d = new Date(ts)
  return Number.isNaN(d.getTime()) ? ts : formatoOra(fuso).format(d)
}

/** Forma di confronto: senza schema e senza `/` finale (come chiave_url di collector/lib/bersaglio.py). */
export function chiaveUrl(u: string): string {
  return u
    .trim()
    .replace(/^[A-Za-z][A-Za-z0-9+.-]{0,20}:\/\//, '')
    .replace(/\/+$/, '')
}

/**
 * Host di `chiaveUrl(u)` con le etichette in ordine inverso (`https://a.x.it/p` -> `it.x.a`); '' se manca.
 * Deve coincidere con `host_inverso` in `collector/lib/bersaglio.py`, che lo salva in `azioni_url.host_inv`.
 */
export function hostInverso(u: string): string {
  const h = chiaveUrl(u).split(/[/?#]/, 1)[0]
  return h ? h.split('.').reverse().join('.') : ''
}

function likeEscape(s: string): string {
  return '%' + s.replace(/\\/g, '\\\\').replace(/%/g, '\\%').replace(/_/g, '\\_') + '%'
}

function regexEscape(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

const testo = (v: unknown): string => (v === null || v === undefined ? '' : String(v))

// No filesystem probes. Only the working directory and Orca IDs on this action are evidence.
export function contesto(cartella: unknown, orca: unknown) {
  let ids: unknown[] = []
  if (typeof orca === 'string') {
    try {
      const o = JSON.parse(orca)
      ids = [o?.workspace_id, o?.worktree_id]
    } catch { /* Older records may contain plain text. */ }
  }
  const validi = ids.filter((id): id is string => typeof id === 'string' && !!id.trim() && id.length <= 120)
  const percorsi = validi.map(id => id.replace(/^.*?::(?=\/)/, ''))
  const radice = percorsi.find(path => path.startsWith('/'))
  const cwd = typeof cartella === 'string' ? cartella.replace(/^file:\/\//, '') : ''
  const path = (radice || cwd).replace(/\/+$/, '')
  const id = !radice && validi[0]
  if (!path.startsWith('/') || path.split('/').includes('..')) {
    return { progetto: '', workspace: id ? 'id:' + id : '', nome: '', luogo: id || '' }
  }
  const wt = path.match(/^(.*?)\/orca\/workspaces\/([^/]+)\/([^/]+)/)
  const repo = path.match(/^(.*?)\/code\/([^/]+)/)
  const nome = wt?.[2] ?? repo?.[2] ?? path.split('/').at(-1)!
  const progetto = wt ? wt[1] + '/code/' + nome : repo?.[0] ?? path
  const workspace = id ? 'id:' + id : wt?.[0] ?? repo?.[0] ?? path
  return { progetto, workspace, nome, luogo: id || wt?.[3] || nome }
}

function opzioniAmbito(mappa: Map<string, string>, assente: string) {
  const nomi = new Map<string, number>()
  for (const nome of mappa.values()) nomi.set(nome, (nomi.get(nome) ?? 0) + 1)
  return [...mappa].map(([value, nome]) => ({
    value, label: value === 'unknown' ? assente :
      (nomi.get(nome) ?? 0) > 1 ? nome + ' · ' + value.slice(0, 6) : nome
  })).sort((a, b) => a.label.localeCompare(b.label))
}

// SQLite maintains the raw context keys, including later corrections by the
// collector. Keep all path interpretation and hashing in contesto/ambito.
function contestiIndicizzati(db: Db, periodo: string, limiti: unknown[], where: string, params: unknown[]) {
  if (!db.prepare("SELECT 1 FROM sqlite_master WHERE type='index' AND tbl_name='azioni' AND name='azioni_ambito_ts'").get()) return null
  // A single grouped query costs less than enumerating contexts for small
  // windows. Probe only the time index, never count or search the whole table.
  if (!db.prepare(`SELECT 1 FROM azioni WHERE ${periodo} LIMIT 1 OFFSET 19999`).get(...limiti)) return null
  const from = 'FROM azioni INDEXED BY azioni_ambito_ts'
  // Jump directly to the next distinct key instead of walking every action.
  // NULL sorts first and must be handled separately from a strict > comparison.
  function* valori(col: 'cartella' | 'orca', dir?: unknown): Generator<unknown> {
    const prefix = col === 'orca' ? 'cartella IS ? AND ' : ''
    const args = col === 'orca' ? [dir] : []
    const sql = (cond: string) => `SELECT ${col} AS v ${from} WHERE ${prefix}${cond} ORDER BY ${col} LIMIT 1`
    const next = db.prepare(sql(`${col} > ?`))
    let row = db.prepare(sql('1')).get(...args)
    while (row) {
      yield row.v
      row = row.v === null ? db.prepare(sql(`${col} IS NOT NULL`)).get(...args) : next.get(...args, row.v)
    }
  }
  const exists = db.prepare(`SELECT 1 ${from} WHERE cartella IS ? AND orca IS ? AND ${where} LIMIT 1`)
  const pairs: [unknown, unknown][] = []
  let visited = 0
  for (const dir of valori('cartella')) {
    for (const meta of valori('orca', dir)) {
      // Bound the SQL expression depth and parameter count on unusual databases.
      if (++visited > 400) return null
      if (exists.get(dir, meta, ...params)) pairs.push([dir, meta])
    }
  }
  return pairs
}

// detail=none supports individual trigrams. Quote each one as data. Sampling
// bounds MATCH complexity for long inputs. INSTR below verifies the full literal.
function trigrammi(db: Db, ricerca: string): string | null {
  const chars = Array.from(ricerca)
  if (chars.length < 3 || !db.prepare(
    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='azioni_ricerca'"
  ).get()) return null
  try {
    db.prepare('SELECT rowid FROM azioni_ricerca WHERE azioni_ricerca MATCH ? LIMIT 0').all('"abc"')
  } catch (e) {
    if (/no such (module: fts5|tokenizer: trigram)/i.test(msg(e))) return null
    throw e
  }
  const terms = new Set<string>()
  const last = chars.length - 3
  for (const i of [0, Math.floor(last / 2), last]) {
    terms.add('"' + chars.slice(i, i + 3).join('').replace(/"/g, '""') + '"')
  }
  return [...terms].join(' AND ')
}

function selezione(db: Db, filtri: FiltriTimeline, adesso: Date, digest: (key: string) => string) {
  const periodo = filtri.periodo ?? '24h'
  const giorni = { '24h': 1, '7d': 7, '30d': 30 }
  const limiti = periodo === 'custom' ? estremi(filtri.intervallo) : null
  if (periodo === 'custom' && !limiti) throw new Error(testi(filtri.lingua ?? 'en').dateNonValide)
  const da = periodo === 'all' ? null : periodo === 'custom' ? limiti!.da
    : new Date(adesso.getTime() - giorni[periodo] * FINESTRA_MS).toISOString()
  const w = [da === null ? '1' : 'ts >= ?']
  const p: unknown[] = da === null ? [] : [da]
  if (limiti) {
    w.push('ts < ?')
    p.push(limiti.finoEscluso)
  }

  const periodoSql = w.join(' AND ')
  const parametriPeriodo = [...p]
  const ricerca = filtri.ricerca?.trim()
  // A global posting list can be much larger than a short date range.
  // Prefer the time index whenever the window excludes older or newer rows.
  const intero = !da || (ricerca && !limiti && !db.prepare(
    'SELECT 1 FROM azioni WHERE ts < ? LIMIT 1'
  ).get(da))
  const match = ricerca && intero ? trigrammi(db, ricerca) : null
  const candidati = `id IN (SELECT rowid FROM azioni_ricerca WHERE azioni_ricerca MATCH ?
    UNION ALL SELECT a.id FROM azioni_url u CROSS JOIN azioni a ON a.chiave=u.chiave
    WHERE instr(lower(u.url), lower(?)) > 0)`
  if (ricerca) {
    // INSTR treats %, _ and backslashes literally. EXISTS avoids duplicate actions.
    w.push(`(instr(lower(bersaglio), lower(?)) > 0 OR instr(lower(url), lower(?)) > 0
      OR EXISTS (SELECT 1 FROM azioni_url u WHERE u.chiave = azioni.chiave
                 AND instr(lower(u.url), lower(?)) > 0))`)
    p.push(ricerca, ricerca, ricerca)
  }

  const colonne = new Set(db.prepare('PRAGMA table_info(azioni)').all().map(r => r.name))
  const cartella = colonne.has('cartella') ? 'cartella' : 'NULL'
  const orca = colonne.has('orca') ? 'orca' : 'NULL'
  const progetti = new Map<string, string>()
  const workspace = new Map<string, string>()
  const cache = new Map<string, { progetto: string; workspace: string; nome: string; luogo: string }>()
  function ambito(dir: unknown, meta: unknown) {
    const key = JSON.stringify([dir, meta])
    let a = cache.get(key)
    if (!a) {
      const c = contesto(dir, meta)
      a = {
        ...c,
        progetto: c.progetto ? digest(c.progetto) : 'unknown',
        workspace: c.workspace ? digest(JSON.stringify([c.progetto, c.workspace])) : 'unknown'
      }
      cache.set(key, a)
    }
    return a
  }

  const scoped = filtri.progetto || filtri.workspace
  const pairs = scoped && !match && colonne.has('cartella') && colonne.has('orca')
    ? contestiIndicizzati(db, periodoSql, parametriPeriodo, w.join(' AND '), p) : null
  if (pairs) {
    const condizioni: string[] = []
    for (const [dir, meta] of pairs) {
      const a = ambito(dir, meta)
      progetti.set(a.progetto, a.nome)
      if (filtri.progetto && filtri.progetto !== a.progetto) continue
      workspace.set(a.workspace, a.luogo)
      if (filtri.workspace && filtri.workspace !== a.workspace) continue
      condizioni.push('(cartella IS ? AND orca IS ?)')
      p.push(dir, meta)
    }
    w.push(condizioni.length ? '(' + condizioni.join(' OR ') + ')' : '0')
  }

  // One aggregation for the global totals, filter options and per-agent outcome counts.
  const statistiche = new Map<string, StatisticaAgente>()
  const agenti = new Set<string>()
  const esiti = new Set<string>()
  const conteggi: Record<string, number> = Object.create(null)
  let totaleFinestra = 0
  let totale = 0
  // Indexed filters have already resolved both menus. Only group by agent and
  // outcome here, without sorting the folder and Orca text for every action.
  const condizioniGruppi = match ? [...w, candidati] : w
  const parametriGruppi = match ? [...p, match, ricerca] : p
  // Compute the histogram in the same snapshot and aggregation as the counters.
  // All-time uses the registry's first timestamp, not the first row of this page.
  const fino = limiti ? Date.parse(limiti.finoEscluso) : adesso.getTime()
  const inizio = filtri.grafico ? Date.parse(da ?? testo(db.prepare('SELECT min(ts) AS ts FROM azioni').get()?.ts)) : NaN
  const grafico = Number.isFinite(inizio) && inizio < fino ? {
    da: inizio, fino, barre: Array.from({ length: 36 }, () => ({ totale: 0, problemi: 0 }))
  } : undefined
  const bucket = grafico
    ? ', CAST((round((julianday(ts) - 2440587.5) * 86400000) - ?) * 36.0 / ? AS INTEGER) AS fascia' : ''
  const group = grafico ? ', fascia' : ''
  const bounds = grafico ? [inizio, fino - inizio] : []
  const gruppi = pairs ? db.prepare(
    `SELECT agente, esito, COUNT(*) AS n${bucket} FROM azioni WHERE ${w.join(' AND ')} GROUP BY 1, 2${group}`
  ).all(...bounds, ...p) : db.prepare(
    `SELECT agente, esito, ${cartella} AS dir, ${orca} AS meta, COUNT(*) AS n${bucket}
     FROM azioni WHERE ${condizioniGruppi.join(' AND ')} GROUP BY 1, 2, 3, 4${group}`
  ).all(...bounds, ...parametriGruppi)
  for (const r of gruppi) {
    if (!pairs) {
      const a = ambito(r.dir, r.meta)
      progetti.set(a.progetto, a.nome)
      if (filtri.progetto && filtri.progetto !== a.progetto) continue
      workspace.set(a.workspace, a.luogo)
      if (filtri.workspace && filtri.workspace !== a.workspace) continue
    }
    const agente = testo(r.agente)
    const esito = testo(r.esito)
    const n = Number(r.n)
    totaleFinestra += n
    if (agente) agenti.add(agente)
    if (esito) esiti.add(esito)
    const chiave = esito || SENZA_ESITO
    let stat = statistiche.get(agente)
    if (!stat) {
      stat = { agente, totale: 0, problemi: 0, esiti: Object.create(null) }
      statistiche.set(agente, stat)
    }
    stat.totale += n
    if (chiave !== 'ok') stat.problemi += n
    stat.esiti[chiave] = (stat.esiti[chiave] ?? 0) + n
    if (filtri.agente && agente !== filtri.agente) continue
    if (grafico && r.fascia != null) {
      const barra = grafico.barre[Math.max(0, Math.min(35, Number(r.fascia)))]
      barra.totale += n
      if (chiave !== 'ok') barra.problemi += n
    }
    conteggi[chiave] = (conteggi[chiave] ?? 0) + n
    if (filtri.soloProblemi && chiave === 'ok') continue
    if (!filtri.esito || filtri.esito === chiave) totale += n
  }
  // For a dense result the timestamp index can fetch a page directly.
  // Avoid sorting all matching IDs a second time for the first page.
  if (!totale) {
    w.push('0')
  } else if (match && (totale < 2000 || filtri.pagina)) {
    w.push(candidati)
    p.push(match, ricerca)
  }
  if (scoped && !pairs) {
    db.function('registro_ambito', (dir, meta) => {
      const a = ambito(dir, meta)
      return Number((!filtri.progetto || a.progetto === filtri.progetto) &&
        (!filtri.workspace || a.workspace === filtri.workspace))
    })
    w.push(`registro_ambito(${cartella}, ${orca}) = 1`)
  }
  if (filtri.agente) {
    w.push('agente = ?')
    p.push(filtri.agente)
  }
  // «Problemi»: ogni esito diverso da ok, anche vuoto o assente.
  if (filtri.soloProblemi) w.push(`(esito IS NULL OR esito <> 'ok')`)
  if (filtri.esito === SENZA_ESITO) {
    // Il pulsante «senza-esito» del pannello raccoglie anche gli esiti vuoti o assenti.
    w.push(`(esito IS NULL OR esito = '' OR esito = ?)`)
    p.push(SENZA_ESITO)
  } else if (filtri.esito) {
    w.push('esito = ?')
    p.push(filtri.esito)
  }
  const where = w.join(' AND ')
  return { grafico, where, p, cartella, orca, ambito, agenti, esiti, statistiche, conteggi, totaleFinestra, totale, progetti, workspace, da, limiti }
}

export function timeline(
  db: Db,
  filtri: FiltriTimeline,
  adesso: Date = new Date(),
  fuso?: string,
  digest: (key: string) => string = key => key
): RispostaTimeline {
  const { grafico, where, p, agenti, esiti, statistiche, conteggi, totaleFinestra, totale, progetti, workspace, da, limiti } =
    selezione(db, filtri, adesso, digest)
  const pagina = Math.min(filtri.pagina ?? 0, Math.max(0, Math.ceil(totale / LIMITE_RIGHE) - 1))
  const indicatori = indiceDeleghe(db)
    ? `, (SELECT m.agente FROM deleghe d LEFT JOIN azioni m ON m.chiave=d.madre WHERE d.figlia=azioni.chiave) AS madre,
         EXISTS(SELECT 1 FROM deleghe d WHERE d.figlia=azioni.chiave) AS delegata,
         EXISTS(SELECT 1 FROM deleghe d WHERE d.madre=azioni.chiave) AS delegante`
    : ''
  const righe: Riga[] = db
    .prepare(
      `SELECT id, ts, agente, strumento, substr(bersaglio,1,160) AS bersaglio, url, esito${indicatori}
       FROM azioni WHERE ${where} ORDER BY ts DESC, id DESC LIMIT ? OFFSET ?`
    )
    .all(...p, LIMITE_RIGHE, pagina * LIMITE_RIGHE)
    .map((r) => ({
      id: Number(r.id),
      ...(r.madre ? { madre: testo(r.madre) } : {}),
      ...(r.delegata ? { delegata: true } : {}),
      ...(r.delegante ? { delegante: true } : {}),
      ts: testo(r.ts),
      ts_locale: tsLocale(r.ts, fuso),
      agente: testo(r.agente),
      strumento: testo(r.strumento),
      bersaglio: testo(r.bersaglio),
      url: testo(r.url),
      esito: testo(r.esito)
    }))
  return {
    ok: true,
    righe,
    ...(grafico ? { grafico } : {}),
    totale,
    totaleFinestra,
    limite: LIMITE_RIGHE,
    pagina,
    progetti: opzioniAmbito(progetti, testi(filtri.lingua ?? 'en').senzaProgetto),
    workspace: opzioniAmbito(workspace, testi(filtri.lingua ?? 'en').senzaWorkspace),
    statistiche: [...statistiche.values()].sort((a, b) =>
      b.problemi - a.problemi || b.totale - a.totale || a.agente.localeCompare(b.agente))
      .map(s => ({ ...s, esiti: { ...s.esiti } })),
    agenti: [...agenti].sort(),
    esiti: [...esiti].sort(),
    conteggi: { ...conteggi },
    oggi: tsLocale(adesso.toISOString(), fuso).slice(0, 10),
    da,
    ...(limiti ? { finoEscluso: limiti.finoEscluso } : {}),
    generatoAl: adesso.toISOString()
  }
}

/**
 * Azioni che hanno aperto `url`, dalla più recente. Stessa regola della ricerca per URL del registro:
 * senza schema e senza `/` finale; vale per un sottodominio e per l'URL con query o percorso in
 * più, non per un prefisso a metà parola. NON applica la maschera dei segreti al
 * testo cercato: un URL con token non combacia con quello mascherato salvato nel registro.
 */
/** Lavoro massimo di una ricerca: azioni esaminate per finestra e numero di finestre (50.000 azioni in tutto). */
export const LIMITI_RICERCA = { finestra: 2000, finestreMax: 25 }

export function chiHaAperto(
  db: Db,
  url: string,
  limiti: { finestra: number; finestreMax: number } = LIMITI_RICERCA
): { righe: RigaApertura[]; troncato: boolean; parziale: boolean } {
  // Un host frequente (github.com) ha molti candidati nell'indice, da ordinare per tempo a ogni finestra;
  // la scansione per tempo invece trova le sue 50 aperture più recenti in poche righe. Si prova prima una
  // sola finestra di scansione: se basta (limite di risultati raggiunto, o registro tutto esaminato) è la
  // risposta completa; altrimenti si riparte dall'indice su host, che esamina solo le azioni dell'host.
  const rapida = cercaAperture(db, url, { finestra: limiti.finestra, finestreMax: 1 }, false)
  if (rapida.troncato || !rapida.parziale) return rapida
  return cercaAperture(db, url, limiti, true)
}

function cercaAperture(
  db: Db,
  url: string,
  limiti: { finestra: number; finestreMax: number },
  usaHost: boolean
): { righe: RigaApertura[]; troncato: boolean; parziale: boolean } {
  const k = chiaveUrl(url)
  if (!k) return { righe: [], troncato: false, parziale: false }
  const confine = new RegExp('^(?:[A-Za-z0-9-]+\\.)*' + regexEscape(k) + '(?:[/?#].*)?$', 's')
  const colonne = db.prepare('PRAGMA table_info(azioni_url)').all()
  const haEsito = colonne.some((c) => c.name === 'esito')
  const esitoUrl = haEsito ? 'COALESCE(u.esito, ?)' : '?'
  const like = likeEscape(k)
  // Con la colonna `host_inv` (registri scritti da un raccoglitore recente) i candidati vengono dall'indice
  // su host: l'host cercato e i suoi sottodomini sono un intervallo (`it.x`, poi da `it.x.` a `it.x/`).
  // Le righe con `host_inv` NULL (scritte prima della migrazione o da un altro programma che non conosce
  // la colonna) sono sempre candidate, così nessuna apertura sfugge; l'indice serve anche quelle.
  // È un sovrainsieme di quello che `confine` accetta, che resta il filtro finale. CROSS JOIN fissa
  // l'ordine: prima l'indice su host, poi l'azione per chiave. Senza la colonna: scansione per tempo.
  const inv = hostInverso(k)
  const perHost = usaHost && inv !== '' && colonne.some((c) => c.name === 'host_inv')
  // Il lavoro è limitato in due modi. (1) Paginazione per chiave su (ts, id): ogni finestra riparte dal
  // punto dove è finita la precedente, cercandolo nell'indice su ts, e non rilegge mai righe già viste.
  // (2) Un budget: al massimo `finestra` azioni per finestra e `finestreMax` finestre; finito il budget
  // si restituisce quanto trovato con `parziale: true` (le azioni più vecchie non sono state esaminate).
  // L'ordine è ts decrescente con i NULL in fondo (come SQLite): prima la fase con ts, poi quella senza.
  const finestra = (cond: string) =>
    perHost
      ? db.prepare(
          `SELECT DISTINCT a.id, a.chiave, a.ts, a.agente, a.strumento, a.esito AS esito_azione, a.sessione, 1 AS m
           FROM azioni_url u CROSS JOIN azioni a ON a.chiave = u.chiave
           WHERE (u.host_inv = ? OR (u.host_inv >= ? AND u.host_inv < ?) OR u.host_inv IS NULL) AND ${cond}
           ORDER BY a.ts DESC, a.id DESC LIMIT ?`
        )
      : db.prepare(
          `SELECT a.id, a.chiave, a.ts, a.agente, a.strumento, a.esito AS esito_azione, a.sessione,
                  EXISTS (SELECT 1 FROM azioni_url u WHERE u.chiave = a.chiave AND u.url LIKE ? ESCAPE '\\') AS m
           FROM azioni a WHERE ${cond} ORDER BY a.ts DESC, a.id DESC LIMIT ?`
        )
  const filtro: unknown[] = perHost ? [inv, inv + '.', inv + '/'] : [like]
  const conTs = finestra('a.ts <= ? AND (a.ts < ? OR a.id < ?)')
  const senzaTs = finestra('a.ts IS NULL AND a.id < ?')
  const titolo = db.prepare('SELECT titolo FROM sessioni WHERE sessione = ?')
  const urlsDi = db.prepare(
    `SELECT u.url, ${esitoUrl} AS esito, u.prov_tipo, u.prov_descr, u.prov_ts
     FROM azioni_url u WHERE u.chiave = ? AND u.url LIKE ? ESCAPE '\\' ORDER BY u.rowid`
  )
  const out: RigaApertura[] = []
  let fase: 'ts' | 'null' = 'ts'
  let ts = '\uffff'
  let id = Number.MAX_SAFE_INTEGER
  for (let n = 0; n < limiti.finestreMax; n++) {
    const righe: Record<string, unknown>[] =
      fase === 'ts' ? conTs.all(...filtro, ts, ts, id, limiti.finestra) : senzaTs.all(...filtro, id, limiti.finestra)
    for (const r of righe) {
      if (!r.m) continue
      const u = urlsDi.all(r.esito_azione ?? null, r.chiave, like).find((x) => confine.test(chiaveUrl(testo(x.url))))
      if (!u) continue
      // una in più del limite dice che ce ne sono altre (R7): non si mostra, si segnala
      if (out.length >= MAX_APERTURE) return { righe: out, troncato: true, parziale: false }
      out.push({
        id: Number(r.id),
        ts_locale: tsLocale(r.ts),
        agente: testo(r.agente),
        titolo: testo(titolo.get(r.sessione)?.titolo),
        strumento: testo(r.strumento),
        url: testo(u.url),
        esito: testo(u.esito),
        prov_tipo: testo(u.prov_tipo),
        prov_descr: testo(u.prov_descr).slice(0, 300),
        prov_ts_locale: u.prov_ts ? tsLocale(u.prov_ts) : ''
      })
    }
    if (righe.length < limiti.finestra) {
      if (fase === 'null') return { righe: out, troncato: false, parziale: false }
      fase = 'null' // finite le azioni con ts: restano quelle senza
      id = Number.MAX_SAFE_INTEGER
      continue
    }
    const ultima = righe[righe.length - 1]
    id = Number(ultima.id)
    if (fase === 'ts') ts = String(ultima.ts)
  }
  return { righe: out, troncato: false, parziale: true }
}

function indiceDeleghe(db: Db): boolean {
  return !!db.prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name='deleghe'").get()
}

function deleghe(db: Db, chiave: string, indice: number): Deleghe | undefined {
  if (!indiceDeleghe(db)) return
  const passo = (x: Record<string, unknown>): PassoDelega => ({
    id: Number(x.id), agente: testo(x.agente), strumento: testo(x.strumento),
    ts_locale: tsLocale(x.ts), esito: testo(x.esito)
  })
  const campi = 'a.id, a.chiave, a.ts, a.agente, a.strumento, a.esito'
  const madre = db.prepare(`SELECT ${campi} FROM deleghe d JOIN azioni a ON a.chiave=d.madre WHERE d.figlia=?`)
  const origine: PassoDelega[] = []
  const visti = new Set([chiave])
  let corrente = chiave
  for (;;) {
    const m = madre.get(corrente)
    if (!m) break
    corrente = testo(m.chiave)
    if (visti.has(corrente) || origine.length >= 64) return
    visti.add(corrente)
    origine.push(passo(m))
  }
  const join = 'FROM deleghe d JOIN azioni a ON a.chiave=d.figlia WHERE d.madre=?'
  const totale = Number(db.prepare(`SELECT count(*) AS n ${join}`).get(chiave)?.n ?? 0)
  if (!totale && !origine.length) return
  const limite = 10
  const pagina = Math.min(indice, Math.max(0, Math.ceil(totale / limite) - 1))
  const figlie = db.prepare(`SELECT ${campi} ${join} ORDER BY a.ts DESC, a.id DESC LIMIT ? OFFSET ?`)
    .all(chiave, limite, pagina * limite).map(passo)
  return { origine: origine.reverse(), figlie, totale, pagina, limite }
}

/** Un'azione per intero, con gli URL che ha aperto; null se l'id non c'è. */
export function azione(db: Db, id: number, pagina = 0): Azione | null {
  const schema = new Set(db.prepare('PRAGMA table_info(azioni)').all().map(row => row.name))
  const dir = schema.has('cartella') ? 'a.cartella' : 'NULL'
  const meta = schema.has('orca') ? 'a.orca' : 'NULL'
  const r = db
    .prepare(
      `SELECT ${dir} AS dir, ${meta} AS meta, a.id, a.chiave, a.ts, a.agente, a.runtime, a.sessione, s.titolo, a.strumento,
              substr(a.bersaglio, 1, ?) AS bersaglio, length(a.bersaglio) AS lunghezza, a.url, a.esito
       FROM azioni a LEFT JOIN sessioni s USING(sessione) WHERE a.id = ?`
    )
    .get(MAX_BERSAGLIO, id)
  if (!r) return null
  const colonne = db.prepare('PRAGMA table_info(azioni_url)').all()
  const esitoUrl = colonne.some((c) => c.name === 'esito') ? 'esito' : "'' AS esito"
  const urls = db
    .prepare(`SELECT url, ${esitoUrl}, prov_tipo, prov_descr, prov_ts FROM azioni_url WHERE chiave = ? ORDER BY url LIMIT 50`)
    .all(r.chiave)
    .map((u) => ({
      url: testo(u.url),
      esito: testo(u.esito),
      prov_tipo: testo(u.prov_tipo),
      prov_descr: testo(u.prov_descr).slice(0, 2000),
      prov_ts_locale: u.prov_ts ? tsLocale(u.prov_ts) : ''
    }))
  const collegamenti = deleghe(db, testo(r.chiave), pagina)
  const scope = contesto(r.dir, r.meta)
  return {
    ...(scope.nome ? { progetto: scope.nome } : {}),
    ...(scope.luogo ? { workspace: scope.luogo } : {}),
    id: Number(r.id),
    ts: testo(r.ts),
    ts_locale: tsLocale(r.ts),
    agente: testo(r.agente),
    runtime: testo(r.runtime),
    sessione: testo(r.sessione),
    titolo: testo(r.titolo),
    strumento: testo(r.strumento),
    bersaglio: testo(r.bersaglio),
    bersaglioTagliato: Number(r.lunghezza ?? 0) > MAX_BERSAGLIO,
    url: testo(r.url),
    esito: testo(r.esito),
    urls,
    ...(collegamenti ? { deleghe: collegamenti } : {})
  }
}

/** Impostazione `stripPrefixes`: un percorso per riga (o separati da virgola); fuori i vuoti, i troppo lunghi, i doppioni. */
export function leggiPrefissi(valore: unknown): string[] {
  if (typeof valore !== 'string') return []
  const out: string[] = []
  for (const p of valore.split(/[\n,]/)) {
    const v = p.trim()
    if (v && v.length <= MAX_LUNGHEZZA_PREFISSO && !out.includes(v)) out.push(v)
    if (out.length >= MAX_PREFISSI) break
  }
  return out
}

async function prefissiPercorso(orca: OrcaWorkerApi): Promise<PrefissiPercorso> {
  const os = await import(MOD_OS)
  return { casa: String(os.homedir()), rimuovi: leggiPrefissi(await orca.settings.get('stripPrefixes')) }
}

async function percorsoDb(orca: OrcaWorkerApi): Promise<string> {
  const valore = await orca.settings.get('dbPath')
  return typeof valore === 'string' && valore.trim() ? valore.trim() : DB_PREDEFINITO
}

/** Apre, esegue, chiude sempre; ogni errore diventa un messaggio per il pannello. */
async function conDb<T>(
  orca: OrcaWorkerApi,
  lingua: Lingua,
  lavoro: (db: Db, prefissi: PrefissiPercorso) => T
): Promise<T | Errore> {
  let db: Db | null = null
  try {
    db = await apriDb(await percorsoDb(orca), lingua)
    return lavoro(db, await prefissiPercorso(orca))
  } catch (e) {
    const errore = e instanceof ErroreRegistro ? e.message : testi(lingua).letturaFallita(msg(e))
    orca.log(errore)
    return { ok: false as const, errore }
  } finally {
    try {
      db?.close()
    } catch {
      /* già chiuso */
    }
  }
}

function filtro(v: unknown): string | undefined | null {
  if (v === undefined || v === null || v === '') return undefined
  return typeof v === 'string' && v.length <= MAX_FILTRO ? v : null
}

/** La lingua che manda il pannello (da `env.locale` di Orca); senza, quella predefinita. */
const linguaDi = (input: { lingua?: unknown } | undefined): Lingua =>
  linguaValida(input?.lingua) ?? LINGUA_PREDEFINITA

function filtriValidati(input: FiltriTimeline): FiltriTimeline | Errore {
  const lingua = linguaDi(input)
  const agente = filtro(input?.agente)
  const esito = filtro(input?.esito)
  const soloProblemi = input?.soloProblemi
  const progetto = input?.progetto
  const workspace = input?.workspace
  const ricerca = input?.ricerca
  const periodo = input?.periodo
  const intervallo = input?.intervallo
  if (periodo === 'custom' ? !estremi(intervallo) : intervallo !== undefined) {
    return { ok: false as const, errore: testi(lingua).dateNonValide }
  }
  const pagina = input?.pagina
  if (agente === null || esito === null ||
      [progetto, workspace].some(v => v !== undefined && (typeof v !== 'string' || !/^(unknown|[a-f0-9]{32})$/.test(v))) ||
      (ricerca !== undefined && (typeof ricerca !== 'string' || ricerca.length > MAX_RICERCA || ricerca.includes('\0'))) ||
      (periodo !== undefined && !periodoValido(periodo)) ||
      (pagina !== undefined && (!Number.isSafeInteger(pagina) || pagina < 0)) ||
      (soloProblemi !== undefined && typeof soloProblemi !== 'boolean')) {
    return { ok: false as const, errore: testi(lingua).filtroNonValido }
  }
  return { grafico: input?.grafico === true, agente, esito, ricerca, periodo, intervallo, pagina, progetto, workspace, lingua, soloProblemi: soloProblemi === true }
}

async function hashAmbito() {
  const cryptoModule = 'node:crypto'
  const { createHash } = await import(cryptoModule)
  return (key: string): string => createHash('sha256').update(key).digest('hex').slice(0, 32)
}

const MAX_BYTES = 64 * 1024 * 1024
const BLOCCO = 64 * 1024

function cellaCSV(v: unknown): string {
  const s = Array.isArray(v) ? JSON.stringify(v) : testo(v)
  const sicuro = /^[\s\u0000-\u001f]*[=+@\-＝＋＠－]/u.test(s) || /^[\t\r\n]/.test(s) ? "'" + s : s
  return '"' + sicuro.replace(/"/g, '""') + '"'
}

function esporta(db: Db, filtri: FiltriTimeline, adesso: Date, digest: (k: string) => string,
                 formato: Formato, prefissi: PrefissiPercorso, misura: (v: string) => number) {
  const { where, p, cartella, orca, ambito, totale, progetti, workspace } = selezione(db, filtri, adesso, digest)
  const t = testi(filtri.lingua ?? 'en')
  const labels = (m: Map<string, string>) => new Map(opzioniAmbito(m, '').map(o => [o.value, o.label]))
  const projects = labels(progetti)
  const workspaces = labels(workspace)
  const madre = indiceDeleghe(db)
    ? '(SELECT m.id FROM deleghe d JOIN azioni m ON m.chiave=d.madre WHERE d.figlia=azioni.chiave)' : 'NULL'
  const sql = `SELECT id, ts, runtime, sessione, agente, strumento, bersaglio, url, esito,
    ${cartella} AS dir, ${orca} AS meta, ${madre} AS parent_id,
    (SELECT json_group_array(u.url) FROM azioni_url u WHERE u.chiave=azioni.chiave) AS urls
    FROM azioni WHERE ${where} ORDER BY ts DESC, id DESC`
  const righe: string[] = []
  let bytes = 0
  function aggiungi(v: string) {
    bytes += misura(v)
    if (bytes > MAX_BYTES) throw new ErroreRegistro(t.exportGrande)
    righe.push(v)
  }
  let n = 0
  if (formato === 'json') aggiungi('[')
  for (const r of db.prepare(sql).iterate(...p)) {
    const ctx = ambito(r.dir, r.meta)
    const urls = new Set<string>(JSON.parse(testo(r.urls)))
    if (r.url) urls.add(testo(r.url))
    const row = {
      id: Number(r.id), timestamp_utc: testo(r.ts), runtime: testo(r.runtime), session: testo(r.sessione),
      agent: testo(r.agente), project: projects.get(ctx.progetto) ?? '', workspace: workspaces.get(ctx.workspace) ?? '',
      tool: testo(r.strumento), target: senzaPrefissi(testo(r.bersaglio), prefissi),
      urls: [...urls].filter(Boolean), outcome: testo(r.esito) || SENZA_ESITO, parent_id: r.parent_id ?? null
    }
    if (formato === 'csv') {
      if (!n) aggiungi('\uFEFF' + Object.keys(row).join(',') + '\r\n')
      aggiungi(Object.values(row).map(cellaCSV).join(',') + '\r\n')
    } else aggiungi((n ? ',\n' : '') + JSON.stringify(row))
    n++
  }
  if (n !== totale) throw new ErroreRegistro(t.exportErrore)
  if (formato === 'json') aggiungi(']')
  return { dati: righe.join(''), totale }
}

export default function activate(orca: OrcaWorkerApi): void {
  orca.panels.handle('registro.timeline', async (input) => {
    const filtri = filtriValidati(input)
    if ('ok' in filtri) return filtri
    const digest = await hashAmbito()
    return conDb(orca, linguaDi(input), (db, prefissi) => {
      db.exec('BEGIN')
      try {
        return { ...timeline(db, filtri, new Date(), undefined, digest), prefissi }
      } finally {
        db.exec('ROLLBACK')
      }
    })
  })

  // The dialog requires a fresh press. Keep only the unsent tail in memory, briefly.
  let coda: { token: string; nuovo: () => string; dati: string; totale: number; timer: ReturnType<typeof setTimeout> } | undefined
  function parte(dati: string, totale: number, nuovo: () => string): Parte {
    if (coda) clearTimeout(coda.timer)
    coda = undefined
    if (dati.length <= BLOCCO) return { ok: true, dati, totale }
    const fine = /[\uD800-\uDBFF]/.test(dati[BLOCCO - 1]) ? BLOCCO - 1 : BLOCCO
    const timer = setTimeout(() => { coda = undefined }, 30000)
    const token = nuovo()
    coda = { token, nuovo, dati: dati.slice(fine), totale, timer }
    return { ok: true, dati: dati.slice(0, fine), totale, prossimo: token }
  }

  orca.panels.handle('registro.esporta', async (input) => {
    const f = filtriValidati(input)
    if ('ok' in f) return f
    const lingua = linguaDi(input)
    const data = new Date(typeof input?.generatoAl === 'string' ? input.generatoAl : NaN)
    if (!['csv', 'json'].includes(input?.formato) || typeof input?.generatoAl !== 'string' ||
        !Number.isFinite(data.getTime()) || data.toISOString() !== input.generatoAl) {
      return { ok: false as const, errore: testi(lingua).filtroNonValido }
    }
    const digest = await hashAmbito()
    const mod = { crypto: 'node:crypto', buffer: 'node:buffer' }
    const { randomUUID } = await import(mod.crypto)
    const { Buffer } = await import(mod.buffer)
    return conDb(orca, lingua, (db, prefissi) => {
      db.exec('BEGIN')
      try {
        const { dati, totale } = esporta(db, f, data, digest, input.formato, prefissi, v => Buffer.byteLength(v))
        return parte(dati, totale, randomUUID)
      } finally {
        db.exec('ROLLBACK')
      }
    })
  })

  orca.panels.handle('registro.parte', async (input) => {
    if (!coda || coda.token !== input?.token) return { ok: false as const, errore: testi(linguaDi(input)).exportErrore }
    return parte(coda.dati, coda.totale, coda.nuovo)
  })

  orca.panels.handle('registro.azione', async (input) => {
    const lingua = linguaDi(input)
    const id = input?.id
    const pagina = input?.pagina === undefined ? 0 : input.pagina
    if (!Number.isSafeInteger(pagina) || pagina < 0 || typeof id !== 'number' || !Number.isSafeInteger(id) || id < 0) {
      return { ok: false as const, errore: testi(lingua).azioneNonValida }
    }
    return conDb(orca, lingua, (db) => {
      db.exec('BEGIN')
      try {
        const a = azione(db, id, pagina)
        return a
          ? { ok: true as const, azione: a }
          : { ok: false as const, errore: testi(lingua).azioneNonTrovata(id) }
      } finally {
        db.exec('ROLLBACK')
      }
    })
  })

  orca.panels.handle('registro.chiHaAperto', async (input) => {
    const lingua = linguaDi(input)
    const url = input?.url
    if (typeof url !== 'string' || url.length > MAX_URL) {
      return { ok: false as const, errore: testi(lingua).urlNonValido }
    }
    return conDb(orca, lingua, (db, prefissi) => ({ ok: true as const, ...chiHaAperto(db, url), prefissi }))
  })
}
