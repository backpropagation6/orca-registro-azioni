// `orca plugin test .` esegue questo in Node. Il worker è sostituito da dati finti: nessun database.
import { assert, mockHost, mount, test } from 'orca/testing'
import * as panel from './panel'
import type { StatisticaAgente } from './protocol'
import { linguaDa, MESSAGGI } from './testi'

const riga = (id: number, agente: string, esito: string, url = '') => ({
  id,
  ts: '2026-12-09T08:00:00.000Z',
  ts_locale: '2026-12-09 09:00:00',
  agente,
  strumento: 'Bash',
  bersaglio: 'ls -la',
  url,
  esito
})

/** Chiavi delle righe disegnate di una lista: `t<id>` timeline, `a<id>` chi ha aperto. */
const chiavi = (view: any, prefisso: string) =>
  view.findAll({ type: 'ListItem' }).map((e: any) => e.key).filter((k: any) => String(k).startsWith(prefisso))

function finto(chiamate: { timeline: object[]; apertura: object[]; lingue?: unknown[] }, troncato = false, parziale = false, paginato = false, esportazioni: any[] = [], stato = 'saved') {
  const tutte = [riga(3, 'claude:desktop', 'negato'), riga(2, 'codex:tui', 'ok', 'https://x.it/a'), riga(1, 'claude:desktop', 'ok')]
  return mockHost({
    results: { 'files.saveAs': () => {
      if (stato === 'failed') throw new Error('test')
      return { status: stato }
    } },
    requests: {
      'registro.esporta': (input: any) => {
        esportazioni.push(input)
        return { ok: true as const, dati: 'a', totale: 201, prossimo: 'next' }
      },
      'registro.parte': () => ({ ok: true as const, dati: 'b', totale: 201 }),
      'registro.timeline': (richiesta: { agente?: string; esito?: string; soloProblemi?: boolean; lingua?: string }) => {
        const { lingua, ...input } = richiesta // la lingua si prova a parte: i filtri restano confrontabili
        chiamate.lingue?.push(lingua)
        chiamate.timeline.push(input)
        const perAgente = tutte.filter((r) => !input.agente || r.agente === input.agente)
        const righe = perAgente.filter(
          (r) => (!input.esito || r.esito === input.esito) && (!input.soloProblemi || r.esito !== 'ok')
        )
        const conteggi: Record<string, number> = {}
        for (const r of perAgente) conteggi[r.esito] = (conteggi[r.esito] ?? 0) + 1
        return {
          ok: true,
          righe,
          totale: paginato ? 201 : righe.length,
          pagina: (input as { pagina?: number }).pagina ?? 0,
          totaleFinestra: tutte.length,
          statistiche: [
            { agente: 'claude:desktop', totale: 2, problemi: 1, esiti: { negato: 1, ok: 1 } },
            { agente: 'codex:tui', totale: 1, problemi: 0, esiti: { ok: 1 } }
          ] as StatisticaAgente[],
          limite: 200,
          progetti: [{ value: 'p1', label: 'Demo' }, { value: 'p2', label: 'Docs' }],
          workspace: [{ value: 'w1', label: 'feature' }],
          agenti: ['claude:desktop', 'codex:tui'],
          esiti: ['negato', 'ok'],
          conteggi,
          oggi: '2026-12-09',
          da: '2026-12-08T09:00:00.000Z',
          generatoAl: '2026-12-09T09:00:00.000Z'
        }
      },
      'registro.azione': (input: { id: number; lingua?: string }) => {
        chiamate.lingue?.push(input.lingua)
        chiamate.timeline.push({ dettaglio: input.id })
        const r = tutte.find((x) => x.id === input.id)
        if (!r) return { ok: false, errore: `Azione ${input.id} non trovata: forse è stata potata dal registro.` }
        return {
          ok: true,
          azione: {
            ...r,
            runtime: 'claude',
            sessione: 's1',
            titolo: 'Sessione di prova',
            bersaglio: 'ls -la ' + 'x'.repeat(300),
            bersaglioTagliato: false,
            urls: r.url ? [{ url: r.url, esito: 'ok', prov_tipo: 'messaggio-utente', prov_descr: 'apri x.it', prov_ts_locale: '2026-12-09 08:59:00' }] : []
          }
        }
      },
      'registro.chiHaAperto': (richiesta: { url: string; lingua?: string }) => {
        const { lingua, ...input } = richiesta
        chiamate.lingue?.push(lingua)
        chiamate.apertura.push(input)
        return {
          ok: true,
          righe: [
            {
              id: 2,
              ts_locale: '2026-12-09 09:00:00',
              agente: 'codex:tui',
              titolo: 'Sessione',
              strumento: 'Bash',
              url: 'https://x.it/a',
              esito: 'ok',
              prov_tipo: 'messaggio-utente',
              prov_descr: 'apri x.it',
              prov_ts_locale: '2026-12-09 08:59:00'
            }
          ],
          troncato,
          parziale
        }
      }
    }
  })
}

