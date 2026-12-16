// Prova il worker su un database FINTO (src/fixture.ts), mai su quello vero.
import { assert, mockHost, mountWorker, test } from 'orca/testing'
import * as main from './worker'
import { AGENTE_SENTINELLA, creaDbFinto, rimuoviDbFinto } from './fixture'

const FS = 'node:fs'

async function conWorker<T>(dbPath: string, prova: (w: Awaited<ReturnType<typeof mountWorker>>) => Promise<T>) {
  const host = mockHost({ settings: { dbPath } })
  const worker = await mountWorker(main, { host })
  try {
    return await prova(worker)
  } finally {
    await worker.deactivate()
  }
}

test('timeline: ultime 24 ore, più recente in alto, ora locale, nessuna scrittura', async () => {
  const file = await creaDbFinto()
  const fs = await import(FS)
  const prima = fs.readFileSync(file)
  try {
    await conWorker(file, async (w) => {
      const r: any = await w.request('registro.timeline', {})
      assert.equal(r.ok, true)
      assert.deepEqual(r.righe.map((x: any) => x.id), [4, 3, 2])
      assert.equal(r.totale, 3)
      assert.equal(r.totaleFinestra, 3)
      assert.ok(r.agenti.includes(AGENTE_SENTINELLA))
      assert.ok(!r.agenti.includes('vecchio:fuori-finestra'))
      assert.deepEqual(r.esiti, ['errore', 'negato', 'ok'])
      assert.match(r.righe[0].ts_locale, /^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$/)
      assert.deepEqual(w.refusals, [])
    })
    assert.ok(fs.readFileSync(file).equals(prima), 'il file del database è cambiato')
  } finally {
    await rimuoviDbFinto(file)
  }
})

test('timeline: i filtri valgono prima del taglio a 200', async () => {
  const file = await creaDbFinto({ extraOk: 205 })
  try {
    await conWorker(file, async (w) => {
      const tutte: any = await w.request('registro.timeline', {})
      assert.equal(tutte.righe.length, 200)
      assert.equal(tutte.totale, 205 + 3)
      // «negato» è la riga più recente (10 minuti fa), ma una più vecchia dei 205 extra non si vedrebbe:
      const errore: any = await w.request('registro.timeline', { esito: 'errore' })
      assert.deepEqual(errore.righe.map((x: any) => x.id), [3])
      assert.equal(errore.totale, 1)
      const agente: any = await w.request('registro.timeline', { agente: 'claude-subagent:verificatore' })
      assert.deepEqual(agente.righe.map((x: any) => x.id), [4])
      const entrambi: any = await w.request('registro.timeline', { agente: AGENTE_SENTINELLA, esito: 'errore' })
      assert.deepEqual(entrambi.righe.map((x: any) => x.id), [3])
    })
  } finally {
    await rimuoviDbFinto(file)
  }
})

test('timeline: problemi prima del taglio a 200 e conteggi per esito col solo filtro agente', async () => {
  const file = await creaDbFinto({ extraOk: 205 })
  try {
    await conWorker(file, async (w) => {
      const tutte: any = await w.request('registro.timeline', {})
      assert.deepEqual(tutte.conteggi, { ok: 206, errore: 1, negato: 1 })
      assert.match(tutte.oggi, /^\d{4}-\d\d-\d\d$/)
      const problemi: any = await w.request('registro.timeline', { soloProblemi: true })
      // il negato (10 minuti fa) e l'errore (60 minuti fa) restano, anche dietro 205 ok più recenti
      assert.deepEqual(problemi.righe.map((x: any) => x.id), [4, 3])
      assert.equal(problemi.totale, 2)
      assert.deepEqual(problemi.conteggi, tutte.conteggi)
      const perAgente: any = await w.request('registro.timeline', { agente: 'claude-subagent:verificatore', soloProblemi: true })
      assert.deepEqual(perAgente.conteggi, { negato: 1 })
      assert.deepEqual(perAgente.righe.map((x: any) => x.id), [4])
      const rifiuto: any = await w.request('registro.timeline', ({ soloProblemi: 'sì', lingua: 'it' } as any))
      assert.deepEqual(rifiuto, { ok: false, errore: 'Filtro non valido.' })
      const rifiutoEn: any = await w.request('registro.timeline', ({ soloProblemi: 'sì', lingua: 'en' } as any))
      assert.deepEqual(rifiutoEn, { ok: false, errore: 'Invalid filter.' })
    })
  } finally {
    await rimuoviDbFinto(file)
  }
})

