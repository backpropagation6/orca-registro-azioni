// Pannello «Registro azioni»: timeline per periodo e ricerca «chi ha aperto».
// Sola lettura: tutto passa dal worker (src/worker.ts), che apre il database in sola lettura.
// Nessun build step: Orca toglie i tipi e compila il JSX quando il pannello si carica.
// Disegno: variante B «problemi in testa»: la timeline
// apre sugli esiti diversi da ok, con i conteggi per esito sopra la lista.
import {
  atom,
  files,
  Box,
  Button,
  Badge,
  Callout,
  CodeView,
  EmptyState,
  Field,
  Heading,
  IconButton,
  Image,
  KeyValue,
  Input,
  List,
  ListItem,
  plugin,
  read,
  Row,
  Select,
  set,
  Skeleton,
  Stack,
  Tab,
  Tabs,
  Text,
  env,
  type PanelContext
} from 'orca'
import { estremi, minutoLocale, type Intervallo, MAX_RICERCA, periodi, periodoValido, type FiltriTimeline, type Formato } from './protocol'
import type { PassoDelega, Ambito, Azione, Errore, PrefissiPercorso, RigaApertura, RispostaApertura, RispostaTimeline } from './protocol'
import { senzaPrefissi as abbrevia } from './paths'
import { type Lingua, linguaDa, testi } from './testi'

const TUTTI = '__tutti__'
/** Viste della timeline: problemi (ogni esito non ok), tutte, oppure un esito preciso. */
export const PROBLEMI = '__problemi__'
export const TUTTE = '__tutte__'

type StatoTimeline = RispostaTimeline | Errore | null
type StatoApertura = (RispostaApertura & { url: string }) | Errore | null

const timeline = atom<StatoTimeline>(null)
const inCaricamento = atom(false)
// Filtri e scheda restano fra un'apertura e l'altra del pannello (come nei template di Orca).
const fPeriodo = atom('periodo', '24h', { persist: 'plugin' })
const applicato = atom<Intervallo | null>('intervallo', null, { persist: 'plugin' })
const modifica = atom<Intervallo | null>(null)
const dataErrata = atom(false)

function periodoScelto() {
  const v = read(fPeriodo)
  return periodoValido(v) && (v !== 'custom' || estremi(read(applicato))) ? v : '24h'
}
// The selected labels stay visible even when the time range or query returns no matches.
const fProgetto = atom<Ambito | null>(null)
const fWorkspace = atom<Ambito | null>(null)
const fAgente = atom('agente', TUTTI, { persist: 'plugin' })
const fVista = atom('vista', PROBLEMI, { persist: 'plugin' })
const scheda = atom('scheda', 'timeline', { persist: 'plugin' })
// Search terms may contain private paths. Do not persist them in plugin storage.
const bozza = atom('')
const ricerca = atom('')
const versioneCampo = atom(0)
const urlCercato = atom('')
const aperture = atom<StatoApertura>(null)
const inRicerca = atom(false)
const caricatoAlle = atom('')
/** Sezioni orarie richiuse (chiave del gruppo); si riaprono a ogni avvio. */
const chiusi = atom<string[]>([])
/** Dettaglio aperto: l'id della riga toccata e la risposta (null mentre arriva). */
const dettaglio = atom<{ id: number; stato: Azione | Errore | null } | null>(null)
const percorso = atom<{ id: number; pagina: number }[]>([])
let giroDettaglio = 0

// Lingua dell'interfaccia: la dà Orca (`env.locale`, BCP-47). Si rilegge a ogni disegno e a ogni
// richiesta; le funzioni di formattazione esportate prendono la lingua come ultimo parametro.
let linguaCorrente: Lingua = 'en'

function leggiLingua(): Lingua {
  try {
    linguaCorrente = linguaDa(env.locale)
  } catch {
    /* fuori da un pannello montato: resta l'ultima lingua letta */
  }
  return linguaCorrente
}

const T = () => testi(linguaCorrente)

/** Prefissi di percorso letti dal worker (home e impostazione `stripPrefixes`), mai fissi qui. */
let prefissiCorrenti: PrefissiPercorso | undefined

// Ora del computer, presa quando la risposta arriva: niente confronto fra orologi diversi.
function oraLocale(): string {
  return new Date().toLocaleTimeString(T().localeOra, { hour: '2-digit', minute: '2-digit' })
}

const OGNI_MS = 5 * 60 * 1000

// Una risposta vecchia non deve sovrascrivere una più recente.
let ultimiFiltri: FiltriTimeline = {}
let generazione = 0
const preparazione = atom(false)
const avviso = atom('')
const pronto = atom<{ formato: Formato; dati: string; totale: number; giorno: string } | null>(null)

function annullaExport() {
  generazione++
  set(pronto, null)
  set(avviso, '')
  set(preparazione, false)
}

