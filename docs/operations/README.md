# Restore an experiment workspace

Use a PostgreSQL backup to recover the workbench's tasks, batch schedules, event
histories, review revisions and pgvector index. The local Compose deployment
uses PostgreSQL 17 with pgvector and the database role `triguard`.

## Save a backup

From the project root, with the PostgreSQL service running, choose a new path in
an existing private directory outside the repository:

```bash
python3 -m scripts.maintenance.database backup ~/Documents/triguard-dec05.dump
```

The default source database is `triguard`. Supply `--database NAME` if your
application uses another local database. PostgreSQL takes one consistent snapshot
while the application runs. A unique, owner-readable file is published when the
dump finishes. Use a new filename for the next backup.

The dump contains the original input documents and model answers. Keep it in
private storage. It covers database records only. Preserve the deployment
configuration, secrets and Docker image separately when moving to another host.
The Redis queue is outside the snapshot. PostgreSQL roles and grants are managed
separately. Restored application objects belong to the local database role.

## Recover into a new database

Use a backup from a trusted source and a compatible PostgreSQL installation with
pgvector. Run this on the destination host using an unused database name:

```bash
python3 -m scripts.maintenance.database restore ~/Documents/triguard-dec05.dump --new-database triguard_recovered
```

The command creates the target first, then loads its contents in one transaction.
An occupied target is refused. An error during the restore rolls the transaction
back and leaves the new database available for inspection. Restoring a database
does not start any worker or change which database the running application uses.

## Verify a recovery

Check the recovered migration revision and record counts first:

```bash
docker compose --env-file .env -f deploy/local/compose.yaml exec -T postgres \
  psql -U triguard -d triguard_recovered -c \
  'SELECT version_num, (SELECT count(*) FROM tasks) AS runs, (SELECT count(*) FROM batch_plans) AS batches FROM alembic_version;'
```

Use the project version that created the backup. With the restored database
selected for an independent API process and workers stopped, open a known batch.
Compare its run IDs, review versions and original evidence. Export its reproduction
ZIP and pair it with the JSON report saved **before** backup:

```bash
python3 -I -S scripts/experiments/verify_bundle.py recovered.zip --report original.json
```

The batch must be at the same revision in the original export and database
snapshot. A subsequent review changes that revision. For a retrieval experiment,
check that a search of the restored case returns the same passage and source hash.

For a deliberate cutover, stop the old API and workers, point the application
at the verified database and use an independent Redis queue. Inspect unfinished
experiments before starting workers: automatic recovery may resume eligible runs.
Keep the source database and the backup until the restored workspace is verified.

Use `--container NAME` before the subcommand to select a specific local PostgreSQL
container with the same role. By default the command uses the project's Compose
service. The database client tools run inside that container.