test('timeline: apre sui problemi, conteggi, viste, agente e aggiorna', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[] }
  const view = await mount(panel, { host: finto(chiamate), locale: 'it-IT' })
  assert.deepEqual(view.errors, [])
  // apre su Problemi: solo il negato
  assert.deepEqual(chiamate.timeline, [{ soloProblemi: true }])
  assert.deepEqual(chiavi(view, 't'), ['t3'])
  const prima = view.find({ testId: 't3' })
  assert.equal(prima?.label, 'negato · Bash: ls -la')
  assert.match(prima?.text ?? '', /claude · desktop · 09:00:00/)
  const albero = JSON.stringify(view.tree())
  assert.match(albero, /Problemi 1/)
  assert.match(albero, /1 problema/)
  assert.match(albero, /su 3 azioni · 2 agenti/)

  await view.press({ testId: 'v-__tutte__' })
  assert.deepEqual(chiamate.timeline.at(-1), {})
  assert.deepEqual(chiavi(view, 't'), ['t3', 't2', 't1'])
  assert.match(view.find({ testId: 't2' })?.text ?? '', /codex · tui · 09:00:00 · https:\/\/x\.it\/a/)

  await view.press({ testId: 'v-negato' })
  assert.deepEqual(chiamate.timeline.at(-1), { esito: 'negato' })

  await view.select({ label: 'Agente' }, 'codex:tui')
  assert.deepEqual(chiamate.timeline.at(-1), { agente: 'codex:tui', esito: 'negato' })
  // vuoto con filtri: azione per toglierli
  assert.match(JSON.stringify(view.tree()), /Nessuna azione con questi filtri/)
  await view.press({ text: 'Togli i filtri' })
  assert.deepEqual(chiamate.timeline.at(-1), {})

  const giri = chiamate.timeline.length
  await view.press({ label: 'Aggiorna' })
  assert.equal(chiamate.timeline.length, giri + 1)
  assert.deepEqual(view.refusals, [])
  await view.unmount()
})

