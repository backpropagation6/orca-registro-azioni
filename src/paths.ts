import type { PrefissiPercorso } from './protocol'

/** Un percorso con la barra finale, per toglierlo da un testo senza spezzare un nome a metà. */
const conBarra = (p: string): string => (p.endsWith('/') ? p : p + '/')
const regexEscape = (p: string): string => p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/**
 * Toglie i prefissi lunghi che rendono uguali righe diverse. Quali: le cartelle dell'impostazione
 * `stripPrefixes` (spariscono), la cartella dell'app Orca (sparisce) e la home dell'utente (diventa `~`),
 * come le ha lette il worker. Senza `prefissi` resta solo la cartella di Orca.
 */
export function senzaPrefissi(s: string, prefissi: PrefissiPercorso | undefined): string {
  let out = s
  for (const p of prefissi?.rimuovi ?? []) {
    if (p) out = out.replace(new RegExp(regexEscape(conBarra(p)), 'g'), '')
  }
  out = out.replace(/\/Applications\/Orca\.app\/Contents\/Resources\/bin\//g, '')
  const casa = prefissi?.casa?.replace(/\/+$/, '')
  if (casa) out = out.replace(new RegExp(regexEscape(casa) + '(?=/|\\s|$)', 'g'), '~')
  return out
}
