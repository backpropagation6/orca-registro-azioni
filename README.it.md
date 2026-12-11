# Registro azioni per Orca

[English](README.md)

Un pannello di Orca in sola lettura che mostra cosa hanno fatto i tuoi agenti di codice, più un piccolo raccoglitore autonomo che riempie il registro. Hai una timeline delle ultime 24 ore (prima i problemi), una ricerca di quali azioni hanno aperto un dato URL e il dettaglio di ogni azione.

Ha due parti:

- **Il pannello** (`orca-plugin.json`, `src/`): un plugin di Orca. Legge un file SQLite in sola lettura e non scrive mai.
- **Il raccoglitore** (`collector/`): Python 3, solo libreria standard. Un hook di Claude Code registra ogni chiamata di strumento mentre avviene, e `ingest.py` costruisce il registro SQLite dalle righe dell'hook, dalle trascrizioni di Claude Code e dai file di sessione di Codex.

## Requisiti

- Orca 1.4.248 o successivo (il valore `engines` del manifest). Il pannello è stato provato per ultimo con la 1.4.304.
- Python 3.9 o successivo per il raccoglitore. I test sono stati eseguiti con Python 3.9.6 su macOS.
- Claude Code, se vuoi l'hook dal vivo. Le sessioni di Codex sono lette da `~/.codex/sessions` da `ingest.py`; `install.py` non registra un hook per Codex.
- Sviluppato e provato su macOS. Il raccoglitore usa solo la libreria standard e potrebbe girare altrove, ma non è provato. Il LaunchAgent opzionale è solo per macOS. Il percorso predefinito del database delle identità agente di Orca (serve a riconoscere gli agenti lanciati da Orca) è quello di macOS; senza, gli agenti non vengono segnati come lanciati da Orca.

## Installazione

1. **Il plugin.** In un terminale: `orca plugin install backpropagation6/orca-registro-azioni`. Orca elenca cosa chiede il plugin e stampa un comando di approvazione. Controlla che siano solo il profilo `trusted-worker`, il pannello e la capability `settings:own`, poi ripeti il comando con il fingerprint stampato. Il worker gira con i permessi del tuo utente (è il significato di `trusted-worker`), apre un file in sola lettura e non avvia processi.
2. **Il raccoglitore.** Da un clone di questo repository: `python3 collector/install.py`. Mostra come diff la modifica che vuole fare al `settings.json` di Claude Code (in `$CLAUDE_CONFIG_DIR` se impostata, altrimenti nella cartella di configurazione predefinita di Claude Code nella tua home), chiede conferma, fa una copia di sicurezza con data accanto al file e poi scrive. Aggiunge `collector/hook.py` come hook `PostToolUse` e `PostToolUseFailure` (matcher `*`, asincrono, timeout di 5 secondi). Lanciarlo due volte lascia una sola voce. La scrittura è atomica e serializzata con un file di lock; se `settings.json` cambia dopo che hai visto il diff, la voce viene unita al contenuto aggiornato, e se continua a cambiare non si scrive nulla. Un `settings.json` che è un link simbolico viene rifiutato (verrebbe sostituito da un file normale): modifica a mano il file di destinazione oppure punta `CLAUDE_CONFIG_DIR` a una cartella con un file normale. `--yes` salta la domanda, `--dry-run` stampa soltanto.
3. **LaunchAgent opzionale (macOS).** Dopo il passo sulle impostazioni, `install.py` chiede se installare anche un LaunchAgent che lancia `ingest.py` ogni 600 secondi. La risposta è separata dalla conferma delle impostazioni; `--yes` non la implica, e `--launchagent` la sceglie senza domanda. Con `--dry-run` stampa il plist e i comandi `launchctl` invece di eseguirli. Senza LaunchAgent, lancia `python3 collector/ingest.py` quando vuoi aggiornare il registro.
4. Usa Claude Code come al solito, lancia `python3 collector/ingest.py` e apri il pannello dalla barra laterale destra di Orca.

### Disinstallazione