test('dettaglio: un tocco apre l\'azione intera, Indietro torna alla lista', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[] }
  const view = await mount(panel, { host: finto(chiamate), locale: 'it-IT' })
  await view.press({ testId: 'v-__tutte__' })
  await view.press({ testId: 't2' })
  assert.deepEqual(chiamate.timeline.at(-1), { dettaglio: 2 })
  const albero = JSON.stringify(view.tree())
  assert.match(albero, /ls -la x{300}/)
  assert.match(albero, /Sessione di prova/)
  assert.match(albero, /da messaggio-utente: apri x\.it/)
  assert.deepEqual(chiavi(view, 't'), [])
  await view.press({ text: '‹ Indietro' })
  assert.deepEqual(chiavi(view, 't'), ['t3', 't2', 't1'])
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('sezioni orarie: la freccia chiude e riapre la sezione', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[] }
  const view = await mount(panel, { host: finto(chiamate), locale: 'it-IT' })
  await view.press({ testId: 'v-__tutte__' })
  assert.deepEqual(chiavi(view, 't'), ['t3', 't2', 't1'])
  await view.press({ label: 'Chiudi le 09:00' })
  assert.deepEqual(chiavi(view, 't'), [])
  assert.match(JSON.stringify(view.tree()), /09:00/)
  await view.press({ label: 'Apri le 09:00' })
  assert.deepEqual(chiavi(view, 't'), ['t3', 't2', 't1'])
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('timeline: nessun problema, il pannello lo dice e offre tutte', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[] }
  const view = await mount(panel, { host: finto(chiamate), locale: 'it-IT' })
  await view.select({ label: 'Agente' }, 'codex:tui')
  assert.deepEqual(chiamate.timeline.at(-1), { agente: 'codex:tui', soloProblemi: true })
  assert.match(JSON.stringify(view.tree()), /Nessun problema nel periodo selezionato/)
  await view.press({ text: 'Mostra tutte' })
  assert.deepEqual(chiamate.timeline.at(-1), { agente: 'codex:tui' })
  assert.deepEqual(chiavi(view, 't'), ['t2'])
  await view.unmount()
})

test('filtri e scheda ricordati fra un\'apertura e l\'altra', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[] }
  const view = await mount(panel, {
    host: finto(chiamate),
    locale: 'it-IT',
    persisted: { plugin: { vista: '__tutte__', agente: 'codex:tui', scheda: 'timeline' } }
  })
  assert.deepEqual(chiamate.timeline[0], { agente: 'codex:tui' })
  assert.deepEqual(chiavi(view, 't'), ['t2'])
  await view.unmount()
})

test('formattazione: agente, ora, prefissi (italiano)', () => {
  assert.equal(panel.agenteBreve('orca/claude-subagent:Explore'), 'Explore · subagent, Orca')
  assert.equal(panel.agenteBreve('orca/claude:orca'), 'claude · orca')
  assert.equal(panel.agenteBreve('claude-job'), 'claude-job')
  assert.equal(panel.iconaAgente('orca/claude-subagent:Explore'), 'agent')
  assert.equal(panel.iconaAgente('orca/codex:orca_desktop'), 'code')
  assert.equal(panel.iconaAgente('claude-job'), 'calendar')
  assert.equal(panel.iconaAgente('claude:cli'), 'bot')
  assert.equal(panel.cosa('ok', 'Bash', 'git status', ''), 'Bash: git status')
  assert.equal(panel.cosa('', 'WebFetch', '', 'https://x.it'), 'senza-esito · WebFetch: https://x.it')
  assert.equal(panel.chiQuando('claude:cli', '2026-12-09 12:00:00', '2026-12-09', 'it'), 'claude · cli · 12:00:00')
  assert.equal(panel.ora('2026-12-09 12:03:49', '2026-12-09', 'it'), '12:03:49')
  assert.equal(panel.ora('2026-12-08 23:10:05', '2026-12-09', 'it'), 'ieri 23:10')
  assert.equal(panel.ora('2026-11-30 23:10:05', '2026-12-01', 'it'), 'ieri 23:10')
  assert.equal(panel.ora('2026-12-07 08:00:00', '2026-12-09', 'it'), '07/12 08:00')
})

test('prefissi: home e cartelle dell\'impostazione, letti dal worker e non fissi', () => {
  const prefissi = { casa: '/home/user', rimuovi: ['/home/user/project'] }
  assert.equal(
    panel.senzaPrefissi(
      'cd /home/user/project/scripts && /Applications/Orca.app/Contents/Resources/bin/orca x /home/user/.local',
      prefissi
    ),
    'cd scripts && orca x ~/.local'
  )
  // una cartella con lo stesso inizio ma un altro nome non si tocca
  assert.equal(panel.senzaPrefissi('ls /home/username/x /home/user', prefissi), 'ls /home/username/x ~')
  // senza prefissi noti resta solo la cartella di Orca: nessuna home indovinata
  assert.equal(panel.senzaPrefissi('ls /Users/alice/x', undefined), 'ls /Users/alice/x')
  // caratteri speciali nel percorso dell'impostazione
  assert.equal(panel.senzaPrefissi('cat /srv/a.b+c/f', { casa: '/h', rimuovi: ['/srv/a.b+c'] }), 'cat f')
})