test('azione: riga intera con sessione e URL aperti; id assente o non valido', async () => {
  const file = await creaDbFinto()
  try {
    await conWorker(file, async (w) => {
      const r: any = await w.request('registro.azione', { id: 3, lingua: 'it' })
      assert.equal(r.ok, true)
      assert.equal(r.azione.bersaglio, 'curl esempio\nseconda riga')
      assert.equal(r.azione.bersaglioTagliato, false)
      assert.equal(r.azione.titolo, 'Sessione di prova')
      assert.equal(r.azione.esito, 'errore')
      assert.deepEqual(r.azione.urls.map((u: any) => u.url), ['https://example.it/blog'])
      const due: any = await w.request('registro.azione', { id: 2 })
      assert.equal(due.azione.urls[0].prov_descr, 'apri il blog')
      const manca: any = await w.request('registro.azione', { id: 999, lingua: 'it' })
      assert.equal(manca.ok, false)
      assert.match(manca.errore, /non trovata/)
      const mancaEn: any = await w.request('registro.azione', { id: 999, lingua: 'en' })
      assert.match(mancaEn.errore, /Action 999 not found/)
      const storta: any = await w.request('registro.azione', ({ id: '3', lingua: 'it' } as any))
      assert.deepEqual(storta, { ok: false, errore: 'Azione non valida.' })
      const stortaEn: any = await w.request('registro.azione', ({ id: '3', lingua: 'en' } as any))
      assert.deepEqual(stortaEn, { ok: false, errore: 'Invalid action.' })
    })
  } finally {
    await rimuoviDbFinto(file)
  }
})

test('chi ha aperto: sottodominio e query sì, prefisso a metà parola no, con provenienza', async () => {
  const file = await creaDbFinto()
  try {
    await conWorker(file, async (w) => {
      const r: any = await w.request('registro.chiHaAperto', { url: 'https://example.it/blog/' })
      assert.equal(r.ok, true)
      // k3 (example.it/blog) e k2 (www.example.it/blog/a?x=1) sì; example.it/blogger no.
      assert.deepEqual(r.righe.map((x: any) => x.id), [3, 2])
      const k2 = r.righe.find((x: any) => x.id === 2)
      assert.equal(k2.prov_tipo, 'messaggio-utente')
      assert.equal(k2.prov_descr, 'apri il blog')
      assert.equal(k2.titolo, 'Sessione di prova')
      const vuoto: any = await w.request('registro.chiHaAperto', { url: '   ' })
      assert.equal(vuoto.ok, true)
      assert.deepEqual(vuoto.righe, [])
      assert.equal(vuoto.troncato, false)
      const nessuno: any = await w.request('registro.chiHaAperto', { url: 'non-esiste.example' })
      assert.deepEqual(nessuno.righe, [])
    })
  } finally {
    await rimuoviDbFinto(file)
  }
})

test('chi ha aperto: oltre 50 azioni il worker lo dice (review Codex, R7)', async () => {
  // example.it combacia con k2, k3 e k4 della fixture: 3 + 47 = 50 esatte, 3 + 48 = 51
  const giuste = await creaDbFinto({ extraUrl: 47 })
  try {
    await conWorker(giuste, async (w) => {
      const r: any = await w.request('registro.chiHaAperto', { url: 'example.it' })
      assert.equal(r.righe.length, 50)
      assert.equal(r.troncato, false)
    })
  } finally {
    await rimuoviDbFinto(giuste)
  }
  const troppe = await creaDbFinto({ extraUrl: 48 })
  try {
    await conWorker(troppe, async (w) => {
      const r: any = await w.request('registro.chiHaAperto', { url: 'example.it' })
      assert.equal(r.righe.length, 50)
      assert.equal(r.troncato, true)
      assert.equal(r.righe[0].id, 500)
    })
  } finally {
    await rimuoviDbFinto(troppe)
  }
})

test('chi ha aperto: la ricerca pagina i candidati e salta quelli che combaciano solo con LIKE (review Codex 11 dic, 11)', async () => {
  // 450 azioni più recenti il cui URL contiene example.it/blog ma non lo apre (3 pagine da 200): le due vere stanno dopo
  const file = await creaDbFinto({ extraFalsi: 450 })
  try {
    await conWorker(file, async (w) => {
      const r: any = await w.request('registro.chiHaAperto', { url: 'https://example.it/blog/' })
      assert.equal(r.ok, true)
      assert.deepEqual(r.righe.map((x: any) => x.id), [3, 2])
      assert.equal(r.troncato, false)
    })
  } finally {
    await rimuoviDbFinto(file)
  }
  // molti più di 50 risultati veri e storico lungo: 50 righe, troncato, la più recente per prima
  const tanti = await creaDbFinto({ extraUrl: 460, extraFalsi: 30 })
  try {
    await conWorker(tanti, async (w) => {
      const r: any = await w.request('registro.chiHaAperto', { url: 'example.it' })
      assert.equal(r.righe.length, 50)
      assert.equal(r.troncato, true)
      assert.equal(r.righe[0].id, 500)
      assert.equal(new Set(r.righe.map((x: any) => x.id)).size, 50)
    })
  } finally {
    await rimuoviDbFinto(tanti)
  }
})

test('chi ha aperto: budget di lavoro, ricerca parziale dichiarata (second pass Codex, 7)', async () => {
  const file = await creaDbFinto({ extraFalsi: 450 })
  try {
    const db = await main.apriDb(file)
    try {
      // 450 candidati finti davanti alle due righe vere: con finestre da 100 e 3 finestre non si arriva
      const corto = main.chiHaAperto(db, 'https://example.it/blog/', { finestra: 100, finestreMax: 3 })
      assert.deepEqual(corto.righe, [])
      assert.equal(corto.parziale, true)
      assert.equal(corto.troncato, false)
      const lungo = main.chiHaAperto(db, 'https://example.it/blog/', { finestra: 100, finestreMax: 10 })
      assert.deepEqual(lungo.righe.map((x: any) => x.id), [3, 2])
      assert.equal(lungo.parziale, false)
      // finestre che non dividono il totale: nessuna riga persa o ripetuta
      const dispari = main.chiHaAperto(db, 'https://example.it/blog/', { finestra: 7, finestreMax: 1000 })
      assert.deepEqual(dispari.righe.map((x: any) => x.id), [3, 2])
    } finally {
      db.close()
    }
  } finally {
    await rimuoviDbFinto(file)
  }
})

