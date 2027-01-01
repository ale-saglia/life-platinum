# Installazione e operazioni

## Avvio e aggiornamento

Il servizio `app` esegue `alembic upgrade head` prima di Uvicorn.

- `GET /health` controlla solo il processo HTTP e restituisce `{"ok":true}`. È il controllo periodico usato da Docker e non accede al database.
- `GET /ready` verifica la connessione e la lettura delle tabelle di installazione e sincronizzazione. Usa l'indirizzo configurato in `PUBLIC_URL`. In caso di errore del database restituisce 503. Una richiesta può riattivare un database sospeso. Esegui questo controllo dopo l'aggiornamento o quando serve una diagnosi.

Per un server che si sospende durante l'inattività, lascia che l'app si riattivi al primo utilizzo. Evita richieste periodiche per tenerla attiva. La [copia offline](offline.md) permette di lavorare durante l'attesa. Il proxy deve conservare l'intestazione di risposta `X-Life-Platinum` e rispettare `Cache-Control: no-store`. I client REST e MCP richiedono comunque il server disponibile.

```sh
docker compose ps
docker compose logs --tail=50 app
docker compose exec app alembic current
```

Prima di aggiornare esegui e controlla un backup. Mantieni la stessa directory e lo stesso nome di progetto Compose per riutilizzare i volumi.

- **Immagine precompilata** — Segui la [guida di installazione](../README.md#use-the-prebuilt-image). Con `LIFE_PLATINUM_IMAGE=ghcr.io/ale-saglia/life-platinum:latest` nel file `.env`, esegui `docker compose up -d --no-build --pull always --wait app`. Puoi anche fissare un tag `sha-<SHA completo>` o un digest pubblicato. Controlla se la nuova versione richiede aggiornamenti a `compose.yml`.
- **Sorgenti** — Lascia `LIFE_PLATINUM_IMAGE` vuota e usa `git pull --ff-only` e `docker compose up -d --build --wait`.

Per tornare indietro usa la versione dell'immagine o del codice corrispondente al backup e ripristina lo snapshot. `docker compose down` conserva i volumi. L'opzione `-v` li distrugge.

## SQLite

Usa un disco locale persistente, una replica e un processo. Evita file SQLite su NFS o SMB. Il volume predefinito è predisposto per UID 10001. Se lo sostituisci con un bind mount, assegna a quell'UID una directory privata e scrivibile.

Il comando di backup usa l'API online di SQLite. Scegli un nome diverso ad ogni esecuzione. Il file contiene dati privati di **tutti** gli utenti, hash e credenziali revocabili. Conservalo cifrato anche fuori dall'host.

```sh
umask 077
mkdir -p backups
file="life-$(date +%Y%m%d-%H%M%S).db"
docker compose exec -T app python -m app.backup save "/data/$file"
docker compose cp "app:/data/$file" "backups/$file"
chmod 600 "backups/$file"
```

Verifica periodicamente una copia su un'istanza separata. Il comando lascia anche una copia nel volume, da includere nella rotazione. Per ripristinare, salva prima lo stato corrente e **ferma l'app**. La procedura seguente sostituisce l'intero database con il file scelto nella variabile `file`. Usa un file leggibile da UID 10001. Lo streaming su stdin evita problemi con i permessi dell'host.

```sh
docker compose stop app
docker compose run --rm -T --no-deps app sh -c 'umask 077 && cat > /tmp/restore.db && python -m app.backup restore /tmp/restore.db' < "backups/$file"
docker compose up -d --wait
```

Il ripristino controlla l'integrità della sorgente e la presenza di una revisione Alembic. Verifica gli account, i conteggi e il diario. Considera di revocare sessioni e token che il ripristino potrebbe riattivare.

## PostgreSQL opzionale

Per una nuova istanza genera una password esadecimale con `openssl rand -hex 32`. In `.env` inserisci lo stesso valore in entrambe le posizioni. Con password diverse codifica i caratteri riservati nella URL.

```dotenv
POSTGRES_PASSWORD=<segreto>
DATABASE_URL=postgresql://life:<segreto>@db:5432/life
```

```sh
docker compose --profile postgres up -d --wait db
docker compose --profile postgres up -d --build --wait app
```

Con l'immagine precompilata sostituisci `--build` con `--no-build --pull always` nel secondo comando.

Il profilo usa PostgreSQL 17 senza porte pubblicate. Cambiare URL non trasferisce dati. L'export/import JSON consente di spostare la bacheca di ciascun account, ricreando separatamente utenti e credenziali. È possibile indicare un PostgreSQL esterno e omettere il profilo. Configura TLS e controlli di rete sul database esterno.

Per salvare un dump e ripristinarlo su un database **vuoto** dedicato, con il servizio database già disponibile e l'app ferma durante il ripristino:

```sh
umask 077
docker compose --profile postgres exec -T db pg_dump -U life -Fc life > life.dump
# Sulla destinazione vuota
docker compose --profile postgres exec -T db pg_restore -U life -d life --no-owner --exit-on-error --single-transaction < life.dump
docker compose --profile postgres up -d --wait app
```

## VPS o homelab con HTTPS

Usa lo stesso Compose sul server con disco persistente e DNS configurato. Imposta `PUBLIC_URL=https://life.example.org`, sostituendo il dominio. Il proxy sull'host deve conservare l'header Host. Un esempio Caddy per una PWA senza MCP remoto è:

```caddyfile
life.example.org {
    respond /mcp* 404
    reverse_proxy 127.0.0.1:8000
}
```

Rimuovi la regola `respond` solo se vuoi esporre MCP autenticato. Per ChatGPT configura prima il [resource server](mcp.md). Su reti private usa un certificato fidato dai dispositivi. Esponi solo il proxy, limita le richieste in ingresso e non registrare header Authorization, cookie, body o query di ricerca. Aggiungi al proxy un limite per indirizzo reale.

L'app ammette 15 tentativi al minuto per ogni coppia di indirizzo IP e nome utente e 60 al minuto per IP su tutti i nomi utente. Cambio password ed eliminazione dell'account contano negli stessi limiti. La configurazione iniziale ammette 15 tentativi al minuto per solo IP. L'app non legge mai `X-Forwarded-For`, perché il client può falsificarlo. Dietro un proxy generico tutti condividono l'indirizzo del proxy: un solo client può esaurire il tetto comune e bloccare temporaneamente l'accesso a tutti. Un estraneo che conosce un nome utente può inoltre bloccare quel nome.

Su Render, riconosciuto dalla variabile `RENDER=true` che la piattaforma imposta da sola, l'app usa `CF-Connecting-IP`. Cloudflare lo imposta sul traffico pubblico e [respinge le richieste che lo contengono già](https://render.com/articles/host-pocketbase-on-render). Gli indirizzi IPv6 sono raggruppati per /64. Le richieste dalla rete privata di Render non passano da Cloudflare e possono falsificarlo: esegui in quella rete solo servizi fidati. Non impostare `RENDER` altrove.

Proteggi `.env` con permessi 600. Chi controlla Docker o il disco può leggere i dati. Non pubblicare l'output completo di `docker compose config`. Per un hosting a container usa la stessa immagine con una directory persistente su `/data`, oppure PostgreSQL, e passa le variabili dall'ambiente.