async function prepara(formato: Formato, generatoAl: string) {
  annullaExport()
  const id = generazione
  set(preparazione, true)
  try {
    let r = await plugin.request('registro.esporta', { ...ultimiFiltri, formato, generatoAl })
    const parti: string[] = []
    while (id === generazione) {
      if (!r.ok) {
        set(avviso, r.errore)
        break
      }
      parti.push(r.dati)
      if (!r.prossimo) {
        if (r.totale) set(pronto, { formato, dati: parti.join(''), totale: r.totale, giorno: generatoAl.slice(0, 10) })
        else set(avviso, T().exportVuoto)
        break
      }
      r = await plugin.request('registro.parte', { token: r.prossimo, lingua: linguaCorrente })
    }
  } catch {
    if (id === generazione) set(avviso, T().exportErrore)
  } finally {
    if (id === generazione) set(preparazione, false)
  }
}

async function salva() {
  const file = read(pronto)
  if (!file) return
  const id = ++generazione
  set(preparazione, true)
  try {
    const esito = await files.saveAs({
      suggestedName: `registro-azioni-${file.giorno}.${file.formato}`,
      mimeType: file.formato === 'csv' ? 'text/csv' : 'application/json',
      data: file.dati
    })
    if (id === generazione) set(avviso, esito.status === 'saved' ? T().exportSalvato : '')
  } catch {
    if (id === generazione) set(avviso, T().exportErrore)
  } finally {
    if (id === generazione) {
      set(pronto, null)
      set(preparazione, false)
    }
  }
}

function Esportazione(t: RispostaTimeline) {
  const file = read(pronto)
  if (read(preparazione)) return <Text muted size="xs">{T().exportAttesa}</Text>
  if (file) return (
    <Stack gap="xs">
      <Text size="xs">{T().exportAvviso(migliaia(file.totale))}</Text>
      <Row gap="xs">
        <Button size="sm" onPress={salva}>{T().exportSalva + ' ' + file.formato.toUpperCase()}</Button>
        <Button size="sm" variant="ghost" onPress={annullaExport}>{T().exportAnnulla}</Button>
      </Row>
    </Stack>
  )
  return (
    <Stack gap="xs">
      <Row gap="xs" align="center">
        <Text muted size="xs">{T().exportTitolo}</Text>
        <Button size="sm" variant="outline" disabled={!t.totale || read(inCaricamento)} onPress={() => prepara('csv', t.generatoAl)}>CSV</Button>
        <Button size="sm" variant="outline" disabled={!t.totale || read(inCaricamento)} onPress={() => prepara('json', t.generatoAl)}>JSON</Button>
      </Row>
      {!!read(avviso) && <Text size="xs">{read(avviso)}</Text>}
    </Stack>
  )
}

let giro = 0
let giroApertura = 0

function messaggioErrore(e: unknown): Errore {
  const m = e instanceof Error ? e.message : String(e)
  return { ok: false, errore: T().workerNonRisponde(m) }
}

export async function carica(pagina?: number): Promise<void> {
  const attuale = read(timeline)
  const indice = pagina ?? (attuale?.ok ? attuale.pagina ?? 0 : 0)
  const mio = ++giro
  annullaExport()
  leggiLingua()
  set(inCaricamento, true)
  const agente = read(fAgente)
  const vista = read(fVista)
  let risposta: StatoTimeline
  try {
    // Niente chiavi `undefined`: l'input di una richiesta è JSON.
    const input: FiltriTimeline = { lingua: linguaCorrente }
    if (read(ricerca)) input.ricerca = read(ricerca)
    const periodo = periodoScelto()
    if (periodo !== '24h') input.periodo = periodo
    if (periodo === 'custom') input.intervallo = read(applicato)!
    if (indice > 0) input.pagina = indice
    const progetto = read(fProgetto)
    const workspace = read(fWorkspace)
    if (progetto) input.progetto = progetto.value
    if (workspace) input.workspace = workspace.value
    if (agente !== TUTTI) input.agente = agente
    if (vista === PROBLEMI) input.soloProblemi = true
    else if (vista !== TUTTE) input.esito = vista
    ultimiFiltri = { ...input }
    delete ultimiFiltri.pagina
    risposta = await plugin.request('registro.timeline', input)
  } catch (e) {
    risposta = messaggioErrore(e)
  }
  if (mio !== giro) return
  if (risposta.ok && risposta.prefissi) prefissiCorrenti = risposta.prefissi
  set(timeline, risposta)
  set(caricatoAlle, oraLocale())
  set(inCaricamento, false)
}

export async function cerca(): Promise<void> {
  const url = read(urlCercato).trim()
  const mio = ++giroApertura
  leggiLingua()
  if (!url) {
    set(aperture, null)
    set(inRicerca, false)
    return
  }
  set(inRicerca, true)
  let risposta: StatoApertura
  try {
    const r = await plugin.request('registro.chiHaAperto', { url, lingua: linguaCorrente })
    if (r.ok && r.prefissi) prefissiCorrenti = r.prefissi
    risposta = r.ok ? { ok: true, righe: r.righe, troncato: r.troncato === true, parziale: r.parziale === true, url } : r
  } catch (e) {
    risposta = messaggioErrore(e)
  }
  if (mio !== giroApertura) return
  set(aperture, risposta)
  set(inRicerca, false)
}