`python3 collector/install.py --uninstall` toglie solo le voci il cui comando ha la forma scritta dall'installer (esattamente due parole: un interprete Python, poi questa copia di `hook.py`; un comando più lungo che cita soltanto il percorso non viene toccato), e il LaunchAgent solo se il suo plist punta a questa copia di `ingest.py` (quello di un altro clone resta, con un messaggio). Gli hook di altri strumenti, una chiave `hooks` e le chiavi di evento che avevi già (anche vuote) restano; quello che c'era prima viene annotato all'installazione in `settings.json.registro-azioni-state` accanto alle impostazioni, e la disinstallazione lo rimuove. I dati non vengono cancellati; togli tu `~/.local/state/registro-azioni/` se lo vuoi. Per togliere il pannello: `orca plugin uninstall`.

## Dove stanno i dati

- `~/.local/state/registro-azioni/azioni.db`: il registro (SQLite, permessi 600; `ingest.py` rifiuta un link simbolico al posto del file o della sua cartella, un file o una cartella di un altro utente, un file con più di un hard link, una cartella scrivibile da gruppo o altri, e ogni cartella antenata (fino alla tua home, o fino a `/` fuori da essa) scrivibile da gruppo o altri senza sticky bit o non tua né di root). Il percorso si percorre un componente alla volta con descrittori di cartella e nulla si decide con `realpath`: ogni cartella lungo la strada, anche dietro un link simbolico, deve essere nostra o di root e chiusa a gruppo e altri (o sticky); un link simbolico come ultima cartella o come file è rifiutato, e `..` nel percorso pure. Le stesse regole valgono per ogni file che il raccoglitore scrive (`collector/lib/destinazione.py`: il JSONL dell'hook, il database, e lock, record di stato, backup e plist del LaunchAgent dell'installatore). Si cambia con `REGISTRO_AZIONI_DB` per il raccoglitore, o con l'impostazione `dbPath` per il pannello.
- `~/.local/state/registro-azioni/hook/azioni-AAAA-MM.jsonl`: una riga per chiamata di strumento, scritta dall'hook (permessi 600, reimpostati a ogni scrittura; un link simbolico, un file con più hard link, un file o una cartella di un altro utente, o una cartella o antenata aperta a gruppo o altri, viene rifiutato e non si scrive nulla). Si cambia con `REGISTRO_AZIONI_HOOK_DIR`.

Nomi di tabelle e colonne sono in italiano (`azioni`, `esito`, `sessione`, ...) perché pannello e raccoglitore li condividono come contratto fisso. I valori di esito (`ok`, `errore`, `negato`, `interrotto`, `senza-esito`, `non-eseguito`) si vedono come sono salvati, in entrambe le lingue del pannello.

## Privacy e maschera dei segreti

Il registro salva, per ogni azione: ora, agente e sessione, nome dello strumento, il bersaglio (un comando, un percorso o un URL, tagliato a 2.000 caratteri), gli URL coinvolti con la loro provenienza e l'esito. Non salva il contenuto dei file né i risultati degli strumenti. Di un file di ambiente (`.env`, `.env.*`, `*.env`) si tiene solo il nome: il percorso di una Read, Edit o Write si mostra col solo nome, e un comando di shell che ne nomina uno e contiene un qualunque costrutto di scrittura (`>`, `>>`, `&>`, `tee`, un heredoc, `cp`, `mv`, o un editor o interprete come `sed`, `perl`, `python`, ...) viene sostituito per intero da un segnaposto costante (niente nome di file, niente URL, nulla del comando). Altri modi di toccare quei file (una destinazione in una variabile, un nome costruito a runtime) non vengono riconosciuti: quello che contengono passa dalla maschera dei segreti come ogni altro comando.

