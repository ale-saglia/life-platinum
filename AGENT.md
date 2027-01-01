# Life Platinum

Bacheca privata di esperienze reali. Mantieni l'app installabile con una sola immagine, senza dipendenze cloud. UI italiana in Jinja, CSS e JavaScript nativo. Evita penalità, streak e gamification economica.

- Leggi README.md e docs/ prima di modificare i contratti. Usa Python 3.13 e uv. Versiona uv.lock e le revisioni Alembic.
- Centralizza le regole in app/domain.py. Ogni lettura e scrittura usa l'identità autenticata. Verifica gli ID incrociati e il mascheramento dei segreti anche su MCP e storico.
- Chiedi conferma esplicita per i traguardi manuali. Non dedurre risultati da intenzioni, né creare dati personali di esempio nell'istanza.
- Esegui `uv run pytest`, `uv run ruff check .` e `uv run ruff format --check .`. Per PostgreSQL usa solo un database di prova vuoto. Per modifiche UI verifica mobile e desktop.
- Mantieni aggiornati documentazione e test. Non pubblicare credenziali, esportazioni, log personali, backup o file di ambiente.