test('chi ha aperto: ricerca per host, anche sulle righe con host_inv NULL (revisione finale 11 dic, 3)', async () => {
  // 450 falsi più recenti: la prima finestra da 100 non basta e si passa all'indice su host
  const pieno = await creaDbFinto({ extraFalsi: 450, hostInv: {} })
  try {
    const db = await main.apriDb(pieno)
    try {
      const r = main.chiHaAperto(db, 'https://example.it/blog/', { finestra: 100, finestreMax: 3 })
      assert.deepEqual(r.righe.map((x: any) => x.id), [3, 2])
      assert.equal(r.parziale, false)
      const piano = db.prepare(
        "EXPLAIN QUERY PLAN SELECT 1 FROM azioni_url u WHERE u.host_inv = 'it.example' OR (u.host_inv >= 'it.example.' AND u.host_inv < 'it.example/') OR u.host_inv IS NULL"
      ).all().map((x: any) => String(x.detail)).join(' | ')
      assert.ok(piano.includes('azioni_url_host'), piano)
    } finally {
      db.close()
    }
  } finally {
    await rimuoviDbFinto(pieno)
  }
  // k3 scritta da un programma che non conosce la colonna: host_inv NULL, deve comparire lo stesso
  const misto = await creaDbFinto({ extraFalsi: 450, hostInv: { nulle: ['k3'] } })
  try {
    const db = await main.apriDb(misto)
    try {
      const r = main.chiHaAperto(db, 'https://example.it/blog/', { finestra: 100, finestreMax: 3 })
      assert.deepEqual(r.righe.map((x: any) => x.id), [3, 2])
    } finally {
      db.close()
    }
  } finally {
    await rimuoviDbFinto(misto)
  }
})

test('database assente o illeggibile: messaggio, non un crash', async () => {
  const fs = await import(FS)
  await conWorker('/path/that/does/not/exist/azioni.db', async (w) => {
    const r: any = await w.request('registro.timeline', { lingua: 'it' })
    assert.equal(r.ok, false)
    assert.match(r.errore, /Database assente/)
    const en: any = await w.request('registro.timeline', { lingua: 'en' })
    assert.match(en.errore, /Database not found: \/path\/that\/does\/not\/exist\/azioni\.db/)
    const senza: any = await w.request('registro.timeline', {})
    assert.match(senza.errore, /Database not found/, 'senza lingua: inglese')
    const a: any = await w.request('registro.chiHaAperto', { url: 'example.it' })
    assert.equal(a.ok, false)
  })
  const file = await creaDbFinto()
  try {
    fs.writeFileSync(file, 'questo non è un database sqlite, ma testo '.repeat(50))
    await conWorker(file, async (w) => {
      const r: any = await w.request('registro.timeline', { lingua: 'it' })
      assert.equal(r.ok, false)
      assert.match(r.errore, /illeggibile|non riuscita/)
      const en: any = await w.request('registro.timeline', { lingua: 'en' })
      assert.match(en.errore, /unreadable|Could not read/)
    })
  } finally {
    await rimuoviDbFinto(file)
  }
})

test('input non validi: rifiutati con un messaggio', async () => {
  const file = await creaDbFinto()
  try {
    await conWorker(file, async (w) => {
      const a: any = await w.request('registro.timeline', { agente: 'x'.repeat(500) })
      assert.equal(a.ok, false)
      const b: any = await w.request('registro.chiHaAperto', { url: 'x'.repeat(3000) })
      assert.equal(b.ok, false)
    })
  } finally {
    await rimuoviDbFinto(file)
  }
})

test('la connessione è in sola lettura: una scrittura fallisce', async () => {
  const file = await creaDbFinto()
  const fs = await import(FS)
  const prima = fs.readFileSync(file)
  try {
    const db = await main.apriDb(file)
    assert.throws(() => db.exec("DELETE FROM azioni"))
    assert.throws(() => db.exec("INSERT INTO sessioni (sessione) VALUES ('x')"))
    db.close()
    assert.ok(fs.readFileSync(file).equals(prima))
  } finally {
    await rimuoviDbFinto(file)
  }
})

test('tsLocale: fuso esplicito (legale e solare) o quello del computer', () => {
  assert.equal(main.tsLocale('2026-12-09T08:59:20.362Z', 'Europe/Rome'), '2026-12-09 09:59:20')
  assert.equal(main.tsLocale('2026-07-01T10:00:00.000Z', 'Europe/Rome'), '2026-07-01 12:00:00')
  assert.equal(main.tsLocale('2026-12-09T08:59:20.362Z', 'America/New_York'), '2026-12-09 03:59:20')
  assert.equal(main.tsLocale('2026-12-09T08:59:20.362Z', 'UTC'), '2026-12-09 08:59:20')
  assert.match(main.tsLocale('2026-12-09T08:59:20.362Z'), /^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$/)
  assert.equal(main.tsLocale(null), '?')
  assert.equal(main.tsLocale('non-una-data'), 'non-una-data')
})

