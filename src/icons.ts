const icons = {
  reload: 'M20 5v5h-5 M20 10a8 8 0 1 0-1 7',
  download: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  timeline: 'M2 12h5l3-8 5 16 3-8h4',
  url: 'M9 15l6-6M8 11l-2 2a4 4 0 0 0 6 6l3-3M16 13l3-3a4 4 0 0 0-6-6l-3 3',
  stats: 'M4 20v-6m8 6V4m8 16V9',
  search: 'M18 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M16 16l5 5',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
  filter:
    'M3 7h3m5 0h10M3 17h10m5 0h3M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0M18 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0',
  right: 'M9 5l7 7-7 7',
  down: 'M5 9l7 7 7-7',
  close: 'M6 6l12 12M6 18L18 6',
  err: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v6m0 3v.2',
  deny: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M6 6l12 12',
  ok: 'M4 12l5 5 11-11',
  none: 'M4 12h16',
  delegate: 'M5 4v8q0 4 4 4h10m-5-5 5 5-5 5',
  bot: 'M4 7h16v13H4zM12 7V3M8 12v2m8-2v2M1 12v3m22-3v3',
  code: 'M4 6l8-4 8 4v12l-8 4-8-4zM8 10l3 2-3 2m5 0h3',
  star: 'M2 12h20M12 2v20M5 5l14 14m0-14L5 19M3 8l18 8M3 16l18-8M8 3l8 18M16 3l-8 18',
  info: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5m0-9v.3'
}

export type Icon = keyof typeof icons
export function icon(name: Icon, cls = '') {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  const path = document.createElementNS(svg.namespaceURI, 'path')
  svg.setAttribute('viewBox', '0 0 24 24')
  svg.setAttribute('class', cls)
  svg.setAttribute('aria-hidden', 'true')
  path.setAttribute('d', icons[name])
  path.setAttribute('fill', 'none')
  path.setAttribute('stroke', 'currentColor')
  path.setAttribute('stroke-width', '1.75')
  path.setAttribute('stroke-linecap', 'round')
  path.setAttribute('stroke-linejoin', 'round')
  svg.append(path)
  return svg
}
