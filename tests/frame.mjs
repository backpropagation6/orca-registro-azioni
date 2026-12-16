// Run from the repository root with Node 26 and playwright-core in ~/.cache/orca-registro-azioni-devtools.
// All requests are intercepted in memory. Only the fixture SQLite file is opened.
import assert from 'node:assert/strict'
import { readFileSync, mkdirSync } from 'node:fs'
import { createRequire, stripTypeScriptTypes } from 'node:module'
import { homedir } from 'node:os'
import { pathToFileURL } from 'node:url'
import { DatabaseSync } from 'node:sqlite'
import { creaDbFinto, rimuoviDbFinto } from '../src/fixture.ts'
const { chromium } = createRequire(pathToFileURL(homedir() + '/.cache/orca-registro-azioni-devtools/package.json'))('playwright-core')
const ts = (file) => stripTypeScriptTypes(readFileSync(file, 'utf8'))
const worker = ts('src/worker.ts').replace(
  /from '\.\/([a-z]+)'/g,
  (_, name) => "from '" + pathToFileURL('src/' + name + '.ts') + "'"
)
const { default: activate } = await import(
  'data:text/javascript;base64,' + Buffer.from(worker).toString('base64')
)
const requests = new Map(),
  errors = [],
  saved = []
const file = await creaDbFinto({ extraOk: 235, hostInv: {} })
let browser,
  preferences = ''