test('chiaveUrl: senza schema e senza barra finale', () => {
  assert.equal(main.chiaveUrl(' https://x.it/a/ '), 'x.it/a')
  assert.equal(main.chiaveUrl('x.it'), 'x.it')
})

test('leggiPrefissi: un percorso per riga o separato da virgola, senza vuoti né doppioni', () => {
  assert.deepEqual(main.leggiPrefissi('/home/user/project\n /srv/repo ,/home/user/project,,'), ['/home/user/project', '/srv/repo'])
  assert.deepEqual(main.leggiPrefissi(''), [])
  assert.deepEqual(main.leggiPrefissi(undefined), [])
  assert.equal(main.leggiPrefissi('x'.repeat(301)).length, 0)
  assert.equal(main.leggiPrefissi(Array.from({ length: 50 }, (_, i) => `/p${i}`).join('\n')).length, 20)
})

test('i prefissi per il pannello: home dell\'utente e impostazione stripPrefixes', async () => {
  const file = await creaDbFinto()
  try {
    const host = mockHost({ settings: { dbPath: file, stripPrefixes: '/home/user/project\n/srv/repo' } })
    const worker = await mountWorker(main, { host })
    try {
      const r: any = await worker.request('registro.timeline', {})
      assert.equal(r.ok, true)
      assert.deepEqual(r.prefissi.rimuovi, ['/home/user/project', '/srv/repo'])
      assert.equal(typeof r.prefissi.casa, 'string')
      assert.ok(r.prefissi.casa.length > 1, 'la home non è vuota')
      const a: any = await worker.request('registro.chiHaAperto', { url: 'example.it' })
      assert.deepEqual(a.prefissi, r.prefissi)
    } finally {
      await worker.deactivate()
    }
    // senza l'impostazione: nessun prefisso da rimuovere
    await conWorker(file, async (w) => {
      const r: any = await w.request('registro.timeline', {})
      assert.deepEqual(r.prefissi.rimuovi, [])
    })
  } finally {
    await rimuoviDbFinto(file)
  }
})

test('timeline: rolling cutoffs are inclusive and all time includes previous years', async () => {
  const sqlite = 'node:sqlite'
  const { DatabaseSync } = await import(sqlite)
  const db = new DatabaseSync(':memory:')
  try {
    db.exec('CREATE TABLE azioni(id INTEGER PRIMARY KEY, ts TEXT, agente TEXT, esito TEXT, strumento TEXT, bersaglio TEXT, url TEXT)')
    const now = new Date('2026-03-30T12:00:00.000Z')
    const add = db.prepare('INSERT INTO azioni(ts, agente, esito) VALUES (?, ?, ?)')
    for (const days of [1, 7, 30, 400]) {
      const cutoff = now.getTime() - days * 86400000
      add.run(new Date(cutoff).toISOString(), 'a', 'ok')
      add.run(new Date(cutoff - 1).toISOString(), 'b', null)
    }
    for (const [periodo, n] of [['24h', 1], ['7d', 3], ['30d', 5], ['all', 8]] as const) {
      const result = main.timeline(db, { periodo }, now)
      assert.equal(result.totaleFinestra, n)
      assert.equal(result.righe.length, n)
      assert.equal(result.da === null, periodo === 'all')
      assert.equal(result.conteggi.ok, Math.ceil(n / 2))
      const filtered = main.timeline(db, { periodo, agente: 'b', esito: 'senza-esito' }, now)
      assert.equal(filtered.totale, Math.floor(n / 2))
      assert.equal(filtered.righe.length, filtered.totale)
    }
  } finally { db.close() }
})

test('timeline: pages beyond 200, filters, validation and page clamping', async () => {
  const file = await creaDbFinto({ extraOk: 205 })
  try {
    await conWorker(file, async (w) => {
      const first: any = await w.request('registro.timeline', { periodo: 'all' })
      const last: any = await w.request('registro.timeline', { periodo: 'all', pagina: 1 })
      assert.equal(first.righe.length, 200)
      assert.equal(last.righe.length, 9)
      assert.equal(last.righe.at(-1).id, 1)
      assert.equal(new Set([...first.righe, ...last.righe].map(r => r.id)).size, 209)
      const few: any = await w.request('registro.timeline', { periodo: '7d', pagina: 1, soloProblemi: true })
      assert.equal(few.pagina, 0)
      assert.equal(few.totale, 2)
      for (const input of [{ periodo: '90d' }, { periodo: null }, { pagina: -1 }, { pagina: 1.2 }, { pagina: '1' }]) {
        const r: any = await w.request('registro.timeline', input as any)
        assert.equal(r.ok, false)
      }
    })
  } finally { await rimuoviDbFinto(file) }
})

