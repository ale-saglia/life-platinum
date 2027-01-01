# Life Platinum

Una bacheca privata per collezionare esperienze reali. Scegli un traguardo, decidi come riconoscerlo e conserva la data in cui lo hai raggiunto. Puoi usarla dal telefono, via REST o con un client MCP autorizzato.

![Bacheca Life Platinum con dati di esempio](docs/dashboard.png)

**MVP self-hosted** · Python 3.13 · FastAPI · Jinja2 · SQLAlchemy · SQLite o PostgreSQL · SDK Python MCP 2 · Docker Compose

## Primo avvio

Servono Git, Docker con Compose e un generatore di segreti. Su macOS o Linux, per un **nuovo checkout** con OpenSSL:

```sh
git clone https://github.com/ale-saglia/life-platinum.git
cd life-platinum
umask 077
cp .env.example .env
printf 'SETUP_KEY=%s\n' "$(openssl rand -hex 32)" >> .env
docker compose up -d --build --wait
docker compose ps
```

1. Apri [localhost:8000](http://localhost:8000) nello stesso computer. Usa esattamente il nome configurato in `PUBLIC_URL`.
2. Copia il valore generato di `SETUP_KEY` dal file locale `.env` nel modulo. Scegli nome utente e password di almeno 12 caratteri. Il codice serve una sola volta e non viene scritto nei log.
3. Rimuovi la riga con il codice da `.env` dopo la configurazione ed esegui `docker compose up -d`. Il volume conserva i dati. La registrazione pubblica rimane chiusa.
4. Crea una collezione, per esempio *Sentieri e vette*. Aggiungi un trofeo a conteggio con obiettivo 3, uno manuale e un platino. Registra le uscite effettive e conferma il trofeo manuale. Al completamento dei requisiti comparirà anche il platino nel diario.

La prima schermata parte vuota. I dati della schermata sopra provengono da un ambiente di prova. In **Profilo** puoi creare altri account se sei amministratore, cambiare password, gestire sessioni e token, esportare i dati o cancellare l'account. Il cambio password revoca sessioni e token personali. La cancellazione dell'unico amministratore lascia l'istanza senza gestione utenti e non riapre il setup.

## Uso sul telefono

Per un dispositivo diverso dal server usa un nome DNS raggiungibile, un certificato HTTPS valido e il [reverse proxy](docs/operazioni.md). In Safari su iPhone usa Condividi → Aggiungi alla schermata Home. Su Android usa il comando di installazione del browser. JavaScript serve per salvare le modifiche. Senza connessione si apre solo una pagina neutra. L'app non sincronizza dati offline.

## Configurazione

| Variabile | Valore iniziale e significato |
| --- | --- |
| `PUBLIC_URL` | `http://localhost:8000`. Origine esatta, senza percorso. HTTPS obbligatorio fuori da localhost |
| `PORT` | `8000`. Porta host su 127.0.0.1. Aggiorna anche l'origine se usi un'altra porta locale |
| `SETUP_KEY` | Vuota. Genera un segreto casuale prima della prima apertura |
| `DATABASE_URL` | `sqlite:////data/life.db` in Docker. Accetta anche `postgresql://…` |
| `MCP_ENABLED` | `false`. Imposta `true` per attivare `/mcp`, sempre autenticato |
| `OAUTH_ISSUER`, `OAUTH_JWKS_URL`, `OAUTH_SUBJECTS` | Facoltative, solo per il [connettore remoto](docs/mcp.md) |

Il servizio gira come UID 10001. La configurazione predefinita usa un solo container e un volume Docker locale. Nessun servizio AI, analytics, font remoto o provider di identità richiesto. Le richieste al server non generano chiamate a un modello. Quando colleghi un client esterno, i risultati degli strumenti sono visibili a quel client.

## Documentazione

- [Operazioni](docs/operazioni.md) · upgrade, backup e ripristino, PostgreSQL, VPS e TLS.
- [API e dati](docs/api.md) · autenticazione, esempi curl, filtri, correzioni, importazione. [OpenAPI locale](http://localhost:8000/openapi.json).
- [MCP e OAuth](docs/mcp.md) · Codex, strumenti, configurazione e verifica ChatGPT.
- [Architettura e verifiche](docs/progetto.md) · modello, regole, limiti e procedura di test.
- [Istruzioni per gli agenti](AGENT.md).

## Sviluppo locale

```sh
uv sync --locked
uv run alembic upgrade head
export SETUP_KEY="$(openssl rand -hex 32)"
uv run uvicorn app.main:app --no-access-log --port 8000
```

Senza Compose il database predefinito è `life.db` nella directory corrente. Le variabili vanno esportate nella shell. Per il setup consulta il valore nella tua shell privata prima di avviare il server. Evita di avviare contemporaneamente due servizi sulla stessa porta.

```sh
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

## Stato e licenza

MVP per uso personale e piccoli gruppi fidati. Il test end-to-end con ChatGPT remoto e l'installazione su dispositivi fisici restano aperti. Prima di un SaaS pubblico servono verifiche indipendenti di sicurezza, privacy, abusi e continuità operativa. Il repository è pubblico. La licenza di distribuzione è ancora da definire.