test('formattazione in inglese: ieri, giorno e mese, numeri', () => {
  assert.equal(panel.ora('2026-12-08 23:10:05', '2026-12-09', 'en'), 'yesterday 23:10')
  assert.equal(panel.ora('2026-12-07 08:00:00', '2026-12-09', 'en'), '12/07 08:00')
  assert.equal(panel.ora('2026-12-09 12:03:49', '2026-12-09', 'en'), '12:03:49')
  assert.equal(panel.chiQuando('claude:cli', '2026-12-08 12:00:00', '2026-12-09', 'en'), 'claude · cli · yesterday 12:00')
})

test('chi ha aperto: cerca e mostra la provenienza', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[] }
  const view = await mount(panel, { host: finto(chiamate), locale: 'it-IT' })
  await view.select({ label: 'Viste del registro' }, 'aperture')
  await view.type({ label: 'URL da cercare' }, 'https://x.it/a', { submit: true })
  assert.deepEqual(chiamate.apertura, [{ url: 'https://x.it/a' }])
  assert.deepEqual(chiavi(view, 'a'), ['a2'])
  const riga = view.find({ testId: 'a2' })
  assert.equal(riga?.label, 'Bash: https://x.it/a')
  assert.match(riga?.text ?? '', /codex · tui · 09:00:00 · da messaggio-utente/)
  assert.match(JSON.stringify(view.tree()), /da messaggio-utente: apri x\.it \(08:59:00\)/)
  assert.match(JSON.stringify(view.tree()), /1 azione ha aperto questo URL/)
  assert.ok(!/ce ne sono altre/.test(JSON.stringify(view.tree())))
  await view.unmount()
})

test('chi ha aperto oltre 50: il pannello dice che ce ne sono altre (review Codex, R7)', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[] }
  const view = await mount(panel, { host: finto(chiamate, true), locale: 'it-IT' })
  await view.select({ label: 'Viste del registro' }, 'aperture')
  await view.type({ label: 'URL da cercare' }, 'x.it', { submit: true })
  assert.match(JSON.stringify(view.tree()), /le 1 più recenti; ce ne sono altre/)
  await view.unmount()
})

test('chi ha aperto: ricerca ferma al limite di lavoro, il pannello lo dice (second pass Codex, 7)', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[] }
  const view = await mount(panel, { host: finto(chiamate, false, true), locale: 'it-IT' })
  await view.select({ label: 'Viste del registro' }, 'aperture')
  await view.type({ label: 'URL da cercare' }, 'x.it', { submit: true })
  assert.match(JSON.stringify(view.tree()), /Ricerca fermata al limite di lavoro/)
  await view.unmount()
})