export async function apri(id: number, pagina = 0): Promise<void> {
  annullaExport()
  const mio = ++giroDettaglio
  leggiLingua()
  set(dettaglio, { id, stato: null })
  let stato: Azione | Errore
  try {
    const r = await plugin.request('registro.azione', { id, lingua: linguaCorrente, ...(pagina ? { pagina } : {}) })
    stato = r.ok ? r.azione : r
  } catch (e) {
    stato = messaggioErrore(e)
  }
  if (mio !== giroDettaglio) return
  set(dettaglio, { id, stato })
}

function segui(id: number) {
  const d = read(dettaglio)
  if (!d?.stato || 'ok' in d.stato) return
  const stack = read(percorso)
  const precedente = stack.findIndex(x => x.id === id)
  if (precedente >= 0) {
    set(percorso, stack.slice(0, precedente))
    void apri(id, stack[precedente].pagina)
  } else {
    set(percorso, [...stack, { id: d.id, pagina: d.stato.deleghe?.pagina ?? 0 }])
    void apri(id)
  }
}

function torna() {
  const stack = read(percorso)
  const prima = stack.at(-1)
  if (!prima) return chiudi()
  set(percorso, stack.slice(0, -1))
  void apri(prima.id, prima.pagina)
}

function chiudi(): void {
  set(percorso, [])
  giroDettaglio++
  set(dettaglio, null)
}

/** Gira una volta prima del primo render. */
export function setup(ctx: PanelContext): () => void {
  leggiLingua()
  void carica()
  // Ricarica ogni 5 minuti, solo se il pannello è visibile.
  const id = setInterval(() => {
    if (read(ctx.visible)) void carica()
  }, OGNI_MS)
  return () => { clearInterval(id); annullaExport() }
}

function cercaTimeline(v: string) {
  set(bozza, v)
  set(ricerca, v.trim())
  if (!v) set(versioneCampo, read(versioneCampo) + 1)
  set(chiusi, [])
  void carica(0)
}

function scegliVista(v: string): void {
  set(fVista, v)
  void carica(0)
}

// ---------- formattazione (esportata per i test) ----------

/** Una riga sola, al massimo `n` caratteri. */
export function breve(s: string, n: number): string {
  const piatto = s.replace(/\r/g, '').replace(/\n/g, ' ⏎ ')
  return piatto.length > n ? piatto.slice(0, n) + '…' : piatto
}

export function senzaPrefissi(s: string, prefissi: PrefissiPercorso | undefined = prefissiCorrenti): string {
  return abbrevia(s, prefissi)
}

/** `orca/claude-subagent:Explore` -> `Explore · subagent, Orca`; `claude:cli` -> `claude · cli`. */
export function agenteBreve(a: string): string {
  let resto = a
  let daOrca = false
  if (resto.startsWith('orca/')) {
    daOrca = true
    resto = resto.slice(5)
  }
  const due = resto.indexOf(':')
  const tipo = due < 0 ? resto : resto.slice(0, due)
  const nome = due < 0 ? '' : resto.slice(due + 1)
  let principale = tipo
  const note: string[] = []
  if (tipo === 'claude-subagent' && nome) {
    principale = nome
    note.push('subagent')
  } else if (nome) {
    note.push(nome)
  }
  if (daOrca && !note.some((x) => x.toLowerCase() === 'orca')) note.push('Orca')
  return note.length ? `${principale} · ${note.join(', ')}` : principale
}

/** Prefisso del giorno: vuoto per oggi, `ieri ` / `yesterday ` o `GG/MM` / `MM/DD`; null se la data non si legge. */
function giorno(data: string, oggi: string, l: Lingua): string | null {
  if (!oggi || !/^\d{4}-\d\d-\d\d$/.test(data)) return null
  if (data === oggi) return ''
  const ieri = new Date(Date.parse(oggi + 'T12:00:00Z') - 86400000).toISOString().slice(0, 10)
  if (data === ieri) return testi(l).ieri
  if (data.slice(0, 4) !== oggi.slice(0, 4)) return data + ' '
  return testi(l).giornoMese(data.slice(8, 10), data.slice(5, 7))
}

/** `AAAA-MM-GG HH:MM:SS` -> `HH:MM:SS` se è oggi, `ieri HH:MM` o `GG/MM HH:MM` altrimenti. */
export function ora(tsLocale: string, oggi: string, l: Lingua = linguaCorrente): string {
  const g = giorno(tsLocale.slice(0, 10), oggi, l)
  if (g === null) return tsLocale
  return g === '' ? tsLocale.slice(11) : g + tsLocale.slice(11, 16)
}

/** Intestazione del gruppo orario: `12:00`, `ieri 23:00`. */
function oraGruppo(tsLocale: string, oggi: string, l: Lingua): string {
  const g = giorno(tsLocale.slice(0, 10), oggi, l)
  return g === null ? tsLocale.slice(0, 13) : `${g}${tsLocale.slice(11, 13)}:00`
}

const migliaia = (n: number, l: Lingua = linguaCorrente) => n.toLocaleString(testi(l).localeNumeri)

type Gruppo = { chiave: string; titolo: string; righe: RispostaTimeline['righe'] }

