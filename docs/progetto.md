# Progetto Life Platinum

## Struttura

Una sola app ASGI, una sola immagine e un database per istanza. Jinja rende le pagine sul server. Il JavaScript invia le mutazioni alle API JSON. Il backend REST e gli strumenti MCP chiamano gli stessi metodi di `Board`. La PWA funziona anche con MCP disattivato.

| Modulo | Responsabilità |
| --- | --- |
| `app/config.py`, `app/db.py`, `app/models.py` | Ambiente, transazioni, schema e vincoli |
| `alembic/versions` | Migrazioni riproducibili |
| `app/auth.py` | Identità, password Argon2id, cookie HttpOnly, token e associazione OAuth |
| `app/domain.py`, `app/schemas.py` | Regole, filtri, serializzazione ordinaria, validazione |
| `app/portability.py`, `app/backup.py` | Trasferimento personale e backup SQLite |
| `app/api.py`, `app/mcp.py`, `app/web.py` | Accesso via HTTP, MCP e pagine |
| `app/templates`, `app/static` | Interfaccia italiana, icone, stili e service worker |

Gli ID sono UUID casuali. Le query private filtrano il proprietario e le chiavi esterne composte impediscono collegamenti tra utenti. SQLite serializza le mutazioni con BEGIN IMMEDIATE. PostgreSQL blocca la riga dell'account durante le scritture. Un vincolo univoco associa ogni chiave di idempotenza al suo proprietario. Progresso, eventi e valutazione del platino condividono la stessa transazione.

## Significato dei dati

- Il totale della bacheca comprende tutti i trofei attivi. Il conteggio per il platino comprende solo quelli obbligatori attivi diversi dal platino. Serve almeno un requisito. È ammesso un solo platino attivo per collezione.
- La data del platino è quella dell'ultimo requisito completato. Modificare i requisiti o archiviarli può far maturare il platino. Nuovi requisiti non revocano gli sblocchi precedenti. Un errore si corregge con un evento motivato.
- I progressi sono interi. Lo sblocco al target è automatico. Una correzione indica il nuovo valore assoluto. Un trofeo manuale richiede una conferma.
- Le date delle esperienze sono giorni nel fuso dell'utente. Gli istanti di registrazione sono UTC, esposti con suffisso Z e convertiti nella UI. Il diario è ordinato per registrazione. Le campagne sono etichette facoltative senza azzeramento.
- Un segreto bloccato resta riconoscibile per rarità, tipo e conteggio. Titolo, descrizione, criterio, icona, note ed evidenze sono nascosti nelle viste ordinarie. La ricerca non interroga il testo dei segreti bloccati. L'editor e l'esportazione privata rivelano il contenuto.
- Le traduzioni disponibili sono in italiano. Le etichette per rarità e stati sono raccolte in `web.py`. I testi dei moduli vivono nei template. Non è installato un catalogo di altre lingue.

## Modalità offline

Il service worker memorizza le risorse pubbliche e la pagina generica `/offline`. Il browser conserva una copia privata solo dopo l'attivazione esplicita. Il modulo `app/offline.py` riusa le operazioni di `Board` e registra ogni ricevuta nella stessa transazione della modifica. `public_version` in `app/web.py` calcola un hash di tutti i file in `app/static` e della pagina `/offline` renderizzata. L'hash dà il nome alla cache, versiona gli URL di script e stili e compare in `/sw.js`, quindi ogni modifica installa un nuovo worker. L'attivazione sostituisce solo le cache pubbliche: copia privata e modifiche in attesa restano in IndexedDB. Mantieni allineati gli script nel template di base e l'elenco in `app/static/sw.js`.

## Verifiche ripetibili

Esegui `uv sync --locked` e `uv run pytest -q`. La suite usa file temporanei SQLite. Per PostgreSQL imposta `TEST_DATABASE_URL` su un database **vuoto, dedicato e sacrificabile**. La suite applica le migrazioni e pulisce le tabelle tra test. Non usare dati reali. La CI ripete i test sui due motori ed esegue `make test-offline` prima di pubblicare un'immagine.

Per nuove migrazioni aggiorna i modelli, esegui `uv run alembic revision --autogenerate -m nome`, ispeziona upgrade e downgrade ed esegui `uv run alembic upgrade head` e `uv run alembic check` su un database di sviluppo.

Per il collaudo funzionale usa un'istanza isolata. Crea un account da browser, una collezione con tutte le rarità e un segreto. Verifica filtri, avanzamento, correzione, diario, archivio e ripristino. Riprova dopo il riavvio del container. Esegui [`make test-offline`](offline.md#browser-test) per verificare la cache pubblica, la coda privata su IndexedDB, il riavvio lento e la gestione dei conflitti su schermi mobili e desktop. Il percorso remoto è descritto nel [piano MCP](mcp.md).

## Limiti dell'MVP

Ottimizzato per bacheche personali. Statistiche ed export elaborano i dati di un account in memoria. Limite di login per processo, per IP e nome utente, con un tetto complessivo per IP. L'associazione OAuth è configurata dall'operatore. Nessun recupero password tramite email. L'operatore del server è fidato e deve proteggere file, database e backup. Non sono inclusi pagamenti, social, app native, allegati o automazioni esterne.
