// Solo per test e check: crea un database FINTO nello schema del registro (mai quello vero).
// Il worker non lo importa. Contiene un agente sentinella: se compare nel pannello, si è letto
// il database finto e non il registro vero dell'utente.
export const AGENTE_SENTINELLA = 'sentinella:db-finto'

export interface FinteOpzioni {
  /** Righe `ok` recenti da aggiungere oltre alle tre di base (per provare il taglio a 200). */
  extraOk?: number
  /** Azioni recenti in più che aprono example.it/pagina-N (per provare il taglio a 50 di «chi ha aperto»). */
  extraUrl?: number
  /** Azioni più recenti di tutte il cui URL combacia con LIKE ma non con la regola (example.it.altro.example): per provare la paginazione. */
  extraFalsi?: number
  /** Aggiunge la colonna `host_inv` con il suo indice, come il raccoglitore recente; le chiavi elencate restano a NULL (righe scritte da un altro programma). */
  hostInv?: { nulle?: string[] }
}

/** Crea la cartella e il file; restituisce il percorso assoluto del database finto. */
export async function creaDbFinto(opzioni: FinteOpzioni = {}): Promise<string> {
  const spec = { fs: 'node:fs', os: 'node:os', path: 'node:path', sqlite: 'node:sqlite' }
  const fs = await import(spec.fs)
  const os = await import(spec.os)
  const path = await import(spec.path)
  const { DatabaseSync } = await import(spec.sqlite)
  const cartella: string = fs.mkdtempSync(path.join(os.tmpdir(), 'registro-finto-'))
  const file: string = path.join(cartella, 'finto.db')
  const db = new DatabaseSync(file)
  db.exec(`
    CREATE TABLE azioni (id INTEGER PRIMARY KEY, chiave TEXT NOT NULL UNIQUE, runtime TEXT, sessione TEXT,
      ts TEXT, agente TEXT, strumento TEXT NOT NULL, bersaglio TEXT, url TEXT, esito TEXT);
    CREATE TABLE azioni_url (chiave TEXT NOT NULL, url TEXT NOT NULL, prov_tipo TEXT, prov_rif TEXT,
      prov_ts TEXT, prov_descr TEXT, esito TEXT, UNIQUE(chiave, url));
    CREATE TABLE sessioni (sessione TEXT PRIMARY KEY, runtime TEXT, titolo TEXT);
  `)
  const ora = Date.now()
  const iso = (menoMinuti: number) => new Date(ora - menoMinuti * 60000).toISOString()
  const ins = db.prepare(
    'INSERT INTO azioni (id, chiave, runtime, sessione, ts, agente, strumento, bersaglio, url, esito) VALUES (?,?,?,?,?,?,?,?,?,?)'
  )
  // Fuori finestra (30 ore fa): non deve comparire.
  ins.run(1, 'k1', 'claude', 's1', iso(30 * 60), 'vecchio:fuori-finestra', 'Bash', 'ls', null, 'ok')
  ins.run(2, 'k2', 'claude', 's1', iso(120), AGENTE_SENTINELLA, 'WebFetch', 'fetch', 'https://www.example.it/blog/a?x=1', 'ok')
  ins.run(3, 'k3', 'claude', 's1', iso(60), AGENTE_SENTINELLA, 'Bash', 'curl esempio\nseconda riga', 'https://example.it/blog', 'errore')
  ins.run(4, 'k4', 'codex', 's2', iso(10), 'claude-subagent:verificatore', 'Bash', 'git push', null, 'negato')
  for (let i = 0; i < (opzioni.extraOk ?? 0); i++) {
    ins.run(100 + i, `x${i}`, 'claude', 's1', iso(5 + i * 0.001), AGENTE_SENTINELLA, 'Read', `file${i}`, null, 'ok')
  }
  const u = db.prepare(
    'INSERT INTO azioni_url (chiave, url, prov_tipo, prov_rif, prov_ts, prov_descr, esito) VALUES (?,?,?,?,?,?,?)'
  )
  u.run('k2', 'https://www.example.it/blog/a?x=1', 'messaggio-utente', null, iso(125), 'apri il blog', 'ok')
  u.run('k3', 'https://example.it/blog', null, null, null, null, 'errore')
  u.run('k4', 'https://example.it/blogger', 'testo-agente', null, iso(11), 'prefisso a metà parola', 'ok')
  for (let i = 0; i < (opzioni.extraUrl ?? 0); i++) {
    const url = `https://example.it/pagina-${i}`
    ins.run(500 + i, `y${i}`, 'claude', 's1', iso(3 + i * 0.001), AGENTE_SENTINELLA, 'WebFetch', 'fetch', url, 'ok')
    u.run(`y${i}`, url, null, null, null, null, 'ok')
  }
  for (let i = 0; i < (opzioni.extraFalsi ?? 0); i++) {
    const url = `https://example.it.altro.example/p-${i}`
    ins.run(2000 + i, `f${i}`, 'claude', 's1', iso(1 + i * 0.001), AGENTE_SENTINELLA, 'WebFetch', 'fetch', url, 'ok')
    u.run(`f${i}`, url, null, null, null, null, 'ok')
  }
  db.prepare('INSERT INTO sessioni (sessione, runtime, titolo) VALUES (?,?,?)').run('s1', 'claude', 'Sessione di prova')
  if (opzioni.hostInv) {
    db.exec('ALTER TABLE azioni_url ADD COLUMN host_inv TEXT; CREATE INDEX azioni_url_host ON azioni_url(host_inv);')
    const nulle = new Set(opzioni.hostInv.nulle ?? [])
    const agg = db.prepare('UPDATE azioni_url SET host_inv = ? WHERE chiave = ? AND url = ?')
    for (const r of db.prepare('SELECT chiave, url FROM azioni_url').all() as { chiave: string; url: string }[]) {
      if (nulle.has(r.chiave)) continue
      const host = r.url.replace(/^[A-Za-z][A-Za-z0-9+.-]{0,20}:\/\//, '').split(/[/?#]/, 1)[0]
      agg.run(host.split('.').reverse().join('.'), r.chiave, r.url)
    }
  }
  db.close()
  return file
}

export async function rimuoviDbFinto(file: string): Promise<void> {
  const spec = { fs: 'node:fs', path: 'node:path' }
  const fs = await import(spec.fs)
  const path = await import(spec.path)
  fs.rmSync(path.dirname(file), { recursive: true, force: true })
}
