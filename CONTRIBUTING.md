# Developing PaperAtlas

Keep one Git checkout per developer, such as `~/Repositories/PaperAtlas`. Use Python 3.12, a disposable .venv inside the checkout, and a separate MinerU environment outside it. Never commit API keys, application data, real papers, review output or installers.

## Local changes

1. Create a short-lived branch from main. Run `uv sync --locked` and `uv run --locked python main.py --dev`. Use `uv add` for runtime dependencies or `uv add --dev` for tooling. Commit pyproject.toml and uv.lock together. Development and regular builds have separate Application Support folders. Only open one writer per profile.
2. Use small synthetic fixtures. Run `uv run --locked ruff format --check atlas tests`, `uv run --locked ruff check atlas tests`, `uv run --locked python -m pytest -q` and `QT_QPA_PLATFORM=offscreen uv run --locked python main.py --self-test`.
3. For prompt changes, use an authorized paper outside Git. Compare the untouched output to a previously checked reference. Verify task coverage, scope, baselines, units, uncertainty, page quotations, cropped images and rendered text. Never use a personal API key in CI.
4. Build only for testing or distribution. Run `uv run --locked sh packaging/dev.sh`. It replaces the local development app and archive in dist. Do not copy builds into dated conversation directories.

## Browser development

Follow the [browser setup](README.md#local-browser-preview) on this branch. FastAPI serves the built frontend and local API on port 5173. Leave it running and use `npm --prefix web run dev` in a second terminal for React hot reload at [127.0.0.1:5174](http://127.0.0.1:5174/). Vite proxies API requests to the first server. The native app remains a separate entry point. Browser generation uses the desktop profile lock and runs the shared batch pipeline. Keep model calls and extraction mocked in browser tests.

Run `npm --prefix web run build` after frontend changes. Then run `PLAYWRIGHT_CHANNEL=chrome npm --prefix web test` with Google Chrome installed, or install Chromium with `cd web && npx playwright install chromium` and run `npm test` there. Playwright starts a temporary server on port 5317 with synthetic papers. The Python suite covers API behavior and file access.

## Architecture

- atlas/library.py copies a stable database and WAL snapshot into a temporary directory, runs SQLite checks there, ignores trashed attachments and groups by DOI or title. Only PDF files under storage are indexed. Supplement detection and primary-file selection are heuristic. Large libraries may need a change feed. The app never writes to Zotero.
- atlas/extract.py handles PDFium, keyword tags, date hints and local reference matches. atlas/review.py defines the chat contract and Markdown renderer. atlas/decks.py renders native PowerPoint shapes and speaker notes.
- atlas/index.py serializes processing and caches by metadata, path, modification time and size. Changed records may need a fresh review. Previous edited reviews are archived. The local JSON index is intended for one desktop user. Do not run multiple writers.
- atlas/discovery.py handles opt-in network requests. atlas/app.py and widgets.py implement the PySide6 UI and worker dispatch.
- Run tests with temporary fixtures. Never commit the local data directory, PDFs, tokens or generated decks. Check dependency licenses, OS signing and update strategy before redistribution.

## Versioning

The preview baseline is 0.1.0. Set the application version in `pyproject.toml` and refresh `uv.lock` with `uv lock`. For each release, update the README badge and [changelog](CHANGELOG.md). Check the source and packaged versions with `python main.py --version` and `"dist/PaperAtlas Dev.app/Contents/MacOS/PaperAtlas Dev" --version` in the project environment.

Use patch increments for fixes and minor increments for features during 0.x. Document breaking changes and data migrations before tagging a release as `vMAJOR.MINOR.PATCH`. Reserve 1.0 for a stable workflow and data format.

## Building and distributing

The app and development tools use `pyproject.toml` and `uv.lock`. The optional MinerU environment stays separate. Existing users can run `uv sync --locked` in the checkout. This removes extra packages from the project environment, so keep unrelated tools elsewhere. Bundled app users need no setup.

Use `uv run --locked sh packaging/mac.sh` for the regular profile or `uv run --locked sh packaging/dev.sh` for the isolated development profile. Both use the [vector logo](docs/assets/logo.svg). Run `uv run --locked python packaging/icon.py` on macOS to regenerate the README cover and application icon after editing the logo.

These builds are ad hoc signed for local testing. Before publishing binaries, check [third-party notices](THIRD_PARTY.md), sign and notarize the app, and provide checksums, compatibility notes and release notes.

## Updating the bundled PDF extractor

The build runs `packaging/bundle_mineru.py` before PyInstaller. It creates a clean managed Python 3.12 distribution, installs the MinerU version in `atlas/installer.py`, verifies its renderer and CLI, and adds a compressed archive to the application. Keep runtime files in ignored build directories. For each release, review newer MinerU versions and dependency notices, update the version pin after compatibility testing, then verify extraction on a representative paper and compare page numbers, captions and tables. Model weights download separately. The app reuses existing installations of the same version and leaves older versions intact.