export function gruppiPerOra(r: RispostaTimeline, l: Lingua = linguaCorrente): Gruppo[] {
  const out: Gruppo[] = []
  for (const x of r.righe) {
    const chiave = x.ts_locale.slice(0, 13)
    let g = out[out.length - 1]
    if (!g || g.chiave !== chiave) {
      g = { chiave, titolo: oraGruppo(x.ts_locale, r.oggi, l), righe: [] }
      out.push(g)
    }
    g.righe.push(x)
  }
  return out
}

// ---------- pezzi del pannello ----------

/** Icona per famiglia di agente: il kit di Orca non dà colori liberi, le icone sì. */
export function iconaAgente(a: string): 'bot' | 'agent' | 'code' | 'calendar' | 'activity' {
  const resto = a.startsWith('orca/') ? a.slice(5) : a
  if (resto.startsWith('claude-subagent')) return 'agent'
  if (resto.startsWith('claude-job') || resto.includes('job')) return 'calendar'
  if (resto.startsWith('codex')) return 'code'
  if (resto.startsWith('claude')) return 'bot'
  return 'activity'
}

/** Titolo della riga, come nel pannello nativo: cosa è successo (esito in testa se non è ok). */
export function cosa(esito: string, strumento: string, bersaglio: string, url: string): string {
  const testa = esito === 'ok' ? '' : `${esito || 'senza-esito'} · `
  const oggetto = breve(senzaPrefissi(bersaglio || url), 140)
  return `${testa}${strumento}${oggetto ? `: ${oggetto}` : ''}`
}

/** Riga sotto: chi e quando. */
export function chiQuando(agente: string, tsLocale: string, oggi: string, l: Lingua = linguaCorrente): string {
  return `${agenteBreve(agente)} · ${ora(tsLocale, oggi, l)}`
}

function RigaTimeline(props: { x: RispostaTimeline['righe'][number]; oggi: string }) {
  const x = props.x
  const contesto = (x.delegata ? ' · ' + T().delegata : '') + (x.delegante ? ' · ' + T().delegante : '')
  const url = x.bersaglio && x.url ? ` · ${breve(senzaPrefissi(x.url), 90)}` : ''
  return (
    <ListItem
      key={`t${x.id}`}
      icon={iconaAgente(x.agente)}
      title={cosa(x.esito, x.strumento, x.bersaglio, x.url)}
      description={chiQuando(x.agente, x.ts_locale, props.oggi) + contesto + url}
      onPress={() => void apri(x.id)}
    />
  )
}

/** Riga di conteggio, come «40 sessioni» del pannello nativo: niente riquadri. */
function Riepilogo(props: { t: RispostaTimeline }) {
  const c = props.t.conteggi
  const tutte = Object.values(c).reduce((a, b) => a + b, 0)
  const problemi = tutte - (c.ok ?? 0)
  const agenti = props.t.statistiche?.length ?? props.t.agenti.length
  return (
    <Row gap="xs" wrap align="center">
      <Text weight="semibold" tone={problemi > 0 ? 'danger' : undefined}>
        {T().problema(String(problemi === 1 ? 1 : migliaia(problemi)))}
      </Text>
      <Text muted size="sm">
        {T().suAzioni(migliaia(props.t.totaleFinestra), agenti)}
      </Text>
    </Row>
  )
}

/** Selettore della vista: Problemi, Tutte, poi un esito non ok alla volta, dal più frequente. */
/** Colore di ogni vista (scelta dell'autore): il kit ha solo cinque toni, niente viola né celeste. */
export function tonoVista(v: string): 'danger' | 'success' | 'warning' | 'accent' | 'neutral' {
  if (v === PROBLEMI) return 'danger'
  if (v === TUTTE) return 'success'
  if (v === 'errore') return 'warning'
  if (v === 'senza-esito') return 'accent'
  return 'neutral'
}

function Viste(props: { t: RispostaTimeline }) {
  const c = props.t.conteggi
  const vista = read(fVista)
  const tutte = Object.values(c).reduce((a, b) => a + b, 0)
  const esiti = Object.keys(c)
    .filter((k) => k !== 'ok')
    .sort((a, b) => c[b] - c[a] || a.localeCompare(b))
  // Un esito scelto che nella finestra non c'è più resta visibile, a zero.
  if (vista !== PROBLEMI && vista !== TUTTE && !esiti.includes(vista)) esiti.push(vista)
  const options = [
    { value: PROBLEMI, label: T().vistaProblemi(migliaia(tutte - (c.ok ?? 0))) },
    { value: TUTTE, label: T().vistaTutte(migliaia(tutte)) },
    ...esiti.map((e) => ({ value: e, label: `${e} ${migliaia(c[e] ?? 0)}` }))
  ]
  // Segmenti affiancati come «Spazio di lavoro · Progetto · Tutti» della cronologia nativa di Orca:
  // il kit non ha un controllo a segmenti, quindi pulsanti dentro una cornice. Il colore: un pulsante
  // lo mostra solo pieno (il segmento scelto); gli altri stanno su una cornice tinta del loro tono.
  return (
    <Box border radius="md" padding="xs" direction="row" gap="xs" wrap>
      {options.map((o) => (
        <Box key={`v-${o.value}`} background={o.value === vista ? "none" : tonoVista(o.value)} radius="md">
          <Button
            key={`v-${o.value}`}
            variant={o.value === vista ? 'solid' : 'ghost'}
            tone={tonoVista(o.value)}
            size="sm"
            onPress={() => scegliVista(o.value)}
          >
            {o.label}
          </Button>
        </Box>
      ))}
    </Box>
  )
}