test('database assente: messaggio nel pannello, nessun errore', async () => {
  const host = mockHost({
    requests: {
      'registro.timeline': () => ({ ok: false, errore: 'Database assente: /x/azioni.db.' }),
      'registro.chiHaAperto': () => ({ ok: false, errore: 'Database assente: /x/azioni.db.' })
    }
  })
  const view = await mount(panel, { host, locale: 'it-IT' })
  assert.deepEqual(view.errors, [])
  assert.match(view.summary().join('\n'), /Registro non leggibile/)
  assert.match(JSON.stringify(view.tree()), /Database assente/)
  assert.match(JSON.stringify(view.tree()), /Impostazioni, Plugin, Registro azioni/)
  await view.press({ text: 'Riprova' })
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('lingua: la sceglie Orca (env.locale), it solo per l\'italiano', () => {
  assert.equal(linguaDa('it'), 'it')
  assert.equal(linguaDa('it-IT'), 'it')
  assert.equal(linguaDa('IT_it'), 'it')
  assert.equal(linguaDa('en-US'), 'en')
  assert.equal(linguaDa('de-DE'), 'en')
  assert.equal(linguaDa('ita'), 'en')
  assert.equal(linguaDa(undefined), 'en')
  assert.equal(linguaDa(''), 'en')
})

test('dizionari: stesse chiavi in italiano e in inglese, nessun testo vuoto', () => {
  const k = (o: object) => Object.keys(o).sort()
  assert.deepEqual(k(MESSAGGI.it), k(MESSAGGI.en))
  for (const l of ['it', 'en'] as const) {
    for (const [chiave, v] of Object.entries(MESSAGGI[l])) {
      const testo = typeof v === 'function' ? (v as (...a: any[]) => string)('1', '2', '3') : v
      assert.ok(String(testo).length > 0, `${l}.${chiave} è vuoto`)
    }
  }
})

test('pannello in inglese con Orca in inglese: testi, lingua mandata al worker, prefissi del worker', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[], lingue: [] as unknown[] }
  const view = await mount(panel, { host: finto(chiamate), locale: 'en-US' })
  assert.deepEqual(view.errors, [])
  assert.deepEqual(chiamate.lingue, ['en'])
  const albero = JSON.stringify(view.tree())
  assert.match(albero, /Action registry/)
  assert.ok(albero.includes('assets/header-en.png'))
  assert.match(albero, /Last 24 hours/)
  assert.match(albero, /Problems 1/)
  assert.match(albero, /1 problem/)
  assert.match(albero, /of 3 actions · 2 agents/)
  assert.match(albero, /Updated at/)
  assert.ok(!/Registro azioni|Problemi|Aggiornato/.test(albero))
  await view.press({ testId: 'v-__tutte__' })
  assert.deepEqual(chiavi(view, 't'), ['t3', 't2', 't1'])
  await view.press({ label: 'Close 09:00' })
  assert.deepEqual(chiavi(view, 't'), [])
  await view.press({ label: 'Open 09:00' })
  await view.press({ testId: 't2' })
  const dettaglio = JSON.stringify(view.tree())
  assert.match(dettaglio, /\(local time\)/)
  assert.match(dettaglio, /from messaggio-utente: apri x\.it/)
  assert.deepEqual(chiamate.lingue.at(-1), 'en')
  await view.press({ text: '‹ Back' })
  await view.press({ testId: 'v-negato' })
  await view.select({ label: 'Agent' }, 'codex:tui')
  assert.match(JSON.stringify(view.tree()), /No actions match these filters/)
  await view.press({ text: 'Clear filters' })
  await view.select({ label: 'Registry views' }, 'aperture')
  await view.type({ label: 'URL to search' }, 'https://x.it/a', { submit: true })
  assert.match(JSON.stringify(view.tree()), /1 action opened this URL/)
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('pannello in italiano con Orca in italiano: la lingua mandata al worker è it', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[], lingue: [] as unknown[] }
  const view = await mount(panel, { host: finto(chiamate), locale: 'it-IT' })
  assert.deepEqual(chiamate.lingue, ['it'])
  assert.match(JSON.stringify(view.tree()), /Registro azioni/)
  assert.ok(JSON.stringify(view.tree()).includes('assets/header-it.png'))
  await view.unmount()
})

