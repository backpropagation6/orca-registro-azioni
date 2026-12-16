// UI texts in Italian and English, shared by the panel and the worker.
// The language comes from Orca (`env.locale`, a BCP-47 tag) in the panel; the panel sends it to the
// worker with every request (`lingua`), so the worker's error messages match the panel.
// Only the interface is translated: values read from the registry (outcomes such as `negato`
// and `senza-esito`, agents, tools, targets) are shown as stored, because they are the stored data.
export {}

export type Lingua = 'it' | 'en'

/** `it`, `it-IT`, `IT_it`... -> `it`; anything else (or nothing) -> `en`. */
export function linguaDa(locale: unknown): Lingua {
  return typeof locale === 'string' && /^it([-_]|$)/i.test(locale.trim()) ? 'it' : 'en'
}

/** Valid values only: anything else is treated as missing by the caller. */
export function linguaValida(v: unknown): Lingua | undefined {
  return v === 'it' || v === 'en' ? v : undefined
}

export interface Messaggi {
  // worker
  dbAssente: (percorso: string) => string
  sqliteNonDisponibile: (dettaglio: string) => string
  dbIllegibile: (percorso: string, dettaglio: string) => string
  letturaFallita: (dettaglio: string) => string
  filtroNonValido: string
  azioneNonValida: string
  azioneNonTrovata: (id: number) => string
  urlNonValido: string
  // panel: general
  titolo: string
  exportGrande: string
  exportErrore: string
  exportVuoto: string
  exportTitolo: string
  exportSalva: string
  exportAnnulla: string
  exportSalvato: string
  exportAttesa: string
  exportAvviso: (n: string) => string
  cercaTimeline: string
  cancellaRicerca: string
  nessunaCorrispondenza: string
  progetto: string
  tuttiProgetti: string
  tuttiWorkspace: string
  senzaProgetto: string
  senzaWorkspace: string
  dal: string
  al: string
  applica: string
  dateNonValide: string
  formatoData: string
  periodo: string
  periodi: Record<import('./protocol').Periodo, string>
  precedenti: string
  successive: string
  aggiorna: string
  schedeViste: string
  schedaTimeline: string
  schedaApertura: string
  // formatting
  ieri: string
  giornoMese: (giorno: string, mese: string) => string
  localeNumeri: string
  localeOra: string
  // timeline
  caricamentoTimeline: string
  aggiornamentoInCorso: string
  problema: (n: string) => string
  suAzioni: (azioni: string, agenti: number) => string
  vistaProblemi: (n: string) => string
  vistaTutte: (n: string) => string
  statistiche: string
  nascondiStatistiche: string
  ambitoStatistiche: string
  anonimo: string
  vediAzioni: string
  altriAgenti: string
  suTotale: (n: string) => string
  tuttiAgenti: string
  agente: string
  aggiornatoAlle: (ora: string) => string
  mostrateLe: (prima: string, ultima: string, totale: string) => string
  apriSezione: (titolo: string) => string
  chiudiSezione: (titolo: string) => string
  azioniSezione: (titolo: string) => string
  // empty states
  vuotoTitolo: string
  vuotoDescrizione: string
  nessunProblemaTitolo: string
  nessunProblemaDescrizione: (n: string, diAgente: boolean) => string
  mostraTutte: string
  nessunaConFiltriTitolo: string
  nessunaConFiltriDescrizione: string
  togliFiltri: string
  // errors
  registroNonLeggibile: string
  ricercaNonRiuscita: string
  azioneNonLeggibile: string
  percorsoDb: string
  riprova: string
  workerNonRisponde: (dettaglio: string) => string
  // lookup by URL
  chiTitolo: string
  chiDescrizione: string
  chiNessuna: string
  chiTroncato: (n: number) => string
  chiParziale: string
  chiUna: string
  chiPiu: (n: number) => string
  chiListaLabel: string
  chiCampoUrl: string
  chiCampoDescrizione: string
  chiCampoLabel: string
  chiPlaceholder: string
  chiCerca: string
  chiRicercaInCorso: string
  provenienza: (tipo: string, descr: string, ora: string) => string
  nessunaProvenienza: string
  // detail
  delegata: string
  delegante: string
  origineDelega: string
  azioniDelegate: string
  nessunaDelega: string
  indietro: string
  caricamentoAzione: string
  azione: string
  datiAzione: string
  esito: string
  quando: string
  quandoLocale: (ts: string) => string
  agenteEtichetta: string
  sessione: string
  nonRegistrata: string
  runtime: string
  nonRegistrato: string
  strumento: string
  comandoOBersaglio: string
  comandoOBersaglioIntero: string
  primiCaratteri: (n: string) => string
  urlEtichetta: string
  notaMascherati: string
}