const agentiVisibili = atom(0)

function Statistiche(t: RispostaTimeline) {
  const elenco = t.statistiche
  if (!elenco?.length) return null
  const n = read(agentiVisibili)
  return (
    <Stack gap="xs">
      <Button size="sm" variant="outline" onPress={() => set(agentiVisibili, n ? 0 : 5)}>
        {n ? T().nascondiStatistiche : T().statistiche}
      </Button>
      {n > 0 && (
        <Stack gap="sm">
          <Text muted size="xs">{T().ambitoStatistiche}</Text>
          {elenco.slice(0, n).map(({ agente, totale, problemi, esiti }, i) => (
            <Box key={`stats-${i}`} border radius="md" padding="sm" gap="xs">
              <Text weight="semibold">{agente || T().anonimo}</Text>
              <Row gap="xs" wrap align="center">
                <Text size="sm" tone={problemi ? 'danger' : 'success'}>
                  {T().problema(migliaia(problemi)) + ' ' + T().suTotale(migliaia(totale))}
                </Text>
                {!!agente && agente !== TUTTI && (
                  <Button key={`stat-agent-${i}`} size="sm" variant="outline" disabled={read(inCaricamento)} onPress={() => {
                    set(fAgente, agente)
                    set(agentiVisibili, 0)
                    set(chiusi, [])
                    scegliVista(TUTTE)
                  }}>{T().vediAzioni}</Button>
                )}
              </Row>
              <Text muted size="xs">{Object.entries(esiti).sort(([a], [b]) => a.localeCompare(b))
                .map(([e, valore]) => e + ' ' + migliaia(valore)).join(' · ')}</Text>
            </Box>
          ))}
          {n < elenco.length && (
            <Button size="sm" variant="ghost" onPress={() => set(agentiVisibili, n + 5)}>{T().altriAgenti}</Button>
          )}
        </Stack>
      )}
    </Stack>
  )
}

function opzioniAgente(valori: string[], scelto: string) {
  // Il filtro attivo resta nell'elenco anche se nella finestra non c'è più nulla.
  const elenco = valori.slice(0, 400)
  if (scelto !== TUTTI && !elenco.includes(scelto)) elenco.unshift(scelto)
  return [
    { value: TUTTI, label: T().tuttiAgenti },
    ...elenco.slice(0, 400).map((v) => ({ value: v, label: agenteBreve(v) }))
  ]
}

function FiltroAmbito(t: RispostaTimeline, progetto: boolean) {
  const filtro = progetto ? fProgetto : fWorkspace
  const scelto = read(filtro)
  const elenco = (progetto ? t.progetti : t.workspace) ?? []
  const opzioni = [...elenco]
  if (scelto && !opzioni.some(o => o.value === scelto.value)) opzioni.unshift(scelto)
  return (
    <Select
      label={progetto ? T().progetto : 'Workspace'}
      labelHidden
      value={scelto?.value ?? TUTTI}
      options={[{ value: TUTTI, label: progetto ? T().tuttiProgetti : T().tuttiWorkspace }, ...opzioni]}
      onChange={(v) => {
        set(filtro, opzioni.find(o => o.value === v) ?? null)
        if (progetto) set(fWorkspace, null)
        set(chiusi, [])
        void carica(0)
      }}
    />
  )
}

function Vuoto(props: { t: RispostaTimeline }) {
  const vista = read(fVista)
  const agente = read(fAgente)
  const tutte = Object.values(props.t.conteggi).reduce((a, b) => a + b, 0)
  if (props.t.totaleFinestra === 0 && !read(fProgetto) && !read(fWorkspace)) {
    if (read(ricerca)) return <EmptyState icon="search" title={T().nessunaCorrispondenza} />
    return <EmptyState icon="activity" title={T().vuotoTitolo} description={T().vuotoDescrizione} />
  }
  if (vista === PROBLEMI && tutte > 0) {
    return (
      <EmptyState
        icon="check"
        title={T().nessunProblemaTitolo}
        description={T().nessunProblemaDescrizione(migliaia(tutte), agente !== TUTTI)}
      >
        <Button size="sm" variant="outline" onPress={() => scegliVista(TUTTE)}>
          {T().mostraTutte}
        </Button>
      </EmptyState>
    )
  }
  return (
    <EmptyState icon="filter" title={T().nessunaConFiltriTitolo} description={T().nessunaConFiltriDescrizione}>
      <Button
        size="sm"
        variant="outline"
        onPress={() => {
          set(fProgetto, null)
          set(fWorkspace, null)
          set(fAgente, TUTTI)
          scegliVista(TUTTE)
        }}
      >
        {T().togliFiltri}
      </Button>
    </EmptyState>
  )
}