test('i prefissi del worker accorciano i bersagli della timeline', async () => {
  const host = mockHost({
    requests: {
      'registro.timeline': () => ({
        ok: true,
        righe: [{ ...riga(1, 'claude:cli', 'ok'), bersaglio: 'sh /home/user/project/scripts/run.sh /home/user/.cache' }],
        totale: 1,
        totaleFinestra: 1,
        limite: 200,
        agenti: ['claude:cli'],
        esiti: ['ok'],
        conteggi: { ok: 1 },
        oggi: '2026-12-09',
        da: '2026-12-08T09:00:00.000Z',
        generatoAl: '2026-12-09T09:00:00.000Z',
        prefissi: { casa: '/home/user', rimuovi: ['/home/user/project'] }
      })
    }
  })
  const view = await mount(panel, {
    host,
    locale: 'en-US',
    persisted: { plugin: { vista: '__tutte__', agente: '__tutti__', scheda: 'timeline' } }
  })
  assert.equal(view.find({ testId: 't1' })?.label, 'Bash: sh scripts/run.sh ~/.cache')
  await view.unmount()
})

test('periodo persistito, cambio finestra e filtri indipendenti', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[] }
  const view = await mount(panel, {
    host: finto(chiamate), locale: 'it-IT',
    persisted: { plugin: { periodo: '7d', vista: '__tutte__', agente: 'codex:tui' } }
  })
  assert.deepEqual(chiamate.timeline[0], { periodo: '7d', agente: 'codex:tui' })
  for (const periodo of ['30d', 'all', '24h']) {
    await view.select({ label: 'Periodo' }, periodo)
    assert.deepEqual(chiamate.timeline.at(-1), periodo === '24h' ? { agente: 'codex:tui' } : { agente: 'codex:tui', periodo })
  }
  assert.equal(panel.ora('2024-12-07 08:00:00', '2026-12-09', 'it'), '2024-12-07 08:00')
  await view.unmount()
})

test('history paging resets on range change and keeps the selected outcome', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[] }
  const view = await mount(panel, { host: finto(chiamate, false, false, true), locale: 'en-US' })
  await view.select({ label: 'Time range' }, 'all')
  await view.press({ text: 'Older' })
  assert.deepEqual(chiamate.timeline.at(-1), { periodo: 'all', pagina: 1, soloProblemi: true })
  await view.press({ text: 'Newer' })
  assert.deepEqual(chiamate.timeline.at(-1), { periodo: 'all', soloProblemi: true })
  await view.press({ text: 'Older' })
  await view.select({ label: 'Time range' }, '30d')
  assert.deepEqual(chiamate.timeline.at(-1), { periodo: '30d', soloProblemi: true })
  await view.unmount()
})