**I comandi di shell sono ridotti di default.** Di un comando di shell il registro tiene solo i nomi dei programmi, il sottocomando degli strumenti noti (`git push`, `npm install`, `docker run`, elenco in `_CON_SOTTOCOMANDO` in `collector/lib/bersaglio.py`) le parole riservate della shell (`if`, `then`, `do`, `done`…) e gli operatori tra i comandi; ogni altra parola diventa `…`. Un'opzione scritta prima del sottocomando può avere un valore, quindi nasconde il resto del comando (`git -C /repo status` viene salvato come `git …`), e lo stesso vale per i pattern di un ramo di `case`. Così `DB_PASS=x psql -c '...' && curl -d x https://api.example.com/v1` viene salvato come `psql … && curl …`. Valori, nomi di file, testo tra virgolette, corpi degli heredoc e quello che sta dentro `$( )`, `<( )`, `>( )`, `(( ))` o un'assegnazione di array `=( )` non vengono salvati, quindi non viene salvato nemmeno un segreto in una forma che la maschera non conosce. Un'eccezione: una parola al posto del nome di un programma o di un sottocomando viene mostrata, a meno che abbia la forma di un token (più di 32 caratteri, oppure 16 o più con una cifra); un segreto corto scritto dove va un programma (`sudo abc123`) viene quindi salvato, dopo la maschera. Gli URL si prendono comunque dal comando intero, mascherati, e compaiono nell'elenco degli URL e nella ricerca. Un comando che non si riesce a leggere (una virgoletta aperta fuori dal corpo di un heredoc, oppure un `<<` che non è un heredoc di forma nota, come `<<$'EOF'` o `"a<<b"`), o più lungo di 20.000 caratteri tolti i corpi degli heredoc, viene salvato come `<comando: N car.>`. Per salvare i comandi interi (mascherati, come sotto), imposta `REGISTRO_AZIONI_COMANDO_INTERO=1` sia dove gira `ingest.py` sia nell'ambiente di Claude Code, dove gira l'hook. Il database segue l'impostazione di `ingest.py`: un comando che l'hook ha scritto intero viene ridotto in ingest se lì la variabile non è impostata.

Cambiare questa impostazione non riscrive da solo il registro. `ingest.py` riscrive il bersaglio di un'azione solo quando rilegge la trascrizione da cui l'azione è stata registrata la prima volta (la colonna `fonte_file`): una trascrizione cambiata dall'ultimo giro, oppure tutte con `--all`. Un'azione vista prima dall'hook prende il bersaglio della sua trascrizione appena questa viene letta; un'azione vista solo dall'hook tiene il bersaglio della sua riga di hook (ridotto da `ingest.py`, a meno che lì la variabile sia impostata; un comando intero in cui l'hook ha già mascherato qualcosa diventa `<comando: N car.>`, perché una maschera può aver coperto una virgoletta, un `<<`, `$(` o un backtick). La stessa trascrizione raggiunta da un altro percorso (per esempio con `CLAUDE_CONFIG_DIR` che punta altrove) conta come un altro file, e le sue azioni tengono il bersaglio vecchio. Per applicare il cambio a tutte le azioni, togli il database e lancia di nuovo `ingest.py`. Quando torni ai comandi ridotti, cancella anche i file dell'hook `azioni-*.jsonl` (in `REGISTRO_AZIONI_HOOK_DIR`): tengono ogni comando come l'ha scritto l'hook, intero se l'hook girava con la variabile.

Prima di scrivere, il bersaglio (con i comandi interi o ridotti) e ogni URL passano da `collector/lib/maschera.py`, che sostituisce con `<mascherato>`:

- i token con prefissi noti (GitHub, Anthropic, `sk-` in stile OpenAI, AWS, Slack, Stripe e altri, elencati in `collector/lib/secret-patterns.grep`), i JWT, i valori `Bearer` e i blocchi di chiave privata;
- i valori di flag e assegnazioni con un nome sensibile (`--token`, `--password`, `API_KEY=`, `"password": "..."`), `curl -u`, i cookie e le credenziali dentro un URL;
- il valore di qualsiasi header passato con `-H` o `--header`, a meno che il nome sia in un breve elenco di header innocui (`Content-Type`, `Accept`, `User-Agent`, ..., `_HEADER_INNOCUI` in `maschera.py`). L'header si legge come la shell legge una parola, quindi valgono anche `-sH 'X: v'`, `-H'X: v'`, `-HX:v`, `-H X:"v"`, `-H$'X: v'` e un valore attaccato dopo la virgoletta di chiusura, e viene mascherato tutto il resto della parola (una virgoletta mai chiusa arriva al fine riga). Questa regola gira per ultima, quando le altre non cambiano più il testo, così non nasconde mai un nome come `--token` prima che la regola di quel nome l'abbia visto. Il valore resta solo se è vuoto, già `<mascherato>` (anche dopo `Bearer`, `Basic`, `Token`) o soltanto un riferimento a una variabile fuori dagli apici singoli (`-H "X-Token: $T"`). La regola non vale in un comando che comincia con `grep`, `rg` o uno strumento di ricerca simile, dove `-H` stampa il nome del file e la parola dopo è un pattern;
- i parametri sensibili della query string;
- gli indirizzi email (il dominio resta).