function ErroreRegistro(props: { titolo: string; errore: string; riprova: () => void }) {
  return (
    <Callout tone="danger" title={props.titolo}>
      <Stack gap="xs">
        <Text>{props.errore}</Text>
        <Text muted size="xs">{T().percorsoDb}</Text>
        <Row>
          <Button size="sm" variant="outline" icon="refresh" onPress={props.riprova}>
            {T().riprova}
          </Button>
        </Row>
      </Stack>
    </Callout>
  )
}

function formatoCampo(v: string) {
  return linguaCorrente === 'it' ? v.replace(/^(\d{4})-(\d\d)-(\d\d)/, '$3/$2/$1') : v
}

function normalizza(v: string) {
  const data = v.trim()
  return linguaCorrente === 'it' ? data.replace(/^(\d\d)\/(\d\d)\/(\d{4}) /, '$3-$2-$1 ') : data
}

function PeriodoPersonalizzato() {
  const attivo = read(applicato)!
  const valori = read(modifica) ?? attivo
  function conferma(date: Intervallo) {
    if (!estremi(date)) {
      set(dataErrata, true)
      return
    }
    set(applicato, date)
    set(modifica, null)
    set(dataErrata, false)
    set(chiusi, [])
    void carica(0)
  }
  function campo(k: keyof Intervallo, label: string) {
    function aggiorna(v: string) {
      const date = { ...(read(modifica) ?? attivo), [k]: normalizza(v) }
      set(modifica, date)
      set(dataErrata, false)
      return date
    }
    return (
      <Input key={k} label={label} defaultValue={formatoCampo(valori[k])}
        maxLength={24} invalid={read(dataErrata)} onChange={(v) => { aggiorna(v) }}
        onSubmit={(v) => conferma(aggiorna(v))} />
    )
  }
  return (
    <Stack gap="xs">
      <Text muted size="xs">{T().formatoData}</Text>
      {campo('inizio', T().dal)}
      {campo('fine', T().al)}
      {read(dataErrata) && <Text tone="danger" size="sm">{T().dateNonValide}</Text>}
      <Row gap="xs" wrap>
        <Button size="sm" variant="outline" onPress={() => conferma(read(modifica) ?? attivo)}>{T().applica}</Button>
        {read(modifica) && <Text muted size="xs">{formatoCampo(attivo.inizio)} → {formatoCampo(attivo.fine)}</Text>}
      </Row>
    </Stack>
  )
}

function BloccoTimeline() {
  const t = read(timeline)
  if (t === null) return <Skeleton lines={4} label={T().caricamentoTimeline} />
  if (!t.ok) return ErroreRegistro({ titolo: T().registroNonLeggibile, errore: t.errore, riprova: () => void carica() })
  const pagina = t.pagina ?? 0
  const offset = pagina * t.limite
  const mostrate = t.righe.length
  const gruppi = gruppiPerOra(t)
  return (
    <Stack gap="sm">
      <Select
        label={T().periodo}
        labelHidden
        value={periodoScelto()}
        options={periodi.map((value) => ({ value, label: T().periodi[value] }))}
        onChange={(v) => {
          if (!periodoValido(v)) return
          if (v === 'custom' && !estremi(read(applicato))) {
            const fine = minutoLocale(new Date())
            set(applicato, { inizio: fine.slice(0, 10) + ' 00:00', fine })
          }
          set(modifica, null)
          set(dataErrata, false)
          set(fPeriodo, v)
          set(chiusi, [])
          void carica(0)
        }}
      />
      {periodoScelto() === 'custom' && PeriodoPersonalizzato()}
      <Row gap="xs">
        <Input
          key={`query-${read(versioneCampo)}`}
          type="search"
          label={T().cercaTimeline}
          labelHidden
          placeholder={T().cercaTimeline}
          defaultValue={read(bozza)}
          maxLength={MAX_RICERCA}
          onChange={(v) => set(bozza, v)}
          onSubmit={cercaTimeline}
        />
        <Button size="sm" variant="outline" icon="search" onPress={() => cercaTimeline(read(bozza))}>
          {T().chiCerca}
        </Button>
      </Row>
      {read(ricerca) !== '' && (
        <Row gap="xs" wrap>
          <Text muted size="xs">{read(ricerca)}</Text>
          <Button size="sm" variant="ghost" onPress={() => cercaTimeline('')}>{T().cancellaRicerca}</Button>
        </Row>
      )}
      {FiltroAmbito(t, true)}
      {FiltroAmbito(t, false)}
      {Riepilogo({ t })}
      {Statistiche(t)}
      {Viste({ t })}
      <Select
        label={T().agente}
        labelHidden
        value={read(fAgente)}
        options={opzioniAgente(t.agenti, read(fAgente))}
        onChange={(v) => {
          set(fAgente, v)
          void carica(0)
        }}
      />
      <Row justify="between" align="center">
        <Text muted size="xs">
          {T().aggiornatoAlle(read(caricatoAlle))}
          {t.totale > mostrate ? T().mostrateLe(migliaia(offset + 1), migliaia(offset + mostrate), migliaia(t.totale)) : ''}
        </Text>
        <IconButton icon="refresh" label={T().aggiorna} variant="ghost" size="sm" onPress={() => void carica()} />
      </Row>
      {Esportazione(t)}
      {t.totale > mostrate && (
        <Row justify="between">
          <Button size="sm" variant="outline" disabled={pagina === 0 || read(inCaricamento)} onPress={() => void carica(pagina - 1)}>
            {T().precedenti}
          </Button>
          <Button size="sm" variant="outline" disabled={offset + mostrate >= t.totale || read(inCaricamento)} onPress={() => void carica(pagina + 1)}>
            {T().successive}
          </Button>
        </Row>
      )}
      {read(inCaricamento) && <Skeleton lines={1} label={T().aggiornamentoInCorso} />}
      {mostrate === 0 ? (
        Vuoto({ t })
      ) : (
        <Box maxHeight={560} scroll="y">
          <Stack gap="xs">
            {gruppi.map((g) => {
              const chiave = String(g.chiave)
              const chiuso = read(chiusi).includes(chiave)
              return (
                <Stack key={`g${chiave}`} gap="xs">
                  {/* Banda come le sezioni della cronologia nativa di Orca: ora, numero, freccia. */}
                  <Box
                    direction="row"
                    justify="between"
                    align="center"
                    background="muted"
                    paddingX="sm"
                    paddingY="xs"
                  >
                    <Text weight="semibold">{g.titolo}</Text>
                    <Row gap="xs" align="center">
                      <Badge>{String(g.righe.length)}</Badge>
                      <IconButton
                        icon={chiuso ? 'next' : 'expand'}
                        label={chiuso ? T().apriSezione(g.titolo) : T().chiudiSezione(g.titolo)}
                        variant="ghost"
                        size="sm"
                        onPress={() =>
                          set(chiusi, chiuso ? read(chiusi).filter((c) => c !== chiave) : [...read(chiusi), chiave])
                        }
                      />
                    </Row>
                  </Box>
                  {!chiuso && (
                    <List label={T().azioniSezione(g.titolo)}>
                      {g.righe.map((x) => RigaTimeline({ x, oggi: t.oggi }))}
                    </List>
                  )}
                </Stack>
              )
            })}
          </Stack>
        </Box>
      )}
    </Stack>
  )
}

