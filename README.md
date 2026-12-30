<p align="center">
  <img src="docs/assets/cover.svg" width="100%" alt="PaperAtlas">
</p>

<p align="center">
  <strong>Explore citations in your Zotero library and turn papers into editable slides.</strong>
</p>

<p align="center">
  <a href="https://github.com/JunanLin/PaperAtlas/releases/tag/v0.1.0"><img alt="Version 0.1.0 preview" src="https://img.shields.io/badge/version-0.1.0_preview-10695f"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-103344"></a>
  <a href="https://github.com/JunanLin/PaperAtlas/actions/workflows/tests.yml"><img alt="macOS tests" src="https://github.com/JunanLin/PaperAtlas/actions/workflows/tests.yml/badge.svg?branch=main"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#demos">Demos</a> ·
  <a href="docs/guide.md">User guide</a> ·
  <a href="CONTRIBUTING.md">Development</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

PaperAtlas is a desktop app for following a research question across papers. Start with a Zotero collection or a folder of PDFs. The app builds a local index and leaves your Zotero library unchanged.

## Quick start

**macOS 14+ on Apple Silicon** · Windows and Linux support is planned. The current preview runs from source.

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) once. If you use Homebrew, run `brew install uv`.
2. [Download the source ZIP](https://github.com/JunanLin/PaperAtlas/archive/refs/tags/v0.1.0.zip), unzip it and open Terminal in the extracted folder.
3. Run this command to install dependencies and launch PaperAtlas.

```sh
uv run --locked --no-dev python main.py
```

Use the same command to launch again. In **Preferences**, confirm your Zotero data folder or choose a PDF folder. Open **Citation map** and select a paper to see its connections.

## Demos

Expand a workflow to watch it in PaperAtlas. These recordings use fictional papers and sample model and feed responses. Processing times are shortened.

<details>
<summary><strong>Citation map</strong> · Trace references and see who cited a paper</summary>

Select a paper to highlight its references in orange and papers that cite it in blue. Hover over a connection to check the matching reference and PDF page. Switch timelines to compare preprint and journal dates.

![Selecting a paper on the citation map and inspecting the reference behind an orange arrow](docs/assets/citation-map.gif)

</details>

<details>
<summary><strong>Automatic slides</strong> · Generate and preview an editable PowerPoint deck</summary>

Choose **Review paper** to generate a detailed Markdown review and a keyword-guided slide deck. Use **Read review** and **View slides** to check figures and page references before combining selected reviews into one deck.

![Running a paper review and paging through three generated slides with figures from the sample PDF](docs/assets/slide-review.gif)

</details>

<details>
<summary><strong>Personalized daily digest</strong> · Rank new papers by your interests</summary>

Set keywords for **Core**, **Adjacent** and **Explore**. PaperAtlas ranks arXiv and bioRxiv papers locally and shows which keywords matched. Use **Digest history** to revisit earlier recommendations.

![Setting interest keywords, enabling daily updates and browsing ranked papers with matching terms](docs/assets/daily-digest.gif)

</details>

## Optional AI reviews

Browsing and citation mapping work locally without an API key. For reviews, open **Preferences** and enter an OpenAI-compatible base URL and chat model ID or set up SSH / Tailscale. MinerU is prepared automatically on first use. Select **More → Review prompt** to inspect the text before sending it.

Reviews send extracted text to the model you choose. Check quotations, figures and citation matches against the original paper before presenting. [Review setup and privacy](docs/guide.md#review-a-paper)

## License

PaperAtlas is available under the [MIT License](LICENSE). [Third-party software](THIRD_PARTY.md), including MinerU and its model weights, has separate terms.
