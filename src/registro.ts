import { icon, type Icon } from './icons'
import { linguaDa, testi } from './testi'
import { senzaPrefissi } from './paths'
import {
  estremi,
  minutoLocale,
  periodi,
  periodoValido,
  MAX_RICERCA,
  type Periodo,
  type Intervallo,
  type FiltriTimeline,
  type RispostaTimeline,
  type Riga,
  type RigaApertura,
  type Ambito,
  type RispostaApertura,
  type Azione,
  type PassoDelega,
  type Formato
} from './protocol'

const lingua = linguaDa(orca.locale)
const t = testi(lingua)
const tr = (it: string, en: string) => (lingua === 'it' ? it : en)
const fmt = (n: number) => n.toLocaleString(t.localeNumeri)
const main = document.querySelector('main')!
const modal = document.querySelector('dialog')!
document.documentElement.lang = lingua
document.title = t.titolo

// Registry text, including commands and URLs, is never interpreted as markup.
type Part = Node | string
function el<K extends keyof HTMLElementTagNameMap>(tag: K, cls = '', ...children: Part[]) {
  const x = document.createElement(tag)
  x.className = cls
  x.append(...children)
  return x
}
const span = (cls: string, ...parts: Part[]) => el('span', cls, ...parts)
const div = (cls: string, ...parts: Part[]) => el('div', cls, ...parts)
function button(cls: string, click: () => void, ...parts: Part[]) {
  const b = el('button', cls, ...parts)
  b.type = 'button'
  b.onclick = click
  return b
}
function tool(name: Icon, label: string, click: () => void) {
  const b = button('icon', click, icon(name))
  b.title = label
  b.setAttribute('aria-label', label)
  return b
}
function select(label: string, values: Ambito[], value: string, change: (v: string) => void) {
  const s = el('select')
  s.setAttribute('aria-label', label)
  for (const opt of values) s.add(new Option(opt.label, opt.value))
  s.value = value
  s.onchange = () => change(s.value)
  return s
}
function notice(msg: string, retry?: () => void) {
  const box = div('empty', msg)
  if (retry) box.append(button('link', retry, t.riprova))
  return box
}
const names: Record<string, string> = {
  ok: tr('Riuscito', 'Succeeded'),
  errore: tr('Errore', 'Error'),
  negato: tr('Negato', 'Denied'),
  'senza-esito': tr('Senza esito', 'No outcome'),
  interrotto: tr('Interrotto', 'Interrupted')
}
function outcome(key: string) {
  return Object.hasOwn(names, key) ? names[key] : key || names['senza-esito']
}
function tone(s: string): Icon {
  return s === 'ok' ? 'ok' : s === 'errore' ? 'err' : s === 'negato' ? 'deny' : 'none'
}
function status(s: string) {
  return span('status flex ' + tone(s), icon(tone(s)), outcome(s))
}
function agent(s: string) {
  const raw = s.replace(/^orca\//, '')
  if (raw.startsWith('claude-subagent:')) return raw.slice(16) || raw
  return (
    raw
      .replace(/^claude(?=:|$)/, 'Claude')
      .replace(/^codex(?=:|$)/, 'Codex')
      .replace(':', ' · ') || t.anonimo
  )
}
function agentIcon(s: string) {
  return icon(
    s.includes('subagent') ? 'bot' : s.includes('codex') ? 'code' : s.includes('claude') ? 'star' : 'bot'
  )
}

type Tab = 'timeline' | 'url' | 'agents'
const BAD = '__problemi__',
  ALL = '__tutte__'
let tab: Tab = 'timeline',
  view = BAD,
  period: Periodo = '24h',
  range: Intervallo | undefined
let selected = '',
  project = '',
  workspace = '',
  search = '',
  url = '',
  openFilters = false
let timeline: RispostaTimeline | undefined,
  applied: FiltriTimeline = {}
let revision = 0,
  dialogId = 0,
  loading = false
const collapsed = new Set<string>()
let saves = Promise.resolve()
function remember() {
  const value = JSON.stringify({ tab, view, period, range, selected })
  saves = saves
    .then(() => orca.settings.set('viewPreferences', value))
    .catch(() => {
      feedback.textContent = tr('Preferenze non salvate', 'Preferences not saved')
    })
}
async function restore() {
  try {
    const value = await orca.settings.get('viewPreferences')
    if (typeof value === 'string' && value) {
      const o = JSON.parse(value)
      if (o.tab === 'agents' || o.tab === 'url') tab = o.tab
      if (typeof o.view === 'string' && o.view.length <= 200 && o.view) view = o.view
      if (typeof o.selected === 'string' && o.selected.length <= 200) selected = o.selected
      if (estremi(o.range)) range = { inizio: o.range.inizio, fine: o.range.fine }
      if (periodoValido(o.period) && (o.period !== 'custom' || range)) period = o.period
    }
  } catch {
    feedback.textContent = tr('Preferenze non disponibili', 'Preferences unavailable')
  }
}
const refresh = tool('reload', t.aggiorna, () => load(false))
const download = tool('download', t.exportTitolo, () => exportDialog())
const nav = el('nav')
nav.setAttribute('aria-label', t.schedeViste)
const [first, ...rest] = t.titolo.split(' ')
const title = el('h1', '', span('', first), ' ' + rest.join(' '))
const pulse = icon('timeline', 'pulse')
pulse.setAttribute('viewBox', '0 0 44 28')
pulse.firstElementChild!.setAttribute('d', 'M1 14h10L17 2l9 24 6-12h11')
pulse.firstElementChild!.setAttribute('stroke-width', '3')
const query = el('input')
query.type = 'search'
const searchButton = tool('search', t.chiCerca, submit)
const field = div('field flex', searchButton, query, el('kbd', '', '/'))
const toolbar = div('flex'),
  filters = div(''),
  dates = div(''),
  summary = div('flex'),
  facets = div('flex'),
  list = div(''),
  feedback = span(''),
  footer = el('footer', 'flex')
toolbar.id = 'toolbar'
filters.id = 'filters'
summary.id = 'summary'
facets.id = 'facets'
list.id = 'scroll'
feedback.setAttribute('role', 'status')
main.append(
  el('header', '', div('flex', pulse, title, div('sp'), refresh, download), nav),
  Object.assign(div('', toolbar, dates, filters), { id: 'tools' }),
  summary,
  facets,
  list,
  footer
)

function change(next: Tab) {
  if (tab === next) return
  tab = next
  query.value = tab === 'url' ? url : search
  remember()
  void load()
}
function choose(next: string) {
  view = next
  remember()
  void load()
}
function buildFilters() {
  const isURL = tab === 'url'
  const isStats = tab === 'agents'
  query.maxLength = isURL ? 500 : MAX_RICERCA
  query.placeholder = isURL
    ? t.chiPlaceholder
    : tr('Cerca comando, file o URL', 'Search command, file or URL')
  query.setAttribute('aria-label', isURL ? t.chiCampoLabel : t.cercaTimeline)
  toolbar.replaceChildren(field)
  filters.hidden = isURL || !openFilters
  dates.hidden = true
  if (isURL) {
    toolbar.append(button('action', submit, t.chiCerca))
    return
  }
  const time = select(
    t.periodo,
    periodi.map((value) => ({ value, label: t.periodi[value] })),
    period,
    (v) => {
      if (!periodoValido(v)) return
      if (v === 'custom') {
        custom()
        time.value = period
      } else {
        period = v
        remember()
        void load()
      }
    }
  )
  time.id = 'period'
  const count = [project, workspace, !isStats && selected].filter(Boolean).length
  const filter = button(
    'icon filter' + (openFilters || count ? ' active' : ''),
    () => {
      openFilters = !openFilters
      buildFilters()
    },
    icon('filter'),
    tr('Filtri', 'Filters') + (count ? ' · ' + count : '')
  )
  filter.setAttribute('aria-expanded', String(openFilters))
  toolbar.append(el('label', 'period', icon('clock'), time), filter)
  if (period === 'custom' && range) {
    dates.hidden = false
    dates.replaceChildren(button('range', custom, range.inizio + ' → ' + range.fine))
  }
  if (!openFilters) return
  const menu = (label: string, all: string, opts: Ambito[], key: string, set: (v: string) => void) => {
    const entries = [{ value: '', label: all }, ...opts]
    if (key && !opts.some((o) => o.value === key))
      entries.push({ value: key, label: tr('Fuori periodo', 'Outside range') })
    return select(label, entries, key, (v) => {
      set(v)
      void load()
    })
  }
  filters.replaceChildren(
    menu(t.progetto, t.tuttiProgetti, timeline?.progetti ?? [], project, (v) => {
      project = v
      workspace = ''
    }),
    menu('Workspace', t.tuttiWorkspace, timeline?.workspace ?? [], workspace, (v) => (workspace = v))
  )
  if (!isStats)
    filters.append(
      menu(
        t.agente,
        t.tuttiAgenti,
        (timeline?.agenti ?? []).map((value) => ({ value, label: value })),
        selected,
        (v) => {
          selected = v
          remember()
        }
      )
    )
}
function submit() {
  if (tab === 'url') url = query.value.trim()
  else search = query.value.trim()
  void load()
}
query.onkeydown = (e) => {
  if (e.key === 'Enter' && !e.isComposing) {
    e.preventDefault()
    submit()
  }
}
query.oninput = () => {
  if (!query.value) submit()
}
document.addEventListener('keydown', (e) => {
  if (e.key === '/' && !modal.open && document.activeElement !== query) {
    e.preventDefault()
    query.focus()
  }
})
function dialog(label: string) {
  const token = ++dialogId
  modal.replaceChildren(
    div(
      'flex',
      el('h2', '', label),
      div('sp'),
      tool('close', tr('Chiudi', 'Close'), () => modal.close())
    )
  )
  if (!modal.open) modal.showModal()
  modal.scrollTop = 0
  return token
}
function custom() {
  dialog(t.periodi.custom)
  const end = minutoLocale(new Date())
  function field(label: string, value: string) {
    const input = el('input')
    input.type = 'datetime-local'
    input.value = value.replace(' ', 'T')
    modal.append(el('label', 'date', label, input))
    return input
  }
  const a = field(t.dal, range?.inizio ?? end.slice(0, 10) + ' 00:00'),
    b = field(t.al, range?.fine ?? end)
  const note = div('caption', t.formatoData)
  const apply = button(
    'cta',
    () => {
      const r = { inizio: a.value.replace('T', ' '), fine: b.value.replace('T', ' ') }
      if (!estremi(r)) {
        note.textContent = t.dateNonValide
        return
      }
      range = r
      period = 'custom'
      remember()
      modal.close()
      void load()
    },
    t.applica
  )
  for (const input of [a, b])
    input.onkeydown = (e) => {
      if (e.key === 'Enter') {
        e.preventDefault()
        apply.click()
      }
    }
  modal.append(note, apply)
}
function totals(r: RispostaTimeline) {
  const total = Object.values(r.conteggi).reduce((a, b) => a + b, 0)
  const bad = total - (r.conteggi.ok ?? 0)
  const count =
    tab === 'timeline' && selected ? Number(total > 0) : (r.statistiche?.length ?? r.agenti.length)
  summary.replaceChildren(
    div(
      '',
      div('big', fmt(bad), ' ', span('', bad === 1 ? tr('problema', 'problem') : tr('problemi', 'problems'))),
      div('caption', t.suAzioni(fmt(total), count))
    )
  )
  const g = r.grafico
  if (g) {
    const bars = div('bars'),
      axis = div('axis')
    const peak = Math.max(1, ...g.barre.map((b) => b.totale))
    const when = (i: number) => new Date(g.da + ((g.fino - g.da) * i) / g.barre.length)
    const stamp = (i: number) =>
      when(i).toLocaleString(t.localeNumeri, { dateStyle: 'short', timeStyle: 'short' })
    g.barre.forEach((b, i) => {
      const fill = el('i')
      fill.style.height = (100 * b.totale) / peak + '%'
      if (b.problemi)
        fill.style.background =
          'linear-gradient(to bottom,#ff927a ' + Math.max(3, (100 * b.problemi) / b.totale) + '%,#5d5550 0)'
      const bar = div('bar', fill)
      bar.title =
        stamp(i) +
        ' → ' +
        stamp(i + 1) +
        ' · ' +
        t.problema(fmt(b.problemi)) +
        ' ' +
        t.suTotale(fmt(b.totale))
      bars.append(bar)
    })
    const duration = g.fino - g.da
    for (const i of [0, 12, 24, 36]) {
      const date = when(i)
      const label =
        period === '24h'
          ? i === 36
            ? tr('Ora', 'Now')
            : '−' + ((36 - i) * 2) / 3 + 'h'
          : duration <= 86400000
            ? minutoLocale(date).slice(-5)
            : duration < 3 * 86400000
              ? i === 36
                ? stamp(i)
                : i === 0
                  ? stamp(0)
                  : ''
              : date.toLocaleDateString(
                  t.localeNumeri,
                  duration > 31536000000
                    ? { month: '2-digit', year: '2-digit' }
                    : { day: '2-digit', month: '2-digit' }
                )
      if (label) axis.append(span('', label))
    }
    if (period !== '24h' && duration > 86400000 && duration < 3 * 86400000) {
      axis.replaceChildren(
        span('', minutoLocale(when(0)).slice(8).replace(' ', ' · ')),
        span('', minutoLocale(when(36)).slice(8).replace(' ', ' · '))
      )
    }
    const graph = div('graph', bars, axis)
    graph.setAttribute(
      'aria-label',
      tr('Attività e problemi nel periodo', 'Activity and problems in the period')
    )
    summary.append(graph)
  }
  summary.hidden = false
  if (tab === 'agents') return
  const keys = Object.keys(r.conteggi)
    .filter((k) => k !== 'ok')
    .sort((a, b) => r.conteggi[b] - r.conteggi[a])
  if (view !== ALL && view !== BAD && !keys.includes(view)) keys.push(view)
  const labels = new Map([
    [BAD, tr('Problemi', 'Problems')],
    [ALL, tr('Tutte', 'All')],
    ['errore', tr('Errori', 'Errors')],
    ['negato', tr('Negate', 'Denied')]
  ])
  facets.replaceChildren()
  for (const key of [BAD, ALL, ...keys]) {
    const n = key === BAD ? bad : key === ALL ? total : (r.conteggi[key] ?? 0)
    const chip = button(
      'chip' + (view === key ? ' active' : ''),
      () => choose(key),
      labels.get(key) ?? outcome(key),
      el('b', '', fmt(n))
    )
    if (key !== BAD && key !== ALL) chip.prepend(el('i', 'dot ' + tone(key)))
    chip.setAttribute('aria-pressed', String(view === key))
    facets.append(chip)
  }
  facets.hidden = false
}
function showAgents(r: RispostaTimeline) {
  list.append(div('scopeNote', t.ambitoStatistiche))
  for (const a of r.statistiche ?? []) {
    const bar = div('progress')
    const text = Object.entries(a.esiti)
      .map(([k, v]) => {
        const part = el('i', tone(k))
        part.style.flex = String(v)
        bar.append(part)
        return outcome(k) + ' ' + fmt(v)
      })
      .join(' · ')
    const item = button(
      'agent',
      () => {
        selected = a.agente
        openFilters = true
        view = ALL
        change('timeline')
      },
      agentIcon(a.agente),
      div(
        'sp',
        div('name', agent(a.agente)),
        div('caption', t.problema(fmt(a.problemi)) + ' ' + t.suTotale(fmt(a.totale)) + ' · ' + text),
        bar
      )
    )
    if (a.agente) item.append(icon('right'))
    else item.disabled = true
    item.title = a.agente + ' · ' + t.vediAzioni
    list.append(item)
  }
  if (!r.statistiche?.length) list.append(notice(t.nessunaConFiltriTitolo))
}
function provenance(x: Pick<RigaApertura, 'prov_tipo' | 'prov_descr' | 'prov_ts_locale'>) {
  return x.prov_tipo ? t.provenienza(x.prov_tipo, x.prov_descr, x.prov_ts_locale) : t.nessunaProvenienza
}
function row(x: Riga | RigaApertura) {
  const time = x.ts_locale.slice(11, 19)
  const who = span('who flex', agentIcon(x.agente), span('identity', agent(x.agente)))
  if ('delegata' in x && x.delegata) {
    const via = x.madre ? tr('su delega di ', 'via ') + agent(x.madre) : t.delegata
    const note = span('deleg flex', icon('delegate'), via)
    note.title = via
    who.append(note)
  }
  if ('delegante' in x && x.delegante) who.append(span('deleg flex', icon('delegate'), t.delegante))
  const isUrl = 'prov_tipo' in x
  const target = isUrl ? x.url : senzaPrefissi(x.bersaglio, timeline?.prefissi) || x.url
  // Keep the full prefix in the tooltip and detail. Surface the command
  // after a simple directory change even in narrow sidebars.
  const preview =
    x.strumento === 'Bash' ? target.replace(/^cd (?:[^\s;&|]+|"[^"]+"|'[^']+') && (?=\S)/, '… && ') : target
  const command = (target && x.strumento !== 'Bash' ? x.strumento + ' · ' : '') + (preview || x.strumento)
  const info = span('info', who, span('command', command))
  if (isUrl) info.append(span('caption', provenance(x)))
  const b = button(
    'entry',
    () => detail([{ id: x.id, page: 0 }]),
    span('time', time.slice(0, 5), span('sec', time.slice(5))),
    span('rail ' + tone(x.esito), el('i')),
    info,
    status(x.esito),
    icon('right', 'arrow')
  )
  b.title = x.agente + ' · ' + x.strumento + ' · ' + target
  return b
}
function rows(items: (Riga | RigaApertura)[], today: string) {
  const groups = new Map<string, (Riga | RigaApertura)[]>()
  for (const x of items) {
    const k = x.ts_locale.slice(0, 13)
    if (!groups.has(k)) groups.set(k, [])
    groups.get(k)!.push(x)
  }
  for (const [k, xs] of groups) {
    const day = k.slice(0, 10) === today ? tr('Oggi', 'Today') : k.slice(0, 10)
    const body = div('entries', ...xs.map(row))
    body.hidden = collapsed.has(k)
    const head = button(
      'hour',
      () => {
        body.hidden = !body.hidden
        if (body.hidden) collapsed.add(k)
        else collapsed.delete(k)
        head.firstChild!.replaceWith(icon(body.hidden ? 'right' : 'down'))
        head.setAttribute('aria-expanded', String(!body.hidden))
      },
      icon(body.hidden ? 'right' : 'down'),
      day + ' · ' + k.slice(11) + ':00',
      span('sp'),
      el('small', '', xs.length + (xs.length === 1 ? tr(' azione', ' action') : tr(' azioni', ' actions')))
    )
    head.setAttribute('aria-expanded', String(!body.hidden))
    list.append(head, body)
  }
}
function pager(page: number, limit: number, total: number, go: (page: number) => void) {
  const prev = button('chip', () => go(page - 1), t.precedenti)
  const next = button('chip', () => go(page + 1), t.successive)
  prev.disabled = !page
  next.disabled = (page + 1) * limit >= total
  return div('flex pager', prev, span('sp', fmt(page + 1) + ' / ' + fmt(Math.ceil(total / limit))), next)
}
function renderTimeline(r: RispostaTimeline) {
  totals(r)
  feedback.textContent = t
    .aggiornatoAlle(
      new Date(r.generatoAl).toLocaleTimeString(t.localeNumeri, { hour: '2-digit', minute: '2-digit' })
    )
    .replace('✓ ', '')
  if (tab === 'agents') {
    showAgents(r)
    return
  }
  if (!r.righe.length) {
    const box = notice(t.nessunaConFiltriTitolo)
    if (view !== ALL) box.append(button('link', () => choose(ALL), t.mostraTutte))
    box.append(
      button(
        'link',
        () => {
          search = selected = workspace = project = query.value = ''
          choose(ALL)
        },
        t.togliFiltri
      )
    )
    list.append(box)
  }
  rows(r.righe, r.oggi)
  if (r.totale > r.limite) {
    const pages = () => pager(r.pagina ?? 0, r.limite, r.totale, (p) => load(true, p))
    list.prepend(pages())
    list.append(pages())
  }
  download.disabled = !r.totale || !orca.files
  if (r.totale > r.limite) {
    const start = (r.pagina ?? 0) * r.limite
    feedback.textContent += t.mostrateLe(fmt(start + 1), fmt(start + r.righe.length), fmt(r.totale))
  }
}
function renderLinks(r: RispostaApertura) {
  list.append(
    div(
      'scopeNote',
      r.troncato
        ? t.chiTroncato(r.righe.length)
        : !r.righe.length
          ? t.chiNessuna
          : r.righe.length === 1
            ? t.chiUna
            : t.chiPiu(r.righe.length)
    )
  )
  if (r.parziale) list.append(div('warning', t.chiParziale))
  rows(r.righe, minutoLocale(new Date()).slice(0, 10))
  feedback.textContent = t.chiCampoDescrizione
}
function currentFilters() {
  const f: FiltriTimeline = { lingua, periodo: period }
  if (period === 'custom') f.intervallo = range!
  if (search) f.ricerca = search
  if (project) f.progetto = project
  if (workspace) f.workspace = workspace
  if (tab === 'timeline') {
    if (selected) f.agente = selected
    if (view === BAD) f.soloProblemi = true
    else if (view !== ALL) f.esito = view
  }
  return f
}
async function load(reset = true, page = reset ? 0 : (timeline?.pagina ?? 0)) {
  const id = ++revision
  loading = true
  if (reset) collapsed.clear()
  const top = reset ? 0 : list.scrollTop
  const editing = document.activeElement === query
  const tabs: Tab[] = ['timeline', 'url', 'agents']
  nav.replaceChildren(
    ...tabs.map((key, i) => {
      const b = button(
        key === tab ? 'on' : '',
        () => change(key),
        icon((['timeline', 'url', 'stats'] as const)[i]),
        [t.schedaTimeline, t.schedaApertura, tr('Agenti', 'Agents')][i]
      )
      b.setAttribute('aria-pressed', String(tab === key))
      return b
    })
  )
  download.hidden = tab !== 'timeline'
  download.disabled = true
  refresh.disabled = true
  buildFilters()
  feedback.textContent = t.aggiornamentoInCorso
  const right = button('footAction', () => exportDialog(), icon('download'), t.exportTitolo)
  footer.replaceChildren(icon('clock'), feedback, div('sp'))
  if (editing) query.focus()
  if (reset) {
    summary.hidden = facets.hidden = true
    list.replaceChildren()
  }
  try {
    if (tab === 'url') {
      if (!url) {
        list.replaceChildren(notice(t.chiDescrizione))
        feedback.textContent = t.chiCampoDescrizione
        return
      }
      const result = await orca.plugin.request('registro.chiHaAperto', { url, lingua })
      if (id !== revision) return
      if (!result.ok) throw Error(result.errore)
      list.replaceChildren()
      renderLinks(result)
    } else {
      const filters = currentFilters()
      const result = await orca.plugin.request('registro.timeline', {
        ...filters,
        pagina: page,
        grafico: true
      })
      if (id !== revision) return
      if (!result.ok) throw Error(result.errore)
      timeline = result
      applied = filters
      buildFilters()
      list.replaceChildren()
      renderTimeline(result)
      if (tab === 'timeline' && !download.disabled) footer.append(right)
    }
    list.scrollTop = top
    if (editing && document.activeElement === document.body) query.focus()
  } catch (e) {
    if (id !== revision) return
    summary.hidden = facets.hidden = true
    list.replaceChildren(notice(String(e), () => load()))
    feedback.textContent = tab === 'url' ? t.ricercaNonRiuscita : t.registroNonLeggibile
  } finally {
    if (id === revision) {
      loading = false
      refresh.disabled = false
    }
  }
}
type Step = { id: number; page: number }
async function detail(stack: Step[]) {
  const current = stack[stack.length - 1]
  const token = dialog(t.datiAzione)
  const controls = modal.firstElementChild!
  if (stack.length > 1) modal.append(button('link back', () => detail(stack.slice(0, -1)), t.indietro))
  controls.lastElementChild!.before(tool('reload', t.aggiorna, () => detail(stack)))
  const pending = div('caption', t.caricamentoAzione)
  modal.append(pending)
  try {
    const r = await orca.plugin.request('registro.azione', { id: current.id, pagina: current.page, lingua })
    if (token !== dialogId || !modal.open) return
    if (!r.ok) throw Error(r.errore)
    pending.remove()
    showDetail(r.azione, stack)
  } catch (e) {
    if (token === dialogId) pending.replaceWith(notice(String(e), () => detail(stack)))
  }
}
function showDetail(a: Azione, stack: Step[]) {
  const pair = (k: string, v: Part) => div('kv flex', span('', k), span('', v))
  if (a.bersaglio) modal.append(el('pre', '', a.bersaglio))
  if (a.bersaglioTagliato) modal.append(div('caption', t.primiCaratteri(fmt(20000))))
  modal.append(
    pair(t.esito, status(a.esito)),
    pair(t.strumento, a.strumento),
    pair(t.agente, a.agente || t.anonimo),
    pair(t.runtime, a.runtime || t.nonRegistrato),
    pair(t.sessione, a.titolo || a.sessione || t.nonRegistrata),
    pair(t.quando, t.quandoLocale(a.ts_locale))
  )
  if (a.progetto) modal.append(pair(t.progetto, a.progetto))
  if (a.workspace) modal.append(pair('Workspace', a.workspace))
  const d = a.deleghe
  function link(x: PassoDelega) {
    const i = stack.findIndex((s) => s.id === x.id)
    return button(
      'related',
      () => detail(i >= 0 ? stack.slice(0, i + 1) : [...stack, { id: x.id, page: 0 }]),
      div(
        'sp',
        agent(x.agente) + ' · ' + x.strumento,
        div('caption', x.ts_locale + ' · ' + outcome(x.esito) + ' · #' + x.id)
      ),
      icon('right')
    )
  }
  if (d?.origine.length) modal.append(el('h3', '', t.origineDelega), ...d.origine.map(link))
  if (d?.totale) {
    modal.append(el('h3', '', t.azioniDelegate + ' · ' + fmt(d.totale)), ...d.figlie.map(link))
    if (d.totale > d.limite)
      modal.append(
        pager(d.pagina, d.limite, d.totale, (page) => detail([...stack.slice(0, -1), { id: a.id, page }]))
      )
  }
  if (!d) modal.append(div('caption', t.nessunaDelega))
  if (a.url && !a.urls.some((x) => x.url === a.url)) modal.append(pair('URL', a.url))
  for (const u of a.urls)
    modal.append(div('url', u.url, div('caption', outcome(u.esito) + ' · ' + provenance(u))))
  modal.append(div('caption', t.notaMascherati))
}
function exportDialog() {
  if (!timeline || loading || !timeline.totale || !orca.files) return
  dialog(t.exportTitolo)
  modal.append(
    div('caption', t.exportAvviso(fmt(timeline.totale))),
    div(
      'export flex',
      ...(['csv', 'json'] as const).map((f) => button('cta', () => prepare(f), f.toUpperCase()))
    )
  )
}
async function prepare(formato: Formato) {
  const token = dialog(t.exportTitolo)
  const current = () => token === dialogId && modal.open
  const note = div('caption', t.exportAttesa)
  modal.append(note)
  const generatoAl = timeline!.generatoAl
  try {
    let r = await orca.plugin.request('registro.esporta', { ...applied, formato, generatoAl })
    const parts: string[] = []
    while (current()) {
      if (!r.ok) {
        note.textContent = r.errore
        return
      }
      if (!r.totale) {
        note.textContent = t.exportVuoto
        return
      }
      parts.push(r.dati)
      if (!r.prossimo) {
        const data = parts.join('')
        note.textContent = t.exportAvviso(fmt(r.totale))
        const save = button(
          'cta',
          async () => {
            save.disabled = true
            try {
              const result = await orca.files!.saveAs({
                suggestedName: 'registro-azioni-' + generatoAl.slice(0, 10) + '.' + formato,
                mimeType: formato === 'csv' ? 'text/csv' : 'application/json',
                data
              })
              if (current()) {
                modal.close()
                if (result.status === 'saved') feedback.textContent = t.exportSalvato
              }
            } catch {
              note.textContent = t.exportErrore
              save.disabled = false
            }
          },
          t.exportSalva + ' ' + formato.toUpperCase()
        )
        modal.append(
          div(
            'export flex',
            save,
            button('chip', () => modal.close(), t.exportAnnulla)
          )
        )
        return
      }
      r = await orca.plugin.request('registro.parte', { token: r.prossimo, lingua })
    }
  } catch {
    note.textContent = t.exportErrore
  }
}
modal.onclose = () => {
  if (!modal.open) {
    dialogId++
    modal.replaceChildren()
  }
}
async function init() {
  await restore()
  await load()
  window.setInterval(() => {
    if (!document.hidden && !modal.open && !loading && !document.activeElement?.matches('input,select'))
      void load(false)
  }, 300000)
}
void init()
