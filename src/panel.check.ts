// `orca plugin check` monta il worker VERO su un host finto: ogni scenario punta le impostazioni
// a un database finto (src/fixture.ts, con l'agente sentinella) o a un percorso inesistente.
// Mai il registro vero dell'utente.
import { defineCheck } from 'orca/testing'
import { creaDbFinto } from './fixture'

const finto = await creaDbFinto()
const molte = await creaDbFinto({ extraOk: 250 })

// Acceptance run (docs/acceptance.md): REGISTRO_CHECK_DB points at a database that the collector
// produced in a throwaway home; the check then renders the panel on it. Unset: not part of the check.
const env = (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env
const prodotto = env?.REGISTRO_CHECK_DB

export default defineCheck({
  ...(prodotto ? { 'db from the collector': { settings: { dbPath: prodotto }, persisted: { plugin: { vista: '__tutte__' } } } } : {}),
  'db finto': { settings: { dbPath: finto } },
  'db finto, oltre 200 righe': { settings: { dbPath: molte } },
  'history with pages': { settings: { dbPath: molte }, persisted: { plugin: { periodo: 'all', vista: '__tutte__' } } },
  'custom range': { settings: { dbPath: finto }, persisted: { plugin: { periodo: 'custom', intervallo: { inizio: '2026-01-01 00:00', fine: '2026-12-31 23:59' } } } },
  'db assente': { settings: { dbPath: '/path/that/does/not/exist/azioni.db' } }
})