test('timeline search: submit, page reset, refresh, draft and clear', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[] }
  const view = await mount(panel, {
    host: finto(chiamate, false, false, true), locale: 'it-IT',
    persisted: { plugin: { periodo: 'all', agente: 'claude:desktop' } }
  })
  const campo = { label: 'Comando, file o URL' }
  const filtri = { periodo: 'all', agente: 'claude:desktop', soloProblemi: true }
  await view.press({ text: 'Più vecchie' })
  await view.type(campo, 'git push', { submit: true })
  assert.deepEqual(chiamate.timeline.at(-1), { ...filtri, ricerca: 'git push' })
  await view.type(campo, 'file', { replace: true })
  await view.press({ label: 'Aggiorna' })
  assert.deepEqual(chiamate.timeline.at(-1), { ...filtri, ricerca: 'git push' })
  await view.press({ text: 'Cerca' })
  assert.deepEqual(chiamate.timeline.at(-1), { ...filtri, ricerca: 'file' })
  await view.press({ text: 'Cancella ricerca' })
  assert.deepEqual(chiamate.timeline.at(-1), filtri)
  assert.deepEqual(chiamate.apertura, [])
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('project switch clears workspace and paging but keeps search, time, agent and outcome', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[] }
  const view = await mount(panel, {
    host: finto(chiamate, false, false, true), locale: 'it-IT',
    persisted: { plugin: { periodo: '7d', agente: 'claude:desktop' } }
  })
  const base = { periodo: '7d', agente: 'claude:desktop', soloProblemi: true, ricerca: 'git' }
  await view.type({ label: 'Comando, file o URL' }, 'git', { submit: true })
  await view.select({ label: 'Progetto' }, 'p1')
  await view.select({ label: 'Workspace' }, 'w1')
  assert.deepEqual(chiamate.timeline.at(-1), { ...base, progetto: 'p1', workspace: 'w1' })
  await view.press({ text: 'Più vecchie' })
  assert.deepEqual(chiamate.timeline.at(-1), { ...base, progetto: 'p1', workspace: 'w1', pagina: 1 })
  await view.select({ label: 'Progetto' }, 'p2')
  assert.deepEqual(chiamate.timeline.at(-1), { ...base, progetto: 'p2' })
  await view.select({ label: 'Progetto' }, '__tutti__')
  assert.deepEqual(chiamate.timeline.at(-1), base)
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('delegations: open parent, follow child and return to the original page', async () => {
  const link = (id: number) => ({ id, agente: 'claude:demo', strumento: id === 1 ? 'Agent' : 'Read',
    ts_locale: '2026-12-09 10:00:00', esito: 'ok' })
  const requests: number[][] = []
  const host = mockHost({ requests: {
    'registro.timeline': () => ({ ok: true, righe: [riga(1, 'claude:demo', 'negato')],
      totale: 1, totaleFinestra: 1, limite: 200, agenti: ['claude:demo'], esiti: ['negato'],
      conteggi: { negato: 1 }, oggi: '2026-12-09', da: '', generatoAl: '' }),
    'registro.azione': ({ id, pagina = 0 }: { id: number; pagina?: number }) => {
      requests.push([id, pagina])
      return { ok: true, azione: { ...riga(id, 'claude:demo', 'ok'), runtime: 'claude', sessione: 's',
        titolo: 'demo', bersaglioTagliato: false, urls: [], deleghe: id === 1 ?
          { origine: [], figlie: [link(pagina ? 3 : 2)], totale: 2, pagina, limite: 1 } :
          { origine: [link(1)], figlie: [], totale: 0, pagina, limite: 1 } } }
    }
  } })
  const view = await mount(panel, { host, locale: 'it-IT' })
  await view.press({ testId: 't1' })
  await view.press({ text: 'Più vecchie' })
  await view.press({ testId: 'link-3' })
  assert.match(JSON.stringify(view.tree()), /Chi ha delegato/)
  await view.press({ text: '‹ Indietro' })
  assert.deepEqual(requests.at(-1), [1, 1])
  await view.press({ testId: 'link-3' })
  await view.press({ testId: 'link-1' })
  assert.deepEqual(requests.at(-1), [1, 1])
  await view.press({ text: '‹ Indietro' })
  assert.deepEqual(chiavi(view, 't'), ['t1'])
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('custom dates: apply explicitly, retain filters, reset page, reject impossible dates', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[] }
  const view = await mount(panel, {
    host: finto(chiamate, false, false, true), locale: 'it-IT',
    persisted: { plugin: { agente: 'claude:desktop' } }
  })
  await view.select({ label: 'Periodo' }, 'custom')
  await view.press({ text: 'Più vecchie' })
  const before = chiamate.timeline.length
  await view.type({ label: 'Da' }, '31/02/2026 10:00', { replace: true })
  await view.type({ label: 'A' }, '16/12/2026 10:30', { replace: true })
  await view.press({ text: 'Applica' })
  assert.equal(chiamate.timeline.length, before)
  assert.match(JSON.stringify(view.tree()), /Controlla date e orari/)
  await view.type({ label: 'Da' }, '16/12/2026 10:10', { replace: true })
  await view.press({ text: 'Applica' })
  const expected = { agente: 'claude:desktop', soloProblemi: true, periodo: 'custom',
    intervallo: { inizio: '2026-12-16 10:10', fine: '2026-12-16 10:30' } }
  assert.deepEqual(chiamate.timeline.at(-1), expected)
  await view.type({ label: 'A' }, '15/12/2026 10:30', { replace: true })
  await view.press({ label: 'Aggiorna' })
  assert.deepEqual(chiamate.timeline.at(-1), expected)
  await view.select({ label: 'Periodo' }, 'all')
  assert.deepEqual(chiamate.timeline.at(-1), { agente: 'claude:desktop', soloProblemi: true, periodo: 'all' })
  await view.select({ label: 'Periodo' }, 'custom')
  assert.deepEqual(chiamate.timeline.at(-1), expected)
  assert.deepEqual(view.errors, [])
  await view.unmount()
})