function RigaAperta(props: { x: RigaApertura; oggi: string }) {
  const x = props.x
  const prov = x.prov_tipo
    ? breve(T().provenienza(x.prov_tipo, x.prov_descr, x.prov_ts_locale ? ora(x.prov_ts_locale, props.oggi) : ''), 160)
    : T().nessunaProvenienza
  return (
    <ListItem
      key={`a${x.id}`}
      icon={iconaAgente(x.agente)}
      title={cosa(x.esito, x.strumento, '', x.url)}
      description={`${chiQuando(x.agente, x.ts_locale, props.oggi)} · ${prov}`}
      onPress={() => void apri(x.id)}
    />
  )
}

function BloccoAperture() {
  const a = read(aperture)
  const t = read(timeline)
  const oggi = t && t.ok ? t.oggi : ''
  let risultato
  if (read(inRicerca)) risultato = <Skeleton lines={2} label={T().chiRicercaInCorso} />
  else if (a === null)
    risultato = <EmptyState icon="search" title={T().chiTitolo} description={T().chiDescrizione} />
  else if (!a.ok) risultato = ErroreRegistro({ titolo: T().ricercaNonRiuscita, errore: a.errore, riprova: () => void cerca() })
  else if (a.righe.length === 0)
    risultato = (
      <EmptyState icon="search" title={T().chiNessuna} description={a.parziale ? `${a.url}. ${T().chiParziale}` : a.url} />
    )
  else
    risultato = (
      <Stack gap="sm">
        <Text muted size="xs">
          {a.troncato
            ? T().chiTroncato(a.righe.length)
            : a.righe.length === 1
              ? T().chiUna
              : T().chiPiu(a.righe.length)}
          {a.parziale ? ` ${T().chiParziale}` : ''}
        </Text>
        <Box maxHeight={560} scroll="y">
          <List label={T().chiListaLabel}>
            {a.righe.map((x) => RigaAperta({ x, oggi }))}
          </List>
        </Box>
      </Stack>
    )
  return (
    <Stack gap="sm">
      <Field label={T().chiCampoUrl} description={T().chiCampoDescrizione}>
        <Row gap="xs">
          <Input
            label={T().chiCampoLabel}
            labelHidden
            type="search"
            placeholder={T().chiPlaceholder}
            defaultValue={read(urlCercato)}
            maxLength={500}
            onChange={(v) => set(urlCercato, v)}
            onSubmit={(v) => {
              set(urlCercato, v)
              void cerca()
            }}
          />
          <Button icon="search" variant="solid" onPress={() => void cerca()}>
            {T().chiCerca}
          </Button>
        </Row>
      </Field>
      {a && (
        <Row justify="end">
          <IconButton icon="refresh" label={T().aggiorna} variant="ghost" size="sm" onPress={() => void cerca()} />
        </Row>
      )}
      {risultato}
    </Stack>
  )
}