test('search: literal targets, secondary URLs, period and filters before paging', async () => {
  const file = await creaDbFinto({ extraOk: 205 })
  try {
    const sqlite = 'node:sqlite'
    const { DatabaseSync } = await import(sqlite)
    const db = new DatabaseSync(file)
    try {
      db.exec(`INSERT INTO azioni_url(chiave,url) VALUES ('k3','https://docs.example.org/a_b%25'),
        ('k3','https://docs.example.org/a2b%25'), ('k2','https://docs.example.org/read');
        UPDATE azioni SET bersaglio = 'src/Example.ts' WHERE id = 1`)
    } finally { db.close() }
    await conWorker(file, async (w) => {
      const search = async (ricerca: string, extra = {}): Promise<any> =>
        w.request('registro.timeline', { ricerca, ...extra })
      assert.equal((await search(' GIT push ')).righe[0].id, 4)
      assert.equal((await search('example.ts')).totale, 0)
      assert.equal((await search('example.ts', { periodo: '7d' })).totale, 1)
      assert.equal((await search('a_b%25')).totale, 1)
      assert.equal((await search('a_c%25')).totale, 0)
      assert.equal((await search('%')).totale, 1)
      assert.equal((await search("it's")).totale, 0)
      assert.equal((await search('  ')).totale, 208)
      const r = await search('docs.example.org', { agente: AGENTE_SENTINELLA, soloProblemi: true })
      assert.deepEqual(r.conteggi, { ok: 1, errore: 1 })
      assert.equal(r.totaleFinestra, 2)
      assert.equal(r.totale, 1)
      assert.deepEqual(r.righe.map((x: any) => x.id), [3])
      const page = await search('file', { pagina: 1 })
      assert.equal(page.totale, 205)
      assert.equal(page.righe.length, 5)
      for (const ricerca of [true, null, 'x'.repeat(501), 'a\0b']) {
        const bad: any = await w.request('registro.timeline', { ricerca } as any)
        assert.equal(bad.ok, false)
      }
    })
  } finally { await rimuoviDbFinto(file) }
})

test('project scope: inferred roots, explicit Orca metadata, ambiguity and missing context', async () => {
  const file = await creaDbFinto({ extraOk: 205 })
  try {
    const sqlite = 'node:sqlite'
    const { DatabaseSync } = await import(sqlite)
    const db = new DatabaseSync(file)
    try {
      db.exec(`ALTER TABLE azioni ADD COLUMN cartella TEXT;
        ALTER TABLE azioni ADD COLUMN orca TEXT;
        UPDATE azioni SET cartella='/home/demo/code/api/src' WHERE id >= 100;
        UPDATE azioni SET cartella='/home/demo/orca/workspaces/api/fix/lib', orca='invalid' WHERE id=2;
        UPDATE azioni SET cartella='/other/code/api' WHERE id=3;
        UPDATE azioni SET cartella='/unrelated', orca='{"workspace_id":"abc::/home/demo/orca/workspaces/api/fix"}' WHERE id=4`)
    } finally { db.close() }
    await conWorker(file, async (w) => {
      const query = async (filters: object): Promise<any> => w.request('registro.timeline', { periodo: 'all', ...filters })
      const all = await query({})
      assert.equal(all.progetti.length, 3)
      assert.equal(new Set(all.progetti.map((o: any) => o.label)).size, 3)
      assert.ok(!JSON.stringify(all.progetti).includes('/home/demo'))
      const fix = all.workspace.find((o: any) => o.label === 'fix').value
      const byWorkspace = await query({ workspace: fix })
      assert.deepEqual(byWorkspace.righe.map((r: any) => r.id), [4, 2])
      const progetto = (await query({ ricerca: 'git push' })).progetti[0].value
      const scoped = await query({ progetto, pagina: 1 })
      assert.equal(scoped.workspace.length, 2)
      assert.equal(scoped.totaleFinestra, 207)
      assert.equal(scoped.righe.length, 7)
      const combined = await query({ progetto, workspace: fix, soloProblemi: true, ricerca: 'git' })
      assert.equal(combined.totale, 1)
      assert.deepEqual(combined.statistiche, [
        { agente: 'claude-subagent:verificatore', totale: 1, problemi: 1, esiti: { negato: 1 } }
      ])
      assert.equal(combined.righe[0].id, 4)
      assert.equal((await query({ progetto: 'unknown' })).totale, 1)
      assert.equal((await query({ workspace: 'unknown', periodo: '24h' })).totale, 0)
      assert.equal((await query({ progetto: 'bad' })).ok, false)
      assert.equal((await query({ workspace: 42 })).ok, false)
    })
  } finally { await rimuoviDbFinto(file) }
})

test('old schemas can still filter unidentified workspaces', async () => {
  const file = await creaDbFinto()
  try {
    await conWorker(file, async (w) => {
      const r: any = await w.request('registro.timeline', { workspace: 'unknown', lingua: 'it' })
      assert.equal(r.totale, 3)
      assert.equal(r.workspace[0].label, 'Workspace sconosciuto')
    })
  } finally { await rimuoviDbFinto(file) }
})

