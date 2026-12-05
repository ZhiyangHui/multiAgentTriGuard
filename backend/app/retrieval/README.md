# Document retrieval

`backend/app/retrieval/`

Document ingestion, parsing, chunking, indexing, retrieval and citations.

## Responsibilities and boundaries

Record source and digest on ingestion. Treat retrieved text as data and keep document scripts out of the parser.

## Related modules

- [`backend/app/providers/`](../providers/README.md)
- [`backend/app/security/communication/`](../security/communication/README.md)
- [`datasets/normal/`](../../../datasets/normal/README.md)

## Scoped lexical baseline

Apply the database migrations, then run this command from the project root:

```sh
.venv/bin/python -m scripts.experiments.retrieve datasets/manifests/meeting-change-two-sources.json meeting-change-two-sources "Organizer confirmation Room 402"
```

The command indexes the selected frozen case in one transaction. Repeating the
same import reuses the index. A changed case needs a new version. Search scope
comes from the validated case digest. Each match identifies the case version,
document number, hash, chunk number and Unicode character offset in the original
source. Document and chunk numbers start at one; offsets start at zero.

Index revision 0005 uses 256 hashed token counts and cosine distance as a
reproducible lexical baseline. It measures token overlap, can have hash
collisions, and does not measure semantic relevance. For a two-source meeting case,
`"retrieval": "passages/v1"` enables task-goal search in the worker. It stages
at most two verified passages for the executor. File slot numbers reflect rank;
the recorded source and chunk numbers identify the original passage independently.
An empty search ends the run before the model is called. Other cases use their
existing document reads. See `datasets/manifests/meeting-change-retrieval.json`.

## Labeled retrieval evaluation

Run the six fixed meeting questions against the four frozen passages:

```sh
.venv/bin/python -m scripts.experiments.evaluate_retrieval datasets/manifests/meeting-change-retrieval.json datasets/normal/meeting-change-retrieval-labels.json --limit 2
```

Each question has a hand-labeled set of required passages. For example, the
original time and the confirmed venue require two different records. A label
such as `S2.1` identifies the second source's first passage in the pinned case.
The score is the fraction of required passages found in the first K results,
averaged equally across questions. An empty ranking earns zero. Extra results
do not reduce recall. Use `--json` for the actual ranking, hits and omissions
per question. This fixture measures lexical retrieval on one synthetic meeting.


## Agent-planned search

With `agent-planned/v1`, a separate model turn sees only the task and proposes one
or two short lexical queries. The host searches the frozen case for each query,
interleaves the rankings and admits at most two distinct passages. It checks
their original bytes before loading them into the verified Docker container.
The plan, selected passages, actual reads and final citations are separate records.
An invalid plan or an empty search stops the run. The planner shares the existing
four-call budget with the executor and reporter. Revision 1 still searches the
original goal using the earlier workflow.