function Collegamenti(a: Azione) {
  const d = a.deleghe
  if (!d) return <Text muted size="xs">{T().nessunaDelega}</Text>
  const link = (x: PassoDelega) => (
    <ListItem key={`link-${x.id}`} icon={iconaAgente(x.agente)}
      title={`${agenteBreve(x.agente)} · ${x.strumento}`}
      description={`${x.ts_locale} · ${x.esito} · #${x.id}`} onPress={() => segui(x.id)} />
  )
  const inizio = d.pagina * d.limite
  return (
    <Stack gap="xs">
      {d.origine.length > 0 && (
        <Stack gap="xs">
          <Text weight="semibold" size="sm">{T().origineDelega}</Text>
          <List label={T().origineDelega}>{d.origine.map(link)}</List>
        </Stack>
      )}
      {d.totale > 0 && (
        <Stack gap="xs">
          <Text weight="semibold" size="sm">
            {T().azioniDelegate}{T().mostrateLe(migliaia(inizio + 1), migliaia(inizio + d.figlie.length), migliaia(d.totale))}
          </Text>
          {d.totale > d.limite && (
            <Row justify="between">
              <Button size="sm" variant="outline" disabled={!d.pagina} onPress={() => void apri(a.id, d.pagina - 1)}>{T().precedenti}</Button>
              <Button size="sm" variant="outline" disabled={inizio + d.figlie.length >= d.totale} onPress={() => void apri(a.id, d.pagina + 1)}>{T().successive}</Button>
            </Row>
          )}
          <List label={T().azioniDelegate}>{d.figlie.map(link)}</List>
        </Stack>
      )}
    </Stack>
  )
}

function Dettaglio() {
  const d = read(dettaglio)
  if (!d) return null
  const indietro = (
    <Row justify="between" align="center">
      <Button size="sm" variant="ghost" onPress={torna}>
        {T().indietro}
      </Button>
      <IconButton icon="refresh" label={T().aggiorna} variant="ghost" size="sm"
        onPress={() => void apri(d.id, d.stato && !('ok' in d.stato) ? d.stato.deleghe?.pagina : 0)} />
    </Row>
  )
  if (d.stato === null)
    return (
      <Stack gap="sm">
        {indietro}
        <Skeleton lines={5} label={T().caricamentoAzione} />
      </Stack>
    )
  if ('ok' in d.stato)
    return (
      <Stack gap="sm">
        {indietro}
        {ErroreRegistro({ titolo: T().azioneNonLeggibile, errore: d.stato.errore, riprova: () => void apri(d.id) })}
      </Stack>
    )
  const a = d.stato
  const tono = a.esito === 'errore' ? ('danger' as const) : a.esito === 'negato' ? ('warning' as const) : undefined
  return (
    <Stack gap="md">
      {indietro}
      <Heading level={3}>{`${a.strumento || T().azione} · ${a.esito || 'senza-esito'}`}</Heading>
      <KeyValue
        label={T().datiAzione}
        items={[
          { label: T().esito, value: a.esito || 'senza-esito', tone: tono },
          { label: T().quando, value: T().quandoLocale(a.ts_locale) },
          { label: T().agenteEtichetta, value: a.agente },
          { label: T().sessione, value: a.titolo || a.sessione || T().nonRegistrata },
          { label: T().runtime, value: a.runtime || T().nonRegistrato },
          { label: T().strumento, value: a.strumento }
        ]}
      />
      {Collegamenti(a)}
      {a.bersaglio ? (
        <Stack gap="xs">
          <Text size="sm" weight="semibold">{T().comandoOBersaglio}</Text>
          <CodeView label={T().comandoOBersaglioIntero} code={a.bersaglio} wrap maxHeight="lg" />
          {a.bersaglioTagliato && <Text muted size="xs">{T().primiCaratteri(migliaia(20000))}</Text>}
        </Stack>
      ) : null}
      {a.url || a.urls.length > 0 ? (
        <Stack gap="xs">
          <Text size="sm" weight="semibold">{T().urlEtichetta}</Text>
          {a.url && !a.urls.some((u) => u.url === a.url) ? <Text>{a.url}</Text> : null}
          {a.urls.map((u, i) => (
            <Stack key={`u${i}`} gap="none">
              <Text>{u.url}</Text>
              <Text muted size="xs">
                {u.prov_tipo ? T().provenienza(u.prov_tipo, u.prov_descr, u.prov_ts_locale) : T().nessunaProvenienza}
              </Text>
            </Stack>
          ))}
        </Stack>
      ) : null}
      <Text muted size="xs">{T().notaMascherati}</Text>
    </Stack>
  )
}

export default function Panel() {
  leggiLingua()
  return (
    <Stack gap="sm">
      <Image src={`assets/header-${linguaCorrente}.png`} alt={T().titolo} size="full" fit="contain" />
      <Tabs label={T().schedeViste} value={read(scheda)} onChange={(v) => {
          chiudi()
          annullaExport()
          set(scheda, v)
        }}>
        <Tab value="timeline" label={T().schedaTimeline}>
          {read(dettaglio) ? Dettaglio() : BloccoTimeline()}
        </Tab>
        <Tab value="aperture" label={T().schedaApertura}>
          {read(dettaglio) ? Dettaglio() : BloccoAperture()}
        </Tab>
      </Tabs>
    </Stack>
  )
}