const it: Messaggi = {
  dbAssente: (p) => `Database assente: ${p}. Il registro si crea con collector/ingest.py.`,
  sqliteNonDisponibile: (d) => `node:sqlite non è disponibile nel Node di Orca (${d}).`,
  dbIllegibile: (p, d) => `Database illeggibile (${p}): ${d}`,
  letturaFallita: (d) => `Lettura del registro non riuscita: ${d}`,
  filtroNonValido: 'Filtro non valido.',
  azioneNonValida: 'Azione non valida.',
  azioneNonTrovata: (id) => `Azione ${id} non trovata: forse è stata potata dal registro.`,
  urlNonValido: 'URL non valido (testo, al massimo 2000 caratteri).',
  titolo: 'Registro azioni',
  exportGrande: 'Il file supera 64 MiB. Restringi i filtri.',
  exportErrore: 'Esportazione non riuscita. Riprova.',
  exportVuoto: 'Nessuna azione da esportare.',
  exportTitolo: 'Esporta risultati',
  exportSalva: 'Salva',
  exportAnnulla: 'Annulla',
  exportSalvato: 'File salvato.',
  exportAttesa: 'Esportazione in corso…',
  exportAvviso: n => `Azioni incluse · ${n}. Comandi, percorsi e URL possono contenere dati sensibili.`,
  cercaTimeline: 'Comando, file o URL',
  cancellaRicerca: 'Cancella ricerca',
  nessunaCorrispondenza: 'Nessun risultato in questo periodo',
  progetto: 'Progetto',
  tuttiProgetti: 'Tutti i progetti',
  tuttiWorkspace: 'Tutti i workspace',
  senzaProgetto: 'Progetto sconosciuto',
  senzaWorkspace: 'Workspace sconosciuto',
  dal: 'Da',
  al: 'A',
  applica: 'Applica',
  dateNonValide: 'Controlla date e orari. La fine deve essere uguale o successiva all’inizio.',
  formatoData: 'Ora locale · GG/MM/AAAA HH:MM · minuto finale incluso',
  periodo: 'Periodo',
  periodi: { '24h': 'Ultime 24 ore', '7d': 'Ultimi 7 giorni', '30d': 'Ultimi 30 giorni', all: 'Tutto lo storico', custom: 'Personalizzato' },
  precedenti: 'Più recenti',
  successive: 'Più vecchie',
  aggiorna: 'Aggiorna',
  schedeViste: 'Viste del registro',
  schedaTimeline: 'Timeline',
  schedaApertura: 'Chi ha aperto',
  ieri: 'ieri ',
  giornoMese: (g, m) => `${g}/${m} `,
  localeNumeri: 'it-IT',
  localeOra: 'it-IT',
  caricamentoTimeline: 'Caricamento della timeline',
  aggiornamentoInCorso: 'Aggiornamento in corso',
  problema: (n) => (n === '1' ? '1 problema' : `${n} problemi`),
  suAzioni: (azioni, agenti) => `su ${azioni} azioni · ${agenti === 1 ? '1 agente' : `${agenti} agenti`}`,
  vistaProblemi: (n) => `Problemi ${n}`,
  vistaTutte: (n) => `Tutte ${n}`,
  statistiche: 'Statistiche per agente',
  nascondiStatistiche: 'Nascondi statistiche',
  ambitoStatistiche: 'Tutti gli agenti e gli esiti per periodo, ricerca, progetto e workspace selezionati. I problemi includono ogni esito diverso da ok.',
  anonimo: 'Agente sconosciuto',
  vediAzioni: 'Vedi tutte le azioni',
  altriAgenti: 'Mostra altri agenti',
  suTotale: n => 'su ' + n,
  tuttiAgenti: 'Tutti gli agenti',
  agente: 'Agente',
  aggiornatoAlle: (ora) => `✓ Aggiornato alle ${ora}`,
  mostrateLe: (p, u, t) => ` · ${p}–${u} di ${t}`,
  apriSezione: (t) => `Apri le ${t}`,
  chiudiSezione: (t) => `Chiudi le ${t}`,
  azioniSezione: (t) => `Azioni delle ${t}, dalla più recente`,
  vuotoTitolo: 'Nessuna azione nel periodo selezionato',
  vuotoDescrizione: 'Il registro è vuoto in questa finestra.',
  nessunProblemaTitolo: 'Nessun problema nel periodo selezionato',
  nessunProblemaDescrizione: (n, a) => `${n} azioni${a ? ' di questo agente' : ''}, tutte ok.`,
  mostraTutte: 'Mostra tutte',
  nessunaConFiltriTitolo: 'Nessuna azione con questi filtri',
  nessunaConFiltriDescrizione: 'Prova a cambiare periodo.',
  togliFiltri: 'Togli i filtri',
  registroNonLeggibile: 'Registro non leggibile',
  ricercaNonRiuscita: 'Ricerca non riuscita',
  azioneNonLeggibile: 'Azione non leggibile',
  percorsoDb: 'Il percorso del database si cambia in Impostazioni, Plugin, Registro azioni.',
  riprova: 'Riprova',
  workerNonRisponde: (d) => `Il worker non ha risposto: ${d}`,
  chiTitolo: 'Chi ha aperto un URL?',
  chiDescrizione: 'Scrivi un URL o solo il dominio e premi Cerca.',
  chiNessuna: 'Nessuna azione ha aperto questo URL',
  chiTroncato: (n) => `Mostrate le ${n} più recenti; ce ne sono altre: restringi l'URL.`,
  chiParziale: 'Ricerca fermata al limite di lavoro: le azioni più vecchie non sono state esaminate.',
  chiUna: '1 azione ha aperto questo URL.',
  chiPiu: (n) => `${n} azioni hanno aperto questo URL, dalla più recente.`,
  chiListaLabel: "Azioni che hanno aperto l'URL, con la provenienza",
  chiCampoUrl: 'URL',
  chiCampoDescrizione: 'Senza schema e senza / finale; vale anche per i sottodomini.',
  chiCampoLabel: 'URL da cercare',
  chiPlaceholder: 'example.com/blog',
  chiCerca: 'Cerca',
  chiRicercaInCorso: 'Ricerca in corso',
  provenienza: (tipo, d, ora) => `da ${tipo}: ${d}${ora ? ` (${ora})` : ''}`,
  nessunaProvenienza: 'nessuna provenienza registrata',
  delegata: 'Su delega',
  delegante: 'Ha delegato',
  origineDelega: 'Chi ha delegato · dalla prima chiamata',
  azioniDelegate: 'Azioni dirette del subagente',
  nessunaDelega: 'Nessun collegamento di delega verificabile nel registro.',
  indietro: '‹ Indietro',
  caricamentoAzione: "Caricamento dell'azione",
  azione: 'Azione',
  datiAzione: "Dati dell'azione",
  esito: 'Esito',
  quando: 'Quando',
  quandoLocale: (ts) => `${ts} (ora locale)`,
  agenteEtichetta: 'Agente',
  sessione: 'Sessione',
  nonRegistrata: 'non registrata',
  runtime: 'Runtime',
  nonRegistrato: 'non registrato',
  strumento: 'Strumento',
  comandoOBersaglio: 'Comando o bersaglio',
  comandoOBersaglioIntero: 'Comando o bersaglio, per intero',
  primiCaratteri: (n) => `Mostrati i primi ${n} caratteri.`,
  urlEtichetta: 'URL',
  notaMascherati: 'Segreti e contenuti lunghi restano mascherati come nel registro, per esempio «<script: 1129 car.>».'
}

