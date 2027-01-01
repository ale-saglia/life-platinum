# Contratto HTTP v1

Lo schema generato è disponibile in [OpenAPI](http://localhost:8000/openapi.json). Tutte le operazioni qui sotto usano il prefisso `/api/v1`. I body sono JSON. Le risposte d'errore contengono `detail`. Codici principali: 401 autenticazione, 403 permesso o CSRF, 404 risorsa assente o altrui, 409 conflitto, 413 dimensione, 422 dati non validi, 429 frequenza.

## Identità

In Profilo → Token API e MCP crea un token personale. Copialo una volta in un gestore di segreti. `read` consente la lettura ordinaria, `write` aggiunge le mutazioni della bacheca. I token durano da 1 a 365 giorni e sono revocabili. Il backend determina sempre il proprietario. L'API è utilizzabile anche senza cookie e senza HTML per futuri client nativi. Prima di distribuirli andrà definito il flusso di accesso nativo, per esempio OIDC con PKCE.

La PWA usa `POST /setup` una sola volta, poi `POST /login` con `login` e `password`. Ogni mutazione con cookie, inclusi setup e login, richiede l'header `X-Life-CSRF: 1` e un'origine coerente quando presente. La sessione dura 30 giorni. Le operazioni private richiedono una sessione browser, anche se si dispone di un bearer di scrittura.

| Percorso | Operazione |
| --- | --- |
| `GET /me` | Identità corrente |
| `PATCH /me`, `DELETE /me` | Preferenze o eliminazione con password e conferma ELIMINA |
| `POST /users` | Nuovo account, solo amministratore |
| `POST /password`, `POST /logout` | Cambio password o uscita |
| `POST /tokens`, `GET /credentials`, `DELETE /credentials/{id}` | Emissione e revoca delle credenziali locali |
| `GET /achievements/{id}/manage` | Vista esplicita con spoiler |
| `GET /export`, `POST /import` | Portabilità privata |

## Sincronizzazione della PWA

Entrambe le operazioni richiedono la sessione browser. La PWA invia `X-Life-Account` per intercettare cambi di account fra schede. L'identità proviene sempre dalla sessione.

- `GET /offline` restituisce ID account, scadenza, fuso, collezioni e trofei con revisione, statistiche e ultimi 100 eventi. I segreti bloccati restano mascherati.
- `POST /offline` applica una sola operazione. Invia `account`, `key`, `kind` e `data` secondo lo schema OpenAPI. Per risorse esistenti invia anche `id` e `base` con la revisione letta. Per progressi, sblocchi e correzioni usa la stessa chiave in `data.idempotency_key`.
- Una ripetizione identica restituisce ID e revisione della prima applicazione con `replayed: true`. Una chiave riutilizzata con contenuto diverso restituisce 409. Una revisione superata restituisce 412 e richiede una decisione dell'utente.

## Bacheca

```sh
# Esempio Bash. Inserisci il token senza scriverlo nella cronologia.
read -rs LIFE_TOKEN
api=http://localhost:8000/api/v1
curl -fsS -H "Authorization: Bearer $LIFE_TOKEN" "$api/me"
curl -fsS -H "Authorization: Bearer $LIFE_TOKEN" "$api/collections" \
  --json '{"name":"Sentieri e vette","season":"2027","icon":"peak"}'
```

Ogni account ha una collezione predefinita **Non categorizzati**, identificata da `is_default: true`. Ometti `collection_id` in `POST /achievements` o in `create_achievement` via MCP per usarla. Puoi rinominarla e resta attiva come destinazione predefinita. Il ripristino di un backup è consentito anche quando la bacheca contiene soltanto la collezione predefinita vuota e invariata.

Per creare un trofeo in una collezione specifica sostituisci `ID_COLLEZIONE` con l'ID ricevuto. Usa un UUID nuovo come chiave per ciascuna attività reale.

```sh
curl -fsS -H "Authorization: Bearer $LIFE_TOKEN" "$api/achievements" \
  --json '{"collection_id":"ID_COLLEZIONE","title":"Tre uscite","criterion":"Completa tre escursioni","rarity":"silver","type":"count","target":3}'
curl -fsS -H "Authorization: Bearer $LIFE_TOKEN" "$api/achievements/ID_TROFEO/progress" \
  --json '{"delta":1,"idempotency_key":"escursione-001","note":"Giro del lago"}'
```

- `GET` e `POST` su `/collections` e `/achievements` elencano o creano risorse. `GET` e `PATCH` su `/{id}` leggono o modificano. Usa `{"archived":true}` o `false` per archiviare o ripristinare. La collezione e il tipo del trofeo restano fissi.
- Le liste restituiscono `items`, `total`, `offset` e `limit` (50 di default, massimo 100). Filtri comuni `season`, `archived`. Per i trofei aggiungi `collection_id`, `q`, `rarity` (bronze, silver, gold, platinum), `status` (locked, in_progress, unlocked), `year` (anno della conquista).
- `POST /achievements/{id}/progress` accetta `delta` positivo o `value` assoluto crescente. `/unlock` richiede `confirmed: true`. `/corrections` richiede `confirmed: true`, `note` e `value` corretto (0 o 1 per un manuale). Un platino può essere revocato esplicitamente solo se i requisiti non sono più soddisfatti.
- Tutte e tre le operazioni richiedono `idempotency_key` (8–128 caratteri, unica per account) e ammettono `occurred_on` (YYYY-MM-DD), `note`, `evidence_url` HTTP(S). Ripetere lo stesso comando restituisce lo stato attuale. Riutilizzare la chiave per un'operazione diversa produce 409. La fonte viene attribuita dal server.
- `GET /history` supporta `achievement_id` e `unlocks_only`. `GET /stats` riassume i trofei attivi per rarità e campagna.

## Portabilità

L'export JSON v1 contiene `profile` (preferenze), `collections`, `achievements` e `history`, inclusi segreti, note e archivio. Sono esclusi credenziali, login, ruoli e identità del proprietario. L'import accetta solo una bacheca vuota. Tutti gli ID e i riferimenti vengono rimappati, il proprietario è l'account corrente. In caso di errore l'intera transazione viene annullata. Dopo il trasferimento usa nuove chiavi per eventi nuovi. Il file è un archivio personale, senza attestazione di autenticità storica. Importa solo copie fidate.

Limiti HTTP di 128 KiB per richiesta ordinaria e 16 MiB per import. Per archivi più grandi usa un [backup completo](operazioni.md).

### Obiettivi senza risultati

In **Profilo → Esporta o importa** scegli *Solo obiettivi* per trasferire le definizioni tra bacheche oppure *Backup completo* per ripristinare tutti i dati personali. I due formati hanno schemi distinti. Entrambi richiedono una sessione interattiva e includono gli eventuali segreti in chiaro.

- `GET /export/goals` scarica [il formato degli obiettivi](../examples/goals.json). La radice contiene `version: 1`, `kind: "goals"` e `collections`. Ogni collezione contiene un array `achievements`. Sono esclusi elementi archiviati, ID, preferenze, progressi ed eventi.
- `POST /import/goals` accetta lo stesso schema e aggiunge collezioni nuove, anche in presenza di altre collezioni omonime. Lo stato iniziale è bloccato. La collezione predefinita vuota e invariata viene riutilizzata se tutti i suoi attributi coincidono. Importare di nuovo obiettivi già presenti crea altre copie. La risposta 201 contiene le statistiche aggiornate. Campi estranei come `owner_id`, risultati già ottenuti o più platini nella stessa collezione invalidano l'intero file.
- `GET /export` e `POST /import` usano [il formato completo](../examples/backup.json). Per provare il ripristino senza usare un account reale, esegui `make demo`. I dati di esempio vengono caricati solo al primo avvio nel database demo.
