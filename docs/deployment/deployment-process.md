# Deployment process (release pipeline)

Derived from `.github/workflows/ci.yml` and `.github/workflows/release.yml`.

## Continuous integration (`ci.yml`)

Triggers: push to `main`, pull requests, manual dispatch. Concurrent runs on the
same ref are cancelled.

| Stage | Job | What it does |
| --- | --- | --- |
| 1 | `lint` (ubuntu, py3.11) | `ruff check .`, `ruff format --check .`, `mypy`, `lint-imports` |
| 2 | `tests` | Matrix Python 3.10-3.13 on ubuntu, windows, macos; runs `pytest` excluding `integration`, `ollama`, `packaging`, `perf` (and `huggingface`) |
| 2 | `dependency-resolution` | `minimum` (py3.10, constraints pinned to the lower bounds in `pyproject.toml`) and `latest` (py3.13) installs, then the fast test subset |
| 3 | `integration` | `pytest -m integration` against real local Chroma |
| 4 | `packaging` | `python -m build`, `twine check --strict`, `check-wheel-contents`, `scripts/verify_wheel_contents.py` (also checks entry-point names per group), clean-venv smoke for core-only and `[local]` installs |
| 5 | `docs` | Placeholder (no docs build yet) |

No step uses `continue-on-error` any more (format check, import-linter and the
core-only smoke are enforced). Keep the minimum-version constraints file in CI in
sync with `pyproject.toml` bounds.

## Manual release with twine

This is the default way to publish. It needs no GitHub secrets: you upload from your
own machine with a PyPI API token.

One-time setup:

1. Create accounts on <https://pypi.org> and <https://test.pypi.org> (they are
   separate) and enable two-factor authentication on both.
2. On each site create an **API token** (Account settings, API tokens). For the very
   first upload choose scope "Entire account"; after the project exists, replace it
   with a token scoped to the `pilotrag` project.
3. Keep tokens out of the repository. Either type them when prompted, or set them as
   environment variables for the current shell only: `TWINE_USERNAME=__token__` and
   `TWINE_PASSWORD=<token>`. Never commit a `.pypirc` or a token.

Release steps (run from a clean checkout of the commit you are releasing, virtual
environment active, `pip install build twine`):

```powershell
# 1. Build fresh artifacts (delete any old dist/ first)
python -m build

# 2. Validate metadata and contents
python -m twine check --strict dist/*
python scripts/verify_wheel_contents.py dist/*.whl

# 3. Upload to TestPyPI first
python -m twine upload --repository-url https://test.pypi.org/legacy/ dist/*

# 4. Verify the TestPyPI release in a brand-new virtual environment (short path on Windows)
python -m venv C:envs\pr-test
C:envs\pr-test\Scripts\pip install --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ "pilotrag[local]==0.1.0"
C:envs\pr-test\Scripts\pilotrag --version

# 5. Upload to the real PyPI
python -m twine upload dist/*
```

Notes: a version number can be uploaded only once, even if you delete the release, so
do not skip the TestPyPI rehearsal. After the upload, check the project page
(<https://pypi.org/project/pilotrag/>) renders the README and shows the project links,
then tag the commit (`git tag v0.1.0` and push the tag).

## Automated release (`release.yml`, optional)

Triggered by pushing a tag matching `v*`. The `build` job always runs and verifies the
artifacts. The publish jobs are skipped unless the repository variable
`TRUSTED_PUBLISHING` is set to `true`, so tagging a manually published release is
safe. No tokens or secrets are stored: PyPI **Trusted Publishing** (OIDC,
`id-token: write`) is used.

```mermaid
flowchart LR
    T["push tag v*"] --> B["build\nsdist+wheel, twine check --strict,\ncheck-wheel-contents,\nverify_wheel_contents.py"]
    B --> TP["publish-testpypi\n(environment testpypi)"]
    TP --> S["install-smoke-testpypi\ncore-only install, import, CLI,\nfake-provider e2e"]
    S --> P["publish-pypi\n(environment pypi, required reviewers)"]
    P --> G["github-release\ngh release create + artifacts"]
```

| Job | Notes |
| --- | --- |
| `build` | Builds once; artifacts are shared with later jobs. `scripts/verify_wheel_contents.py` checks `py.typed`, no `tests/` or `.gitignore` in the wheel, the `pilotrag` console script and every expected `pilotrag.*` entry-point group |
| `publish-testpypi` | `pypa/gh-action-pypi-publish` to `https://test.pypi.org/legacy/`, environment `testpypi` |
| `install-smoke-testpypi` | Installs `pilotrag==<tag>` from TestPyPI (dependencies from PyPI), checks import and `pilotrag --version`, runs an end-to-end smoke with fakes |
| `publish-pypi` | Environment `pypi`; configure **Required reviewers** so a human approves the production publish |
| `github-release` | Creates the GitHub release with the built artifacts and generated notes |

## One-time setup for the automated release (optional)

0. In GitHub, set the repository variable `TRUSTED_PUBLISHING` to `true` once the
   steps below are done.
1. PyPI and TestPyPI: register the project name `pilotrag` (check it is free) and
   add a Trusted Publisher for this repository, workflow `release.yml`,
   environments `pypi` and `testpypi` respectively (TestPyPI via a pending
   publisher for the first release).
2. GitHub: create environments `testpypi` and `pypi`; add required reviewers to
   `pypi`.

## Release checklist

1. All CI stages green on `main`.
2. [Release notes](../releases/release-notes.md): set the date on the `0.1.0`
   heading (replace "Unreleased"); for later releases add a new dated version
   heading and confirm breaking changes are listed.
3. Bump the version in `src/pilotrag/_version.py` only. It is the single source of
   truth: `pyproject.toml` declares `dynamic = ["version"]` and hatch reads it via
   `[tool.hatch.version]`.
4. Update [docs/index.md](../index.md) status and [known issues](../releases/known-issues.md).
5. Build `dist/` fresh from a clean tree and run the local packaging gate ([workflow](../development/development-workflow.md#local-checks)).
6. Publish: follow [Manual release with twine](#manual-release-with-twine) (or, with
   Trusted Publishing enabled, push the tag `vX.Y.Z` and approve the `pypi` environment).
7. Tag the released commit `vX.Y.Z` if you have not already.
8. Verify in a clean virtualenv: `pip install "pilotrag[local]"`, `pilotrag --version`.
9. When README links change, keep them absolute (PyPI renders the README outside the
   repository): `https://github.com/praveen9392/pilot-rag/blob/main/...`.

Rollback: PyPI releases cannot be overwritten. Yank the bad release on PyPI and
publish a fixed patch version.