const en: Messaggi = {
  dbAssente: (p) => `Database not found: ${p}. Create it by running collector/ingest.py.`,
  sqliteNonDisponibile: (d) => `node:sqlite is not available in Orca's Node (${d}).`,
  dbIllegibile: (p, d) => `Database unreadable (${p}): ${d}`,
  letturaFallita: (d) => `Could not read the registry: ${d}`,
  filtroNonValido: 'Invalid filter.',
  azioneNonValida: 'Invalid action.',
  azioneNonTrovata: (id) => `Action ${id} not found: it may have been pruned from the registry.`,
  urlNonValido: 'Invalid URL (text, at most 2000 characters).',
  titolo: 'Action registry',
  exportGrande: 'File exceeds 64 MiB. Narrow your filters.',
  exportErrore: 'Export failed. Try again.',
  exportVuoto: 'No actions to export.',
  exportTitolo: 'Export results',
  exportSalva: 'Save',
  exportAnnulla: 'Cancel',
  exportSalvato: 'File saved.',
  exportAttesa: 'Exporting…',
  exportAvviso: n => `Actions included · ${n}. Commands, paths and URLs may contain sensitive data.`,
  cercaTimeline: 'Command, file or URL',
  cancellaRicerca: 'Clear search',
  nessunaCorrispondenza: 'No matches in this time range',
  progetto: 'Project',
  tuttiProgetti: 'All projects',
  tuttiWorkspace: 'All workspaces',
  senzaProgetto: 'Unknown project',
  senzaWorkspace: 'Unknown workspace',
  dal: 'From',
  al: 'To',
  applica: 'Apply',
  dateNonValide: 'Check the dates and times. The end must be at or after the start.',
  formatoData: 'Local time · YYYY-MM-DD HH:MM · final minute included',
  periodo: 'Time range',
  periodi: { '24h': 'Last 24 hours', '7d': 'Last 7 days', '30d': 'Last 30 days', all: 'All time', custom: 'Custom' },
  precedenti: 'Newer',
  successive: 'Older',
  aggiorna: 'Refresh',
  schedeViste: 'Registry views',
  schedaTimeline: 'Timeline',
  schedaApertura: 'Who opened',
  ieri: 'yesterday ',
  giornoMese: (g, m) => `${m}/${g} `,
  localeNumeri: 'en-US',
  localeOra: 'en-GB',
  caricamentoTimeline: 'Loading the timeline',
  aggiornamentoInCorso: 'Refreshing',
  problema: (n) => (n === '1' ? '1 problem' : `${n} problems`),
  suAzioni: (azioni, agenti) => `of ${azioni} actions · ${agenti === 1 ? '1 agent' : `${agenti} agents`}`,
  vistaProblemi: (n) => `Problems ${n}`,
  vistaTutte: (n) => `All ${n}`,
  statistiche: 'Agent statistics',
  nascondiStatistiche: 'Hide statistics',
  ambitoStatistiche: 'All agents and outcomes for the selected period, search, project and workspace. Problems include every non-OK outcome.',
  anonimo: 'Unknown agent',
  vediAzioni: 'View all actions',
  altriAgenti: 'Show more agents',
  suTotale: n => 'of ' + n,
  tuttiAgenti: 'All agents',
  agente: 'Agent',
  aggiornatoAlle: (ora) => `✓ Updated at ${ora}`,
  mostrateLe: (p, u, t) => ` · ${p}–${u} of ${t}`,
  apriSezione: (t) => `Open ${t}`,
  chiudiSezione: (t) => `Close ${t}`,
  azioniSezione: (t) => `Actions at ${t}, most recent first`,
  vuotoTitolo: 'No actions in this range',
  vuotoDescrizione: 'The registry is empty in this window.',
  nessunProblemaTitolo: 'No problems in this range',
  nessunProblemaDescrizione: (n, a) => `${n} actions${a ? ' by this agent' : ''}, all ok.`,
  mostraTutte: 'Show all',
  nessunaConFiltriTitolo: 'No actions match these filters',
  nessunaConFiltriDescrizione: 'Try a different time range.',
  togliFiltri: 'Clear filters',
  registroNonLeggibile: 'Registry not readable',
  ricercaNonRiuscita: 'Search failed',
  azioneNonLeggibile: 'Action not readable',
  percorsoDb: 'Change the database path in Settings, Plugins, Action registry.',
  riprova: 'Retry',
  workerNonRisponde: (d) => `The worker did not answer: ${d}`,
  chiTitolo: 'Who opened a URL?',
  chiDescrizione: 'Type a URL or just the domain and press Search.',
  chiNessuna: 'No action opened this URL',
  chiTroncato: (n) => `Showing the ${n} most recent; there are more: narrow the URL.`,
  chiParziale: 'Search stopped at the work limit: older actions were not examined.',
  chiUna: '1 action opened this URL.',
  chiPiu: (n) => `${n} actions opened this URL, most recent first.`,
  chiListaLabel: 'Actions that opened the URL, with provenance',
  chiCampoUrl: 'URL',
  chiCampoDescrizione: 'Without scheme and trailing /; subdomains match too.',
  chiCampoLabel: 'URL to search',
  chiPlaceholder: 'example.com/blog',
  chiCerca: 'Search',
  chiRicercaInCorso: 'Searching',
  provenienza: (tipo, d, ora) => `from ${tipo}: ${d}${ora ? ` (${ora})` : ''}`,
  nessunaProvenienza: 'no provenance recorded',
  delegata: 'Subagent action',
  delegante: 'Delegated work',
  origineDelega: 'Delegated by · earliest call first',
  azioniDelegate: 'Direct subagent actions',
  nessunaDelega: 'No verifiable delegation link in this registry.',
  indietro: '‹ Back',
  caricamentoAzione: 'Loading the action',
  azione: 'Action',
  datiAzione: 'Action data',
  esito: 'Outcome',
  quando: 'When',
  quandoLocale: (ts) => `${ts} (local time)`,
  agenteEtichetta: 'Agent',
  sessione: 'Session',
  nonRegistrata: 'not recorded',
  runtime: 'Runtime',
  nonRegistrato: 'not recorded',
  strumento: 'Tool',
  comandoOBersaglio: 'Command or target',
  comandoOBersaglioIntero: 'Command or target, in full',
  primiCaratteri: (n) => `Showing the first ${n} characters.`,
  urlEtichetta: 'URL',
  notaMascherati: 'Secrets and long contents stay masked as in the registry, for example «<script: 1129 chars>».'
}

export const MESSAGGI: Record<Lingua, Messaggi> = { it, en }

export function testi(lingua: Lingua | undefined): Messaggi {
  return MESSAGGI[lingua ?? 'en']
}
