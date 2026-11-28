# Development workflow

## The documentation rule

> **Every code change updates the relevant `docs/` pages, the status section of
> [docs/index.md](../index.md), and the current (topmost) entry of
> [release notes](../releases/release-notes.md).**

A pull request that changes behaviour, configuration, the CLI, errors, the
on-disk layout, dependencies or a design decision is not complete until:

1. The matching pages are updated (see the table below).
2. A decision change has a new or amended ADR in
   [architecture-decisions](../architecture/architecture-decisions/README.md).
3. New limitations are added to [known issues](../releases/known-issues.md);
   fixed ones are removed.
4. `docs/index.md` status and next steps reflect reality.
5. `config.schema.json` is regenerated when `core/config.py` changes
   ([how](../api-reference/openapi/README.md)).
6. Every relative link still resolves.

| Change | Update |
| --- | --- |
| Config key or default | [configuration.md](configuration.md), README table, schema |
| CLI command, option, output, exit code | [frontend-design.md](../technical-design/frontend-design.md), [API reference](../api-reference/overview.md), README |
| Public API | [API reference](../api-reference/overview.md) |
| New provider / extra / entry point | [integration-design.md](../technical-design/integration-design.md), [backend design](../technical-design/backend-design.md) |
| Module layout or layering | [component diagram](../architecture/component-diagram.md), backend design |
| Index layout, metadata, ids, fingerprint | [database-design.md](../architecture/database-design.md) |
| Ingest or query behaviour | [data-flow.md](../architecture/data-flow.md), [requirements](../requirements/functional-requirements.md), user stories |
| Error codes | [troubleshooting](../operations/troubleshooting.md), API reference |
| Logging / telemetry | [monitoring](../operations/monitoring.md) |
| Tests or markers | [test strategy](../testing/test-strategy.md), [test cases](../testing/test-cases/README.md) |
| CI / release | [deployment process](../deployment/deployment-process.md) |

## Branching and commits

- `main` is the integration branch; work on short-lived feature branches and open
  pull requests (`.github/PULL_REQUEST_TEMPLATE.md`).
- Keep a pull request to one logical change. Describe what and why; list the
  validation commands you ran.
- Never commit secrets (`.env`, keys); CI and pre-commit scan for them.

## Local checks

Run these before pushing (CI runs the same):

```bash
ruff check .
ruff format --check .
mypy                       # strict, files = ["src"]
lint-imports               # import-linter contracts
pytest                     # default selection, see below
```

Packaging changes additionally:

```bash
python -m build
python -m twine check --strict dist/*
python -m check_wheel_contents dist/*.whl
python scripts/verify_wheel_contents.py dist/*.whl
pytest -m packaging
```

### Test selection

Markers are defined in `pyproject.toml` with `--strict-markers`. Plain `pytest`
deselects the markers that need external services, network or long runtimes:
`ollama`, `huggingface`, `packaging` and `perf` (set in `addopts`; an explicit `-m` overrides it).

```bash
pytest -m integration                 # real local Chroma
pytest -m "ollama"                    # needs a running Ollama
pytest -m "huggingface"               # needs the model (downloads on first use)
pytest -m packaging                   # builds and installs wheels (slow)
pytest -m "not integration and not ollama and not huggingface and not packaging and not perf"
```

The full marker list and what each layer covers: [test strategy](../testing/test-strategy.md).

## Pre-commit

```bash
pip install pre-commit
pre-commit install
pre-commit run --all-files
```

Hooks (`.pre-commit-config.yaml`): gitleaks (secret scanning), ruff (with
`--fix`) and ruff-format, whitespace/EOF/yaml/toml/merge-conflict/debug-statement/
line-ending hygiene. A strict mypy hook is present but commented out; CI gates on
mypy.

## Coding conventions

- Line length 100, Python 3.10 target; ruff rules E, W, F, I, UP, B, C4, SIM, RUF.
- `mypy --strict` with the pydantic plugin; public functions have docstrings
  (Google style with `Raises:`).
- Respect the layers: capability packages never import each other or provider
  modules from pipelines; framework imports stay in provider modules and the CLI
  ([component diagram](../architecture/component-diagram.md)).
- Components are `typing.Protocol` implementations; add a contract test class from
  `pilotrag.testing.contracts` for every new port implementation.
- Errors derive from `PilotRAGError` with a stable `code` and a `hint`.

## Adding a provider (checklist)

1. Settings model (`extra="forbid"`) and implementation in the capability
   package's `providers/`; import heavy libraries lazily inside the module.
2. Factory plus a `ProviderSpec` (`required_extras` set) in `providers/__init__.py`;
   entry point in `pyproject.toml`; extend `EXPECTED_PLUGIN_GROUPS` in
   `scripts/verify_wheel_contents.py` if a new group appears.
3. Extra in `pyproject.toml` (and in `local` if it is part of the default stack).
4. Contract and unit tests; update the import-linter forbidden list when a new
   framework is introduced.
5. Docs: configuration reference, integration design, release notes.

## Releasing

See [deployment process](../deployment/deployment-process.md).
