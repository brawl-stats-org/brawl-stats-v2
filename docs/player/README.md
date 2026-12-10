# Player data

The player pipeline collects what the tracked players own and play, from the official
Brawl Stars API, and turns it into the files the site loads. Code: `pipelines/src/player/`,
one CLI: `uv run player`.

Why the project collects at all, and why it works this way (raw kept forever, static files,
VM, R2): `docs/decisions/0000-project-foundations.md`. How the code is split between
packages: `docs/decisions/0001-pipeline-code-layout.md`.

| file | read it when |
|---|---|
| [architecture.md](architecture.md) | you need the package map, the data flow, or where to add something |
| [commands.md](commands.md) | you want to run a command, or know what the VM runs and when |
| [collection.md](collection.md) | you need to know what `fetch` collects, how often, and how it fails |
| [artifacts.md](artifacts.md) | you read or add an artifact: formats, encodings, guarantees |
| [artifacts-new.md](artifacts-new.md) | you read the new artifacts (battles, names), built next to the old ones until #129 |
| [official-api.md](official-api.md) | you parse an API response: endpoints, battle shapes, quirks |
| [performance.md](performance.md) | you need sizes, generation time and memory, or storage costs |
