![Esempio di attività in Registro azioni per Orca](docs/registro.svg)

# Registro azioni per Orca

[English](README.md) · [Screenshot](#il-pannello-in-orca) · [Guida rapida](#guida-rapida) · [Privacy](#privacy) · [Test](#sviluppo-e-test) · [Novità](CHANGELOG.md) · [MIT](LICENSE)

**Chi ha provato a fare push? E com’è andata?** Apri l’azione in Orca e trovi lo strumento, il bersaglio, la sessione e l’esito. Nell’esempio qui sopra Codex ha provato a eseguire `git push` e la richiesta è stata negata.

Alla prima apertura la timeline mostra i **Problemi** delle ultime 24 ore. Scegli **Ultime 24 ore**, **Ultimi 7 giorni**, **Ultimi 30 giorni**, **Tutto lo storico** o **Personalizzato**. Orca ricorda il periodo. Gli intervalli si calcolano a ritroso dal momento dell’aggiornamento.

**[Personalizzato](docs/custom-range.png)** usa l’ora locale. Scegli le due date e gli orari, poi premi **Applica** o Invio. Sono inclusi entrambi i minuti. Per un giorno intero scegli dalle `00:00` alle `23:59`. L’aggiornamento mantiene gli ultimi valori applicati. Il pannello rifiuta gli orari inesistenti. Quando l’orologio torna indietro, un minuto ripetuto indica la prima occorrenza.

Passa a **Tutte** per includere le azioni riuscite. Con **Più vecchie** e **Più recenti** sfogli i risultati filtrati in pagine da 200 azioni. Il periodo riguarda solo la timeline. La ricerca per URL resta indipendente e il pannello legge il registro senza modificare i dati.

**Cerca nella timeline** con un frammento di comando, percorso o URL, ad esempio `git push`, `app.ts` o `example.org`. Premi Invio o clicca sulla lente. Il periodo, l’agente e l’esito restano attivi. Scegli **Tutte** per includere i successi. Svuota il campo per azzerare la ricerca.

La ricerca confronta il testo letterale con i bersagli e tutti gli URL registrati, inclusi quelli secondari. Ignora le maiuscole per le lettere ASCII. Gli argomenti rimossi e i valori mascherati restano esclusi. Il plugin non salva le ricerche sul disco.

Esegui una volta `python3 collector/ingest.py` aggiornato per creare l’indice locale FTS5 a trigrammi se SQLite lo supporta. Nelle ricerche su tutto lo storico, l’indice restringe l’elenco dei bersagli e degli URL principali da controllare. Gli URL secondari vengono verificati separatamente. La ricerca letterale continua a funzionare anche con uno o due caratteri, periodi più brevi e registri senza indice.

L’indice occupa spazio su disco e contiene frammenti del testo registrato. Proteggilo insieme al database. SQLite lo aggiorna automaticamente quando le azioni vengono aggiunte, modificate o eliminate. Dopo la creazione dell’indice, tutti i programmi che scrivono nel registro devono usare SQLite con supporto FTS5 a trigrammi.

### Progetto e workspace

Apri **Filtri**. Scegli un progetto per restringere l’elenco dei workspace, oppure scegli direttamente un workspace. Cambiando progetto si azzera il workspace. Entrambi i filtri ripartono dalla prima pagina e mantengono periodo, ricerca, agente ed esito. Le selezioni restano in memoria finché il pannello è montato.

Il pannello usa il percorso registrato da Orca per il workspace o il worktree e, in sua assenza, la cartella di lavoro dell’azione. Per esempio, `~/code/demo` e `~/orca/workspaces/demo/fix` appartengono al progetto `demo` e sono due workspace distinti. Se Orca fornisce solo un identificativo, questo distingue il workspace. Fuori da queste convenzioni ogni cartella viene trattata separatamente. Una sottocartella può quindi apparire come progetto a sé. Se manca il contesto, puoi filtrare le voci sconosciute. L’attribuzione indica dove lavorava l’agente, anche quando ha modificato un file altrove.

Esegui una volta `python3 collector/ingest.py` aggiornato per indicizzare cartella, metadati Orca e data delle azioni già registrate. SQLite mantiene aggiornato l’indice, che occupa spazio aggiuntivo su disco. Il pannello resta in sola lettura. Se il periodo include meno di 20.000 azioni, manca l’indice o il database supera 400 combinazioni distinte di cartella e metadati, usa la query precedente con gli stessi risultati.

## Il pannello in Orca

Le schermate mostrano il pannello HTML della versione 0.3.0 con dati simulati. Il grafico confronta azioni totali e problemi nel periodo scelto, prima della paginazione e del filtro per esito.

| Tutte le azioni | Solo i problemi |
| --- | --- |
| ![Tutte le azioni](docs/timeline.png) | ![Solo i problemi](docs/problems.png) |

### Seguire una delega

Nella timeline cerca **su delega di** o **Ha delegato**. Apri un’azione per risalire alle chiamate che l’hanno avviata, dalla prima alla più vicina. Apri una chiamata madre per vedere le azioni dirette del subagente, dieci alla volta. **Indietro** torna alla pagina precedente. I collegamenti seguono lo storico disponibile anche fuori dai filtri della timeline.

Qui Claude ha delegato un’attività a Builder. Il comando di test è fallito. Seleziona **Claude · Agent** per aprire la chiamata madre.

<img src="docs/delegation.png" width="370" alt="Esempio con dati fittizi, chiamata del coordinatore e azioni del subagente incaricato dei test">

Aggiorna anche il raccoglitore ed esegui `python3 collector/ingest.py`. Il comando indicizza anche le fonti già importate ancora disponibili. Per Claude Code occorrono il `toolUseId` nel file di metadati del subagente e la chiamata `Agent` o `Task` della stessa sessione. Per Codex servono il riferimento al thread madre in `thread_spawn` e un unico evento `SubAgentActivity` di tipo `started` per il thread figlio. Le attese e i messaggi successivi non provano chi ha avviato il lavoro.

La tabella locale `deleghe` contiene solo coppie di chiavi di azioni. I registri precedenti restano leggibili. Un collegamento assente può dipendere da fonti mancanti, formati diversi o prove ambigue. La catena indica chi ha avviato il subagente, senza ricostruire il testo della richiesta originale.

### Confrontare gli agenti

Apri **Agenti** per vedere totali ed esiti su tutte le pagine del periodo, della ricerca, del progetto e del workspace selezionati. Il confronto include tutti gli agenti e gli esiti anche quando la timeline mostra un solo agente o solo i problemi. In cima trovi chi ha più problemi. Il conteggio comprende anche le azioni negate e quelle senza esito. Selezionando una riga apri la cronologia di un agente mantenendo gli altri filtri.

<img src="docs/agents.png" width="370" alt="Confronto fra agenti su dati simulati">

### Esportare le azioni filtrate

Apri **Esporta risultati** e seleziona **CSV** o **JSON**. Controlla il numero di azioni, poi scegli **Salva CSV** o **Salva JSON** e indica la destinazione in Orca. Il file include tutte le pagine che corrispondono ai filtri applicati, dalle azioni più recenti alle più vecchie. Passa da **Problemi** a **Tutte** per includere anche le azioni riuscite. Se il file supera 64 MiB, restringi i filtri.

Per ogni azione trovi data e ora UTC, sessione, agente, progetto, workspace, strumento, bersaglio registrato, URL, esito e ID dell’azione madre quando disponibile. Il JSON conserva i valori dopo l’abbreviazione dei percorsi. Il CSV in UTF-8 raccoglie gli URL in un array JSON e antepone un apostrofo alle possibili formule. **Controlla il file prima di condividerlo.** Comandi, percorsi e URL possono contenere dati sensibili.

## Guida rapida

Servono Orca 1.4.248 o successivo e Python 3.9 o successivo. Il raccoglitore usa solo la libreria standard di Python. Puoi provarlo sulle sessioni esistenti di Claude Code o Codex prima di installare gli hook.

**Aggiorni dalla 0.2.1?** Esegui `orca plugin update backpropagation6.registro-azioni` e controlla la richiesta di conferma. Il collector e il database restano invariati. Il pannello parte con i filtri predefiniti.

**Aggiorni dalla 0.1.0 o dalla 0.2.0?** Installa il pannello con il comando qui sotto. Orca riconosce `registro-azioni` come un nuovo plugin. Reimposta eventuali percorsi personalizzati del database e prefissi da nascondere. Se compaiono due pannelli, disattiva quello precedente. Il registro esistente resta al suo posto. Se usi ancora il collector 0.1.0, aggiornalo alla [v0.3.0](https://github.com/backpropagation6/orca-registro-azioni/releases/tag/v0.3.0) ed esegui `python3 collector/ingest.py` dalla cartella principale.

### 1. Installa il pannello

```sh
orca plugin install backpropagation6/orca-registro-azioni
```

Prima di eseguire il comando di approvazione che Orca ti propone, verifica che chieda solo il pannello, il profilo `trusted-worker` e `settings:own`. Il worker gira con i tuoi permessi, legge un database SQLite locale e non avvia processi.

### 2. Importa le sessioni

Il comando crea una cronologia locale che comprende più progetti. Per impostazione predefinita i comandi vengono abbreviati, ma percorsi e URL possono contenere dati sensibili. [Controlla cosa viene salvato](#privacy) prima di importarli.

```sh
git clone --branch v0.3.0 https://github.com/backpropagation6/orca-registro-azioni.git
cd orca-registro-azioni
python3 collector/ingest.py
```

### 3. Apri Registro azioni

Nella barra laterale destra di Orca apri **Registro azioni** e scegli **Tutte**. Se la cronologia è vuota, fai usare uno strumento a Claude Code o Codex, poi esegui di nuovo `python3 collector/ingest.py` dalla cartella del repository.

## Configurazione facoltativa

Gli hook registrano le chiamate mentre avvengono. Il pannello le mostra dopo l’importazione successiva. Se installi gli hook o attivi gli aggiornamenti automatici, lascia il repository nella stessa cartella.

| Cosa vuoi fare | Comando dalla cartella del repository |
| --- | --- |
| Vedere in anteprima le modifiche a Claude Code | `python3 collector/install.py --dry-run` |
| Installare gli hook di Claude Code | `python3 collector/install.py` |
| Aggiungere anche l’hook di Codex | `python3 collector/install.py --codex`, poi autorizzalo in Codex con `/hooks` |
| Aggiornare il registro a mano | `python3 collector/ingest.py` |

Chiudi Claude Code prima di installare gli hook. Su macOS il programma ti chiede a parte se vuoi importare le sessioni ogni 10 minuti. Le sessioni di Codex si possono importare anche senza hook. L’hook opzionale richiede una chiamata corrispondente nella sessione e resta da verificare su una sessione reale.

<details>
<summary>Requisiti e compatibilità</summary>

- Orca 1.4.248 o successivo (il valore `engines` del manifest). Il pannello è stato provato per ultimo con la 1.4.311.
- Python 3.9 o successivo per il raccoglitore. I test sono stati eseguiti con Python 3.9.6 su macOS, e quelli del raccoglitore anche con Python 3.13 su Linux.
- Claude Code, se vuoi l'hook dal vivo. Le sessioni di Codex sono lette da `~/.codex/sessions` da `ingest.py`; `install.py --codex` registra l'hook dal vivo anche in Codex (una versione di Codex che supporta `hooks.json`).
- Sviluppato e provato su macOS. Il raccoglitore usa solo la libreria standard e potrebbe girare altrove. Su Linux sono stati eseguiti solo i test del raccoglitore; l'hook con una sessione reale di Claude Code lì non è provato. Il LaunchAgent opzionale è solo per macOS; per Linux vedi «Aggiornamento periodico su Linux» più sotto. Il database delle identità agente di Orca (serve a riconoscere gli agenti lanciati da Orca) si legge da `~/Library/Application Support/orca/agent-hooks/agent-identities.db` su macOS e da `$XDG_CONFIG_HOME/orca/agent-hooks/agent-identities.db` (predefinito `~/.config/orca/...`) altrove; il secondo percorso segue la disposizione abituale delle app desktop e non è stato verificato su un'installazione di Orca per Linux. `ingest.py --orca-db PERCORSO` lo sostituisce. Senza quel file, gli agenti non vengono segnati come lanciati da Orca.

</details>

<details>
<summary>Hook, backup e importazioni periodiche</summary>

**Il raccoglitore.** Da un clone di questo repository: `python3 collector/install.py`. Mostra come diff la modifica che vuole fare al `settings.json` di Claude Code (in `$CLAUDE_CONFIG_DIR` se impostata, altrimenti nella cartella di configurazione predefinita di Claude Code nella tua home), chiede conferma, fa una copia di sicurezza con data accanto al file e poi scrive. Aggiunge `collector/hook.py` come hook `PostToolUse` e `PostToolUseFailure` (matcher `*`, asincrono, timeout di 5 secondi). Lanciarlo due volte lascia una sola voce. La scrittura è atomica e serializzata con un file di lock; se `settings.json` cambia dopo che hai visto il diff, la voce viene unita al contenuto aggiornato, e se continua a cambiare non si scrive nulla. Un `settings.json` che è un link simbolico viene rifiutato (verrebbe sostituito da un file normale): modifica a mano il file di destinazione oppure punta `CLAUDE_CONFIG_DIR` a una cartella con un file normale. `--yes` salta la domanda, `--dry-run` stampa soltanto.

**Hook di Codex opzionale.** Con `--codex`, `install.py` fa lo stesso per Codex: stesso diff, conferma, backup e lock, su `hooks.json` in `$CODEX_HOME` (predefinita `~/.codex`), con `hook.py` come hook `PostToolUse` (Codex non ha l'evento `PostToolUseFailure`). Codex esegue un hook nuovo solo dopo che lo approvi: apri `/hooks` in Codex e approvalo. Se la cartella di Codex non esiste, il passo viene saltato con un messaggio. Una riga dell'hook di Codex aggiunge informazioni solo a un'azione che `ingest.py` trova anche nel file della sessione, abbinata per id della chiamata; l'hook passa lo stesso id che il file della sessione registra (verificato sui sorgenti di Codex, dicembre 2026, non ancora su una sessione Codex reale). Una riga senza corrispondenza non viene inserita, e `ingest.py` la conta nel suo riepilogo come `Codex without a matching action`.

**LaunchAgent opzionale (macOS).** Dopo il passo sulle impostazioni, `install.py` chiede se installare anche un LaunchAgent che lancia `ingest.py` ogni 600 secondi. La risposta è separata dalla conferma delle impostazioni; `--yes` non la implica, e `--launchagent` la sceglie senza domanda. Con `--dry-run` stampa il plist e i comandi `launchctl` invece di eseguirli. Senza LaunchAgent, lancia `python3 collector/ingest.py` quando vuoi aggiornare il registro.

### Aggiornamento periodico su Linux

Su Linux `install.py` non configura nessuno scheduler. Una riga nella crontab dell'utente fa lo stesso lavoro del LaunchAgent (sostituisci il percorso con quello del tuo clone): `*/10 * * * * python3 /percorso/di/orca-registro-azioni/collector/ingest.py >/dev/null 2>&1`. Non provato qui.

</details>

<details>
<summary>Disinstallazione e dati conservati</summary>

`python3 collector/install.py --uninstall` toglie, dalle impostazioni di Claude Code e dal `hooks.json` di Codex se c'è, solo le voci il cui comando ha la forma scritta dall'installer (esattamente due parole: un interprete Python, poi questa copia di `hook.py`; un comando più lungo che cita soltanto il percorso non viene toccato), e il LaunchAgent solo se il suo plist punta a questa copia di `ingest.py` (quello di un altro clone resta, con un messaggio). Gli hook di altri strumenti, una chiave `hooks` e le chiavi di evento che avevi già (anche vuote) restano; quello che c'era prima viene annotato all'installazione in `settings.json.registro-azioni-state` accanto alle impostazioni, e la disinstallazione lo rimuove. I dati non vengono cancellati; togli tu `~/.local/state/registro-azioni/` se lo vuoi. Ogni parte viene tolta per conto suo: se una non si può cambiare (impostazioni illeggibili, una conferma rifiutata), le altre vengono tolte lo stesso e il codice di uscita è 1. Per togliere il pannello: `orca plugin uninstall <plugin-key>`.

</details>

## Privacy

Il raccoglitore salva i dati delle azioni in `~/.local/state/registro-azioni/azioni.db`. Conserva gli URL separatamente anche quando abbrevia un comando. Esclude il contenuto dei file e i risultati degli strumenti.

**Controlla il database e i log degli hook prima di condividerli.** Alcuni dati sensibili possono sfuggire alla maschera. La disinstallazione lascia i dati sul disco.

<details>
<summary>Dove stanno i dati</summary>

- `~/.local/state/registro-azioni/azioni.db`: il registro (SQLite, permessi 600; `ingest.py` rifiuta un link simbolico al posto del file o della sua cartella, un file o una cartella di un altro utente, un file con più di un hard link, una cartella scrivibile da gruppo o altri, e ogni cartella antenata (fino alla tua home, o fino a `/` fuori da essa) scrivibile da gruppo o altri senza sticky bit o non tua né di root). Il percorso si percorre un componente alla volta con descrittori di cartella e nulla si decide con `realpath`: ogni cartella lungo la strada, anche dietro un link simbolico, deve essere nostra o di root e chiusa a gruppo e altri (o sticky); un link simbolico come ultima cartella o come file è rifiutato, e `..` nel percorso pure. Le stesse regole valgono per ogni file che il raccoglitore scrive (`collector/lib/destinazione.py`: il JSONL dell'hook, il database, e lock, record di stato, backup e plist del LaunchAgent dell'installatore). Si cambia con `REGISTRO_AZIONI_DB` per il raccoglitore, o con l'impostazione `dbPath` per il pannello.
- `~/.local/state/registro-azioni/hook/azioni-AAAA-MM.jsonl`: una riga per chiamata di strumento, scritta dall'hook (permessi 600, reimpostati a ogni scrittura; un link simbolico, un file con più hard link, un file o una cartella di un altro utente, o una cartella o antenata aperta a gruppo o altri, viene rifiutato e non si scrive nulla). Si cambia con `REGISTRO_AZIONI_HOOK_DIR`.

Nomi di tabelle e colonne sono in italiano (`azioni`, `esito`, `sessione`, ...) perché pannello e raccoglitore li condividono come contratto fisso. I valori di esito (`ok`, `errore`, `negato`, `interrotto`, `senza-esito`, `non-eseguito`) si vedono come sono salvati, in entrambe le lingue del pannello.

</details>

<details>
<summary>Privacy e maschera dei segreti</summary>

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

</details>

## Limiti

<details>
<summary>La maschera è riconoscimento di pattern</summary>

Lacune note: cluster di flag corti di curl con il valore attaccato (`-sSuuser:pass`); un'assegnazione shell come `PASSWORD=$abc123` è letta come riferimento a variabile e resta leggibile; `--cookie=` maschera anche il resto della riga; un header scritto senza `-H` o `--header` (`http GET url X-Token:abc` con HTTPie) non è riconosciuto dalla regola sugli header.

</details>

<details>
<summary>File di ambiente</summary>

Una sola regola fail-closed: se un comando di shell nomina un file di ambiente (`.env`, `.env.*`, `*.env`; apici e continuazioni con backslash a fine riga sono ignorati) e contiene un qualunque costrutto di scrittura (`>`, `>>`, `>|`, `&>`, un heredoc `<<`, `tee`, `dd of=`, `cp`, `mv`, `install`, `ln`, `rsync`, `truncate`) o usa semplicemente un editor o un interprete (`sed`, `perl`, `ruby`, `awk`, `gawk`, `ed`, `ex`, `vi`, `vim`, `python`, `node`) con qualunque opzione, l'intero comando viene sostituito da un segnaposto costante: non restano né il nome del file né alcun URL. Contano come scrittori anche i comandi con percorso o avvolti (`/usr/bin/tee`, `env tee`, `sudo tee`). Nasconde anche comandi innocui che leggono soltanto quel file: `cat .env 2>&1`, `sed -n 1p .env`, `python3 check.py .env`. Non riconosciuti: un nome o uno scrittore costruito a runtime (`$(which tee)`, glob), una destinazione in una variabile, un altro runtime di linguaggio non in elenco.

</details>

<details>
<summary>Race dell'installer</summary>

`install.py` si coordina con gli altri installer tramite un file di lock, ma un programma che scrive `settings.json` nell'istante prima del rename viene sovrascritto (il backup conserva il contenuto precedente). Chiudi Claude Code prima di installare.

</details>

<details>
<summary>Limiti della ricerca per URL</summary>

La ricerca legge prima le 2.000 azioni più recenti; se non bastano, usa un indice sull'host di ogni URL ed esamina solo le azioni che hanno aperto quell'host o un suo sottodominio, dalla più recente, fino a 50.000. Mostra al massimo 50 risultati. Se si ferma al limite di 50.000 il pannello lo dice; le azioni più vecchie di quell'host non sono state esaminate. Un registro scritto da un raccoglitore precedente riceve la colonna dell'host alla prossima esecuzione di `ingest.py`; fino ad allora la ricerca legge le 50.000 azioni più recenti di qualunque host. Un URL con la colonna dell'host vuota (salvato prima di quell'esecuzione, o da un altro programma che non conosce la colonna) viene sempre esaminato anche lui, e conta nelle stesse 50.000.

</details>


## Impostazioni

In Orca apri Impostazioni → Plugin → Action registry.

- `dbPath`: il file SQLite da leggere. Predefinito `~/.local/state/registro-azioni/azioni.db`.
- `stripPrefixes`: cartelle da togliere dall'inizio dei percorsi mostrati nel pannello, una per riga o separate da virgola, per esempio la cartella di un progetto. La tua home è sempre abbreviata in `~`.
- `viewPreferences` conserva scheda, periodo, filtro per esito e agente. Al primo avvio del nuovo pannello i filtri ripartono dai valori predefiniti.

**Lingua.** Il pannello segue la lingua dell'interfaccia di Orca (`orca.locale`): italiano per `it` e `it-*`, inglese negli altri casi. Non c'è un'impostazione di lingua.

## Sviluppo e test

- Raccoglitore: `python3 -m unittest discover -s collector/tests -v`. Ogni test gira in una home temporanea e non tocca le tue impostazioni né il tuo registro; il LaunchAgent è sempre solo a secco e un finto `launchctl` ne fa le veci. I controlli di tempo tengono il migliore di più prove e vengono saltati, con il motivo, quando la macchina è occupata. Eseguiti come root, i controlli sul file illeggibile vengono saltati, perché i permessi 0 non fermano root.
- Esegui `orca plugin check .` per validare il manifest e `orca plugin test .` per il worker e i test dei componenti precedenti.
- Per il pannello HTML servono Node 26 e Chrome. Esegui `npm install --prefix ~/.cache/orca-registro-azioni-devtools --no-save playwright-core@1.63.0`, poi `node tests/frame.mjs`. Il test usa SQLite con dati simulati e simula il salvataggio di Orca.
- [docs/acceptance.md](docs/acceptance.md) registra una prova da zero dell'intera catena in una home temporanea; [docs/security-review.md](docs/security-review.md) elenca i problemi trovati nelle review e corretti prima della 0.1.0, ciascuno con il suo test di regressione.

## Licenza

MIT, vedi [LICENSE](LICENSE).

Funnel Display & Funnel Sans · [SIL Open Font License](assets/funnel/OFL-Funnel.txt)