test('delegations: legacy database, ordered ancestry, direct children, paging and cycles', async () => {
  const file = await creaDbFinto({ extraOk: 12 })
  try {
    await conWorker(file, async (w) => {
      const legacy: any = await w.request('registro.azione', { id: 2 })
      assert.equal(legacy.azione.deleghe, undefined)
    })
    const sqlite = 'node:sqlite'
    const { DatabaseSync } = await import(sqlite)
    const db = new DatabaseSync(file)
    try {
      db.exec(`CREATE TABLE deleghe(figlia TEXT PRIMARY KEY, madre TEXT);
        UPDATE azioni SET strumento='Agent' WHERE id IN (1,2);
        INSERT INTO deleghe VALUES ('k2','k1');
        INSERT INTO deleghe SELECT chiave,'k2' FROM azioni WHERE id>=100;`)
      await conWorker(file, async (w) => {
        const get = async (id: number, pagina = 0): Promise<any> => w.request('registro.azione', { id, pagina })
        const timeline: any = await w.request('registro.timeline', { periodo: 'all' })
        const nested = timeline.righe.find((x: any) => x.id === 2)
        assert.equal(nested.madre, 'vecchio:fuori-finestra')
        assert.equal(nested.delegata, true)
        assert.equal(nested.delegante, true)
        const leaf = (await get(100)).azione.deleghe
        assert.deepEqual(leaf.origine.map((n: any) => n.id), [1, 2])
        assert.equal(leaf.totale, 0)
        const first = (await get(2)).azione.deleghe
        const last = (await get(2, 1)).azione.deleghe
        assert.equal(first.totale, 12)
        assert.equal(first.figlie.length, 10)
        assert.equal(last.figlie.length, 2)
        assert.equal(new Set([...first.figlie, ...last.figlie].map(n => n.id)).size, 12)
        assert.equal((await get(2, -1)).ok, false)
        db.exec("INSERT INTO deleghe VALUES ('k1','k2')")
        assert.equal((await get(100)).azione.deleghe, undefined)
      })
    } finally { db.close() }
  } finally { await rimuoviDbFinto(file) }
})

test('custom range: include first and last minute, exclude adjacent timestamps, count before paging', async () => {
  const file = await creaDbFinto({ extraOk: 205 })
  try {
    const sqlite = 'node:sqlite'
    const { DatabaseSync } = await import(sqlite)
    const db = new DatabaseSync(file)
    const t = new Date(2026, 11, 16, 23, 59).getTime()
    const iso = (delta: number) => new Date(t + delta).toISOString()
    try {
      db.prepare('UPDATE azioni SET ts=?').run(iso(0))
      const change = db.prepare('UPDATE azioni SET ts=? WHERE id=?')
      change.run(iso(-1), 1)
      change.run(iso(119999), 2)
      change.run(iso(120000), 3)
      change.run(iso(59999), 4)
    } finally { db.close() }
    await conWorker(file, async (w) => {
      const inizio = '2026-12-16 23:59'
      const fine = '2026-12-17 00:00'
      const query = async (extra: object): Promise<any> =>
        w.request('registro.timeline', { periodo: 'custom', intervallo: { inizio, fine }, ...extra })
      const r = await query({ pagina: 1, grafico: true })
      assert.equal(r.grafico.barre.length, 36)
      assert.equal(r.grafico.barre[0].totale, 205)
      assert.equal(r.grafico.barre.at(-1).totale, 1)
      assert.equal(r.grafico.barre[17].problemi, 1)
      assert.equal(r.da, iso(0))
      assert.equal(r.finoEscluso, iso(120000))
      assert.equal(r.totaleFinestra, 207)
      assert.equal(r.righe.length, 7)
      assert.deepEqual(r.conteggi, { ok: 206, negato: 1 })
      assert.equal((await query({ agente: AGENTE_SENTINELLA, ricerca: 'example.it' })).totale, 1)
      const single = await query({ intervallo: { inizio, fine: inizio }, soloProblemi: true })
      assert.deepEqual(single.righe.map((x: any) => x.id), [4])
      for (const intervallo of [undefined, {}, null, { inizio: fine, fine: inizio },
        { inizio: '2026-02-29 12:00', fine }, { inizio: '2026-01-01 24:00', fine }, { inizio: 1, fine }]) {
        assert.equal((await query({ intervallo })).ok, false)
      }
      assert.equal((await query({ periodo: 'all' })).ok, false)
    })
  } finally { await rimuoviDbFinto(file) }
})

test('export: all filtered pages, ordered chunks and invalid requests', async () => {
  const file = await creaDbFinto({ extraOk: 600 })
  try {
    await conWorker(file, async w => {
      const generatoAl = new Date().toISOString()
      const input = { generatoAl, formato: 'json' as const, ricerca: 'file', agente: AGENTE_SENTINELLA, esito: 'ok', pagina: 1 }
      let r: any = await w.request('registro.esporta', input)
      assert.equal(r.totale, 600)
      assert.ok(r.prossimo)
      let data = r.dati
      const token = r.prossimo
      assert.equal((await w.request('registro.parte', { token: 'wrong' }) as any).ok, false)
      while (r.prossimo) {
        r = await w.request('registro.parte', { token: r.prossimo })
        assert.equal(r.ok, true)
        data += r.dati
      }
      const rows = JSON.parse(data)
      assert.deepEqual(rows.map((x: any) => x.id), Array.from({ length: 600 }, (_, i) => i + 100))
      assert.equal((await w.request('registro.parte', { token }) as any).ok, false)
      for (const bad of [{ formato: 'xml' }, { generatoAl: 'bad' }, { periodo: 'custom' }, { workspace: 'bad' }]) {
        assert.equal((await w.request('registro.esporta', { ...input, ...bad } as any) as any).ok, false)
      }
    })
  } finally { await rimuoviDbFinto(file) }
})

