# Third-party software

The MIT license covers PaperAtlas source. Dependencies and downloaded models retain their own terms. This repository distributes source. The local build scripts produce a macOS development bundle.

- [Qt for Python](https://doc.qt.io/qtforpython-6/licenses.html) and Shiboken use LGPLv3 or GPL options. The development bundle loads separate Qt libraries.
- [PDFium and pypdfium2](https://github.com/pypdfium2-team/pypdfium2) include BSD, Apache and component notices. [pdfplumber](https://github.com/jsvine/pdfplumber) and [python-pptx](https://github.com/scanny/python-pptx) use MIT. Requests uses Apache 2.0 and feedparser uses BSD.
- [uv](https://github.com/astral-sh/uv) is distributed under MIT or Apache 2.0. The macOS build includes its MIT notice. PyInstaller supplies a bootloader under its GPL exception.
- The macOS build includes a compressed, separate Python runtime, [MinerU](https://github.com/opendatalab/MinerU/blob/master/LICENSE.md) and dependencies. Source installs download these on demand. Model weights are fetched separately. MinerU 4.4.6 has additional commercial terms. Check its installed license and the licenses of downloaded model weights before deployment.

The local browser preview uses React, react-markdown, Lucide icons, FastAPI and Uvicorn. Its locally served Inter and Source Serif 4 fonts use the SIL Open Font License 1.1. The font packages under `web/node_modules/@fontsource-variable/` include their license files.

Before distributing binaries, collect version-specific notices for all bundled dependencies and satisfy applicable source and relinking requirements.