test('custom dates restored in English, damaged settings fall back to 24h', async () => {
  const intervallo = { inizio: '2024-02-29 12:00', fine: '2024-02-29 12:30' }
  for (const valid of [true, false]) {
    const chiamate = { timeline: [] as object[], apertura: [] as object[] }
    const view = await mount(panel, { host: finto(chiamate), locale: 'en-US',
      persisted: { plugin: { periodo: 'custom', intervallo: valid ? intervallo : {} } } })
    assert.deepEqual(chiamate.timeline[0], valid ? { periodo: 'custom', intervallo, soloProblemi: true } : { soloProblemi: true })
    if (valid) {
      await view.type({ label: 'To' }, '2024-02-29 13:15', { replace: true, submit: true })
      assert.deepEqual(chiamate.timeline.at(-1), { periodo: 'custom', soloProblemi: true,
        intervallo: { ...intervallo, fine: '2024-02-29 13:15' } })
    }
    await view.unmount()
  }
})

test('export: confirm, invalidate on filter change, save all chunks or cancel', async () => {
  for (const stato of ['saved', 'cancelled', 'failed']) {
    const richieste: any[] = []
    const host = finto({ timeline: [], apertura: [] }, false, false, true, richieste, stato)
    const view = await mount(panel, { host, locale: 'it-IT' })
    await view.press({ text: 'JSON' })
    assert.equal(richieste[0].soloProblemi, true)
    assert.match(JSON.stringify(view.tree()), /Azioni incluse · 201/)
    await view.press({ testId: 'v-__tutte__' })
    assert.ok(!view.find({ text: 'Salva JSON' }))
    await view.press({ text: 'CSV' })
    await view.press({ text: 'Annulla' })
    assert.equal(host.callsOf('files.saveAs').length, 0)
    await view.press({ text: 'CSV' })
    assert.deepEqual(richieste.at(-1), { lingua: 'it', formato: 'csv', generatoAl: '2026-12-09T09:00:00.000Z' })
    await view.press({ text: 'Salva CSV' })
    assert.deepEqual(host.callsOf('files.saveAs'), [{ suggestedName: 'registro-azioni-2026-12-09.csv', mimeType: 'text/csv', data: 'ab' }])
    assert.equal(JSON.stringify(view.tree()).includes('Esportazione non riuscita.'), stato === 'failed')
    assert.equal(JSON.stringify(view.tree()).includes('File salvato.'), stato === 'saved')
    assert.deepEqual(view.errors, [])
    await view.unmount()
  }
})

test('agent statistics: reveal breakdown and open all outcomes for one agent on page one', async () => {
  const chiamate = { timeline: [] as object[], apertura: [] as object[] }
  const view = await mount(panel, { host: finto(chiamate, false, false, true), locale: 'it-IT' })
  try {
    await view.press({ text: 'Più vecchie' })
    assert.equal(view.findAll({ text: 'Vedi tutte le azioni' }).length, 0)
    await view.press({ text: 'Statistiche per agente' })
    assert.match(JSON.stringify(view.tree()), /1 problema su 2/)
    assert.match(JSON.stringify(view.tree()), /negato 1 · ok 1/)
    await view.press({ testId: 'stat-agent-0' })
    assert.deepEqual(chiamate.timeline.at(-1), { agente: 'claude:desktop' })
    assert.deepEqual(chiavi(view, 't'), ['t3', 't1'])
    assert.ok(view.find({ text: 'Statistiche per agente' }))
    assert.deepEqual(view.errors, [])
  } finally { await view.unmount() }
})