test('export: multiline targets, spreadsheet formulas, deduplicated URLs and Problems', async () => {
  const file = await creaDbFinto()
  try {
    const sqlite = 'node:sqlite'
    const { DatabaseSync } = await import(sqlite)
    const db = new DatabaseSync(file)
    const target = '  =SUM(1,2) "demo"\n' + 'x'.repeat(320)
    db.prepare('UPDATE azioni SET bersaglio=? WHERE id=3').run(target)
    db.close()
    await conWorker(file, async w => {
      const input = { generatoAl: new Date().toISOString(), soloProblemi: true }
      const csv: any = await w.request('registro.esporta', { ...input, formato: 'csv' })
      assert.ok(csv.dati.startsWith('\uFEFFid,timestamp_utc,'))
      assert.ok(csv.dati.includes('"\'  =SUM(1,2) ""demo""\n'))
      const json: any = await w.request('registro.esporta', { ...input, formato: 'json' })
      const rows = JSON.parse(json.dati)
      assert.deepEqual(rows.map((x: any) => x.id), [4, 3])
      assert.equal(rows[1].target, target)
      assert.deepEqual(rows[1].urls, ['https://example.it/blog'])
    })
  } finally { await rimuoviDbFinto(file) }
})

test('agent statistics: whole scope before agent, outcome and pagination, including missing values', async () => {
  const file = await creaDbFinto({ extraOk: 205 })
  try {
    const sqlite = 'node:sqlite'
    const { DatabaseSync } = await import(sqlite)
    const db = new DatabaseSync(file)
    db.exec("UPDATE azioni SET agente=NULL, esito=NULL WHERE id=100")
    db.close()
    await conWorker(file, async w => {
      const t: any = await w.request('registro.timeline', { agente: AGENTE_SENTINELLA, esito: 'ok', pagina: 1 })
      assert.equal(t.righe.length, 5)
      assert.equal(t.totaleFinestra, 208)
      assert.deepEqual(t.statistiche, [
        { agente: AGENTE_SENTINELLA, totale: 206, problemi: 1, esiti: { errore: 1, ok: 205 } },
        { agente: '', totale: 1, problemi: 1, esiti: { 'senza-esito': 1 } },
        { agente: 'claude-subagent:verificatore', totale: 1, problemi: 1, esiti: { negato: 1 } }
      ])
      const all: any = await w.request('registro.timeline', { periodo: 'all', soloProblemi: true })
      assert.equal(all.statistiche.at(-1).agente, 'vecchio:fuori-finestra')
      assert.equal(all.statistiche.at(-1).problemi, 0)
    })
  } finally { await rimuoviDbFinto(file) }
})

// Ensure the comparisons exercise the indexed path above the small-window cutoff.
const storicoAmbiti = `
  CREATE INDEX azioni_ts ON azioni(ts);
  WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<20000)
  INSERT INTO azioni(chiave, ts, cartella, strumento, esito, agente)
  SELECT 'bulk-'||i, (SELECT ts FROM azioni WHERE id=2), '/demo/code/other', 'Read', 'ok', 'demo' FROM n;`

test('indexed contexts preserve menus, pages, search, outcomes and JSON export', async () => {
  const file = await creaDbFinto({ extraOk: 205 })
  try {
    const sqlite = 'node:sqlite'
    const { DatabaseSync } = await import(sqlite)
    const update = (sql: string) => {
      const db = new DatabaseSync(file)
      try { db.exec(sql) } finally { db.close() }
    }
    update(`ALTER TABLE azioni ADD COLUMN cartella TEXT;
      ALTER TABLE azioni ADD COLUMN orca TEXT;
      UPDATE azioni SET cartella='/demo/code/app' WHERE id >= 100;
      UPDATE azioni SET cartella='/demo/code/app', orca='invalid' WHERE id=2;
      UPDATE azioni SET orca='{"workspace_id":"opaque"}' WHERE id=3;
      UPDATE azioni SET cartella='/demo/orca/workspaces/app/fix' WHERE id=4;` + storicoAmbiti)
    await conWorker(file, async w => {
      const query = async (filters: object): Promise<any> =>
        w.request('registro.timeline', { periodo: 'all', ...filters })
      const all = await query({})
      const progetto = all.progetti.find((o: any) => o.label === 'app').value
      const workspace = all.workspace.find((o: any) => o.label === 'fix').value
      const snapshot = async () => {
        const out = []
        for (const filters of [{ progetto, pagina: 1 }, { workspace }, { progetto, workspace, soloProblemi: true },
          { progetto, ricerca: 'git' }, { progetto, ricerca: 'missing' }, { progetto: 'unknown' },
          { workspace: 'unknown', periodo: '24h' }, { progetto, esito: 'ok', agente: AGENTE_SENTINELLA }]) {
          const { generatoAl, da, ...t } = await query(filters)
          assert.ok(t.ok)
          out.push(t)
        }
        const json: any = await w.request('registro.esporta', { formato: 'json', generatoAl: all.generatoAl, workspace })
        assert.ok(json.ok)
        assert.deepEqual(JSON.parse(json.dati).map((r: any) => r.id), [4])
        return [...out, json]
      }
      const before = await snapshot()
      update('CREATE INDEX azioni_ambito_ts ON azioni(cartella, orca, ts)')
      assert.deepEqual(await snapshot(), before)
      update("UPDATE azioni SET orca=NULL, cartella=NULL WHERE id=4")
      assert.equal((await query({ workspace })).totale, 0)
      assert.equal((await query({ progetto: 'unknown' })).totale, 3)
    })
  } finally { await rimuoviDbFinto(file) }
})