try {
  const db = new DatabaseSync(file)
  try {
    db.exec(`ALTER TABLE azioni ADD COLUMN cartella TEXT;
 ALTER TABLE azioni ADD COLUMN orca TEXT;
 CREATE TABLE deleghe(figlia TEXT PRIMARY KEY,madre TEXT);
 UPDATE azioni SET cartella='/demo/orca/workspaces/Atlas/checkout',agente='codex' WHERE id<>1;
 UPDATE azioni SET cartella='/demo/code/Studio' WHERE id=1;
 UPDATE azioni SET bersaglio='git push origin main',agente='codex' WHERE id=4;
 UPDATE azioni SET bersaglio='npm run test:checkout', agente='claude-subagent:Builder' WHERE id=3;
 UPDATE azioni SET agente='claude',strumento='Agent',bersaglio='Verifica il checkout' WHERE id=2;
 INSERT INTO deleghe VALUES ('k3','k2');
 UPDATE azioni SET bersaglio='<em>demo</em>' WHERE id=1;`)
    const edit = db.prepare('UPDATE azioni SET ts=?,agente=?,strumento=?,bersaglio=?,esito=? WHERE id=?')
    const cmds = [
      ['claude', 'Edit', 'src/cart.ts'],
      ['codex', 'Bash', 'git status --short'],
      ['claude-subagent:Revisore', 'Read', 'src/services/auth.ts'],
      ['codex', 'Bash', 'npm run build'],
      ['claude', 'Read', 'package.json']
    ]
    for (let i = 0; i < 235; i++) {
      const minutes = 2 + Math.floor(Math.pow(i / 235, 1.35) * 1410)
      edit.run(
        new Date(Date.now() - minutes * 60000).toISOString(),
        ...cmds[i % 5],
        i % 21 ? 'ok' : ['errore', 'negato', 'senza-esito'][(i / 21) % 3],
        100 + i
      )
    }
  } finally {
    db.close()
  }
  activate({
    settings: { get: (k) => (k === 'dbPath' ? file : '') },
    log: console.error,
    panels: { handle: (k, v) => requests.set(k, v) }
  })
  browser = await chromium.launch({ channel: 'chrome', headless: true })
  const p = await browser.newPage({ viewport: { width: 580, height: 910 } })
  p.setDefaultTimeout(4000)
  p.on('pageerror', (err) => errors.push(err.message))
  await p.route('**/*', async (route) => {
    const u = new URL(route.request().url())
    const path = u.pathname.slice(1)
    if (
      u.origin !== 'https://registry.invalid' ||
      !/^(src\/(registro\.(html|css|ts)|icons|paths|protocol|testi)|assets\/funnel\/[\w-]+\.ttf)$/.test(path)
    )
      return route.abort()
    if (path.endsWith('.html') || path.endsWith('.css') || path.endsWith('.ttf'))
      return route.fulfill({ path })
    return route.fulfill({
      body: ts(path.endsWith('.ts') ? path : path + '.ts'),
      contentType: 'text/javascript'
    })
  })
  await p.exposeFunction('request', (k, v) => requests.get(k)(v))
  await p.exposeFunction('getPref', () => preferences)
  await p.exposeFunction('setPref', (_, v) => {
    preferences = v
  })
  await p.exposeFunction('save', (v) => {
    saved.push(v)
    return { status: 'saved' }
  })
  await p.addInitScript(() => {
    window.orca = {
      locale: location.search === '?en' ? 'en-US' : 'it-IT',
      plugin: { request: window.request },
      settings: { get: window.getPref, set: window.setPref },
      files: { saveAs: window.save }
    }
  })
  const base = 'https://registry.invalid/src/registro.html'
  const wait = () => p.waitForSelector('#scroll .entry')
  const click = async (selector) => {
    await p.locator(selector).first().click()
    await p.waitForSelector('header .icon:enabled')
  }
  const shot = async (n) => {
    await p.evaluate(() => document.fonts.ready)
    if (process.argv.includes('--shots')) {
      mkdirSync('.orca/preview', { recursive: true })
      await p.screenshot({ path: '.orca/preview/' + n + '.png' })
    }
  }
  await p.goto(base)
  await wait()
  assert.equal(await p.locator('.bar').count(), 36)
  assert.equal(await p.locator('.entry').count(), 14)
  await shot('problems')
  for (const width of [320, 360, 420, 525, 526, 701]) {
    await p.setViewportSize({ width, height: 860 })
    assert.equal(
      await p.evaluate(() => document.querySelector('main').scrollWidth <= innerWidth),
      true,
      'overflow ' + width
    )
    if (width === 360) await shot('compact')
  }
  await p.setViewportSize({ width: 580, height: 910 })
  await click('.entry:has-text("Builder")')
  await p.locator('dialog .related').first().waitFor()
  await shot('delegation')
  await click('dialog .related')
  await p.locator('dialog pre:has-text("Verifica il checkout")').waitFor()
  await click('dialog .link')
  await p.locator('dialog pre:has-text("npm run test")').waitFor()
  await p.keyboard.press('Escape')
  await click('#facets button:nth-child(2)')
  await p.locator('.pager').first().waitFor()
  await shot('timeline')
  await click('.pager button:last-child')
  await p.waitForFunction(() => document.querySelectorAll('.entry').length === 38)
  await click('header .icon:last-child')
  await click('dialog button:has-text("JSON")')
  await click('dialog button:has-text("Salva JSON")')
  await p.locator('dialog').waitFor({ state: 'hidden' })
  assert.equal(JSON.parse(saved[0].data).length, 238)
  await p.locator('#period').selectOption('all')
  await p.locator('input[type=search]').fill('<em>')
  await p.locator('input[type=search]').press('Enter')
  await p.locator('.entry:has-text("<em>demo</em>")').waitFor()
  assert.equal(await p.locator('em').count(), 0)
  await p.locator('input[type=search]').fill('')
  await wait()
  await click('.filter')
  await p.locator('#filters select').first().selectOption({ label: 'Atlas' })
  await p.waitForFunction(() => document.querySelector('#filters select').value !== '')
  await click('nav button:last-child')
  await p.locator('.agent').first().waitFor()
  await shot('agents')
  await click('.agent')
  await wait()
  assert.ok(await p.locator('#filters select').last().inputValue())
  await click('nav button:nth-child(2)')
  await p.locator('input[type=search]').fill('example.it')
  await p.locator('input[type=search]').press('Enter')
  await p.locator('.entry:has-text("apri il blog")').waitFor()
  await click('nav button:first-child')
  await p.locator('#period').selectOption('custom')
  await p.locator('dialog input').first().fill('2020-01-01T00:00')
  await click('dialog .cta')
  await p.locator('.range').waitFor()
  await shot('custom-range')
  await p.reload()
  await p.locator('.range').waitFor()
  assert.equal(await p.locator('#period').inputValue(), 'custom')
  assert.ok(!preferences.includes('example.it'))
  preferences = ''
  await p.goto(base + '?en')
  await wait()
  assert.equal(await p.locator('h1').textContent(), 'Action registry')
  assert.deepEqual(errors, [])
  console.log(
    'Frame OK: widths, details, delegations, paging, save, literal search, filters, agents, URL provenance, custom dates, restore, English and Italian'
  )
} finally {
  await browser?.close()
  await rimuoviDbFinto(file)
}