È riconoscimento di schemi, non una garanzia. Un segreto in una forma che gli schemi non conoscono, o con un'insolita citazione, può essere salvato in chiaro. I limiti noti sono scritti in testa a `maschera.py`. Se quel file o l'elenco degli schemi non si carica, l'hook e `ingest.py` non scrivono niente (falliscono chiusi). Tratta il registro come sensibile: lo legge solo il tuo utente, e non va condiviso senza rilettura.

Il raccoglitore è una copia indipendente di uno strumento privato e può divergere da esso.

## Limiti

- **La maschera è riconoscimento di pattern.** Lacune note: cluster di flag corti di curl con il valore attaccato (`-sSuuser:pass`); un'assegnazione shell come `PASSWORD=$abc123` è letta come riferimento a variabile e resta leggibile; `--cookie=` maschera anche il resto della riga; un header scritto senza `-H` o `--header` (`http GET url X-Token:abc` con HTTPie) non è riconosciuto dalla regola sugli header.
- **File di ambiente.** Una sola regola fail-closed: se un comando di shell nomina un file di ambiente (`.env`, `.env.*`, `*.env`; apici e continuazioni con backslash a fine riga sono ignorati) e contiene un qualunque costrutto di scrittura (`>`, `>>`, `>|`, `&>`, un heredoc `<<`, `tee`, `dd of=`, `cp`, `mv`, `install`, `ln`, `rsync`, `truncate`) o usa semplicemente un editor o un interprete (`sed`, `perl`, `ruby`, `awk`, `gawk`, `ed`, `ex`, `vi`, `vim`, `python`, `node`) con qualunque opzione, l'intero comando viene sostituito da un segnaposto costante: non restano né il nome del file né alcun URL. Contano come scrittori anche i comandi con percorso o avvolti (`/usr/bin/tee`, `env tee`, `sudo tee`). Nasconde anche comandi innocui che leggono soltanto quel file: `cat .env 2>&1`, `sed -n 1p .env`, `python3 check.py .env`. Non riconosciuti: un nome o uno scrittore costruito a runtime (`$(which tee)`, glob), una destinazione in una variabile, un altro runtime di linguaggio non in elenco.
- **Race dell'installer.** `install.py` si coordina con gli altri installer tramite un file di lock, ma un programma che scrive `settings.json` negli ultimi microsecondi prima del rename viene sovrascritto (il backup conserva il contenuto precedente). Chiudi Claude Code prima di installare.
- **«Chi ha aperto questo URL» è limitato.** La ricerca guarda le 50.000 azioni più recenti (25 pagine da 2.000, trovate con l'indice sul tempo) e mostra al massimo 50 risultati. Se si ferma a quel limite il pannello lo dice; le azioni più vecchie non sono state esaminate. Cercare un URL raro in un registro molto grande costa fino a quel lavoro.

## Impostazioni

Entrambe in Orca, Impostazioni, Plugin, Action registry.

- `dbPath`: il file SQLite da leggere. Predefinito `~/.local/state/registro-azioni/azioni.db`.
- `stripPrefixes`: cartelle da togliere dall'inizio dei percorsi mostrati nel pannello, una per riga o separate da virgola, per esempio la cartella di un progetto. La tua home è sempre abbreviata in `~`.

**Lingua.** Il pannello segue la lingua dell'interfaccia di Orca (`env.locale`): italiano per `it` e `it-*`, inglese negli altri casi. Non c'è un'impostazione di lingua.

## Sviluppo e test

- Raccoglitore: `python3 -m unittest discover -s collector/tests -v`. Ogni test gira in una home temporanea e non tocca le tue impostazioni né il tuo registro; il LaunchAgent è sempre solo a secco e un finto `launchctl` ne fa le veci. I controlli di tempo tengono il migliore di più prove e vengono saltati, con il motivo, quando la macchina è occupata. Il tempo per i 30 test è andato da 41 a 178 secondi [misura propria, 5 esecuzioni complete su un portatile, load average da 1 a 3].
- Pannello: `orca plugin test .` (worker su un database finto, pannello con dati finti, italiano e inglese) e `orca plugin check .` (disegna il pannello sul worker vero per ogni scenario in `src/panel.check.ts`). Impostare `REGISTRO_CHECK_DB` su un file database aggiunge uno scenario che disegna il pannello su quello.
- `docs/acceptance.md` registra una prova da zero dell'intera catena in una home temporanea.

## Licenza

MIT, vedi [LICENSE](LICENSE).