test('indexed contexts: more than 400 raw keys still include the last workspace', async () => {
  const file = await creaDbFinto({ extraOk: 405 })
  try {
    const sqlite = 'node:sqlite'
    const { DatabaseSync } = await import(sqlite)
    const db = new DatabaseSync(file)
    try {
      db.exec(`ALTER TABLE azioni ADD COLUMN cartella TEXT;
        ALTER TABLE azioni ADD COLUMN orca TEXT;
        CREATE INDEX azioni_ambito_ts ON azioni(cartella, orca, ts);
        UPDATE azioni SET cartella='/demo/code/app', orca='{"pane":' || id || '}' WHERE id>=100;
        UPDATE azioni SET cartella='/demo/orca/workspaces/app/last' WHERE id=504;` + storicoAmbiti)
    } finally { db.close() }
    await conWorker(file, async w => {
      const t: any = await w.request('registro.timeline', {})
      const workspace = t.workspace.find((v: any) => v.label === 'last').value
      const filtered: any = await w.request('registro.timeline', { workspace })
      assert.equal(filtered.totale, 1)
      assert.equal(filtered.righe[0].id, 504)
    })
  } finally { await rimuoviDbFinto(file) }
})

test('trigram search agrees with literal search across pages, scopes, URL edits and exports', async () => {
  const file = await creaDbFinto({ extraOk: 2010 })
  try {
    const sqlite = 'node:sqlite'
    const { DatabaseSync } = await import(sqlite)
    const update = (sql: string) => {
      const db = new DatabaseSync(file)
      try { db.exec(sql) } finally { db.close() }
    }
    update(`UPDATE azioni SET bersaglio='ßÄÉ "OR" 🚀🌍a fooXbar %_x' WHERE id=1;
      INSERT INTO azioni_url(chiave,url) VALUES ('k3','https://docs.example.org/extra'),
        ('k3','https://docs.example.org/extra2')`)
    await conWorker(file, async w => {
      const search = async (ricerca: string, extra = {}) => {
        const r: any = await w.request('registro.timeline', { periodo: 'all', ricerca, ...extra })
        assert.equal(r.ok, true)
        const { generatoAl, ...rest } = r
        return rest
      }
      const snapshot = async () => {
        const rows = []
        for (const q of ['GIT push', 'extra', 'example.it', '%_x', '"OR"', '🚀🌍a', 'ßÄÉ', 'ßäé',
          'fooXbar', 'foo bar', 'foo AND bar', 'a', 'it', 'git*', 'abc" OR "xyz', 'file']) {
          rows.push(await search(q))
        }
        rows.push(await search('file', { pagina: 2, workspace: 'unknown' }))
        rows.push(await search('example.it', { soloProblemi: true, agente: AGENTE_SENTINELLA }))
        const json: any = await w.request('registro.esporta', {
          generatoAl: new Date().toISOString(), formato: 'json', periodo: 'all', ricerca: 'extra'
        })
        assert.equal(json.totale, 1)
        return [...rows, json]
      }
      const before = await snapshot()
      update(`CREATE VIRTUAL TABLE azioni_ricerca USING fts5(bersaglio,url,content='azioni',
        content_rowid='id',tokenize='trigram',detail=none,columnsize=0);
        INSERT INTO azioni_ricerca(azioni_ricerca) VALUES('rebuild')`)
      assert.deepEqual(await snapshot(), before)
      update("DELETE FROM azioni_url WHERE url LIKE '%/extra%'")
      assert.equal((await search('extra')).totale, 0)
      assert.equal((await search('fooXbar', { periodo: '24h' })).totale, 0)
    })
  } finally { await rimuoviDbFinto(file) }
})

test('chart totals follow selected agent and search but precede outcome and paging', async () => {
  const file = await creaDbFinto({extraOk: 205})
  try {
    await conWorker(file,async w=>{
      for(const filters of [{}, {agente:AGENTE_SENTINELLA}, {ricerca:'file'}, {workspace:'unknown'}]){
        const r:any=await w.request('registro.timeline',{...filters,periodo:'all',soloProblemi:true,grafico:true})
        assert.equal(r.ok,true)
        assert.equal(r.grafico.barre.reduce((s:number,b:any)=>s+b.totale,0),Object.values(r.conteggi).reduce((s:number,n:any)=>s+n,0))
        assert.equal(r.grafico.barre.reduce((s:number,b:any)=>s+b.problemi,0),r.totale)
      }
    })
  } finally {await rimuoviDbFinto(file)}
})
