# Developing PaperAtlas

Keep one Git checkout per developer, such as `~/Repositories/PaperAtlas`. Use Python 3.12, a disposable .venv inside the checkout, and a separate MinerU environment outside it. Never commit API keys, application data, real papers, review output or installers.

## Local changes

1. Create a short-lived branch from main. Run `uv sync --locked` and `uv run --locked python main.py --dev`. Use `uv add` for runtime dependencies or `uv add --dev` for tooling. Commit pyproject.toml and uv.lock together. Development and regular builds have separate Application Support folders. Only open one writer per profile.
2. Use small synthetic fixtures. Run `uv run --locked ruff format --check atlas tests`, `uv run --locked ruff check atlas tests`, `uv run --locked python -m pytest -q` and `QT_QPA_PLATFORM=offscreen uv run --locked python main.py --self-test`.
3. For prompt changes, use an authorized paper outside Git. Compare the untouched output to a previously checked reference. Verify task coverage, scope, baselines, units, uncertainty, page quotations, cropped images and rendered text. Never use a personal API key in CI.
4. Build only for testing or distribution. Run `uv run --locked sh packaging/dev.sh`. It replaces the local development app and archive in dist. Do not copy builds into dated conversation directories.

## When GitHub collaboration begins

Before publishing, audit history for private data and licenses, select a license and add dependency notices. Protect main, require reviewed pull requests and passing CI, and use issue-linked branches. CI should run the local checks on macOS with a temporary profile, mocked provider and no credentials. Include a migration test when changing saved settings, caches or review schemas.

Tag releases as vMAJOR.MINOR.PATCH. Build from a clean tagged checkout. Publish the signed, notarized app archive, checksums, compatibility notes and changelog on GitHub Releases. Keep historical releases there. Keep one current local build. The current ad hoc dev build is for local testing only.
