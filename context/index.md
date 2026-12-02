# Context index

AI Incident & Bug Triage backend. Product goal, stack table, roadmap, and run instructions are in [`README.md`](../README.md).

Current state: `GET /health`, `POST /bug-reports` and `GET /bug-reports/{id}` are implemented (ingest, store and read in PostgreSQL). No queue, worker, error grouping or AI yet.

| File | Content |
|---|---|
| [architecture.md](./architecture.md) | Layers, data flow, runtime and infrastructure |
| [modules.md](./modules.md) | Project structure and module responsibilities |
| [signatures.md](./signatures.md) | Function and class signatures |
| [dependencies.md](./dependencies.md) | Internal imports and third-party packages |
| [conventions.md](./conventions.md) | Tooling and tests |

Update these files when the code they describe changes.
