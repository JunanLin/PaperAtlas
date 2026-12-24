# Developing PaperAtlas

Keep one Git checkout per developer, such as `~/Repositories/PaperAtlas`. Use Python 3.12, a disposable .venv inside the checkout, and a separate MinerU environment outside it. Never commit API keys, application data, real papers, review output or installers.

## Local changes

1. Create a short-lived branch from main. Install the development dependencies from requirements-dev.txt and run `python main.py --dev`. Development and regular builds have separate Application Support folders. Only open one writer per profile.
2. Use small synthetic fixtures. Run `ruff format --check atlas tests`, `ruff check atlas tests`, `python -m pytest -q` and `QT_QPA_PLATFORM=offscreen python main.py --self-test`.
3. For prompt changes, use an authorized paper outside Git. Compare the untouched output to a previously checked reference. Verify task coverage, scope, baselines, units, uncertainty, page quotations, cropped images and rendered text. Never use a personal API key in CI.
4. Build only for testing or distribution. Run `sh packaging/dev.sh` with the project environment active. It replaces the local development app and archive in dist. Do not copy builds into dated conversation directories.

## When GitHub collaboration begins

Before publishing, audit history for private data and licenses, select a license and add dependency notices. Protect main, require reviewed pull requests and passing CI, and use issue-linked branches. CI should run the local checks on macOS with a temporary profile, mocked provider and no credentials. Include a migration test when changing saved settings, caches or review schemas.

Tag releases as vMAJOR.MINOR.PATCH. Build from a clean tagged checkout. Publish the signed, notarized app archive, checksums, compatibility notes and changelog on GitHub Releases. Keep historical releases there. Keep one current local build. The current ad hoc dev build is for local testing only.
