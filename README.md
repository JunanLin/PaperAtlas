<p align="center">
  <img src="docs/assets/cover.svg" width="100%" alt="Noetic">
</p>

<p align="center">
  <strong>Explore knowledge. Connect ideas. Create discoveries.</strong>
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

Noetic (formerly PaperAtlas) is an app for following a research question across papers. Start with a Zotero collection or a folder of PDFs. The app builds a local index and leaves your Zotero library unchanged.

## Quick start

**macOS 14+ on Apple Silicon** · Windows and Linux support is planned. The current preview runs from source.

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) once. If you use Homebrew, run `brew install uv`.
2. [Download the source ZIP](https://github.com/JunanLin/PaperAtlas/archive/refs/tags/v0.1.0.zip), unzip it and open Terminal in the extracted folder.
3. Run this command to install dependencies and launch PaperAtlas.

```sh
uv run --locked --no-dev python main.py
```

Use the same command to launch again. In **Preferences**, confirm your Zotero data folder or choose a PDF folder. Open **Citation map** and select a paper to see its connections.

## Local browser preview

This branch adds a React Library and paper reader alongside the desktop app. It opens the **PaperAtlas Dev** profile by default. You can index a folder directly from the browser. With Node.js 22.12+ and uv installed, run these commands from the repository root.

```sh
npm --prefix web ci
npm --prefix web run build
uv run --locked python -m atlas.web
```

Open [Noetic in your browser](http://127.0.0.1:5173/). On subsequent launches, only the last command is needed unless the frontend has changed. To read a different index, append `--home "/path/to/profile"` to the last command. Choose the profile containing `active.json`, not the folder of PDFs.

The server listens only on your computer and serves the selected profile without a login. Stop it with Ctrl+C when finished. Bookmarks and the last selection stay in this browser. Use **Sync local database** in the header to rescan the configured Zotero or PDF folder, update citations and reload the active library. This respects the identifier lookup setting and never starts AI reviews. PDFs removed from the folder leave the active list, while saved records remain on disk. Close the desktop app for this profile before saving preferences, testing models, syncing or generating.

Open **Preferences** using the gear in the upper right.

- **Model** supports OpenAI-compatible APIs, managed SSH, and direct Tailscale. Test & fetch models requests IDs only. Test a new remote connection before saving. API keys stay on the server for the session unless you opt into unencrypted local storage. Changing destinations clears the key field.
- **Library & slides** lets you select a Zotero data folder or PDF folder, a slide design and an optional empty widescreen PowerPoint master. **Save preferences** preserves the current index. **Save & sync** rebuilds the active list from the selected folder. Automatic reviews require opting in for that sync.
- **Discovery** saves your interests and can fetch daily recommendations while this page is visible. Open **Daily digest** to browse saved recommendations, expand abstracts, edit interests or fetch new papers from arXiv and bioRxiv. Limits apply to the next fetch. Digest history includes earlier lists from the same day when results changed.

Press `/` to search. Use the arrow keys in the paper list to switch papers. The reader shows the abstract, local PDF, citation matches, and any saved review or slides. Click a slide figure to zoom with the wheel or trackpad and drag to pan.

In **Citation map**, switch between first appearance and journal publication dates. The Library filters apply to the map. **Exclude reviews** hides likely survey and review articles. Click a dot to follow its connections or click a line for evidence. A selected paper opens alongside the map. Read its abstract, PDF, reviews and slides there, or choose **Open reader** for the full view. Close the panel with × or Escape. Drag to pan, scroll to zoom and choose **Fit** to restore the overview.

Dot size uses cached OpenAlex counts when available and incoming matches in the current view otherwise. The map works offline. **Lookups** lets you request online date or citation updates. Results last until the browser server stops. They leave the desktop index unchanged.

### Generate reviews and slides in the browser

Close the desktop app for the same profile before generating. Choose a paper and click **Generate** in the reader toolbar. **Choose more papers** also lets you select a batch from the current list. Use **Fetch models** to list model IDs from the configured endpoint. **Model for this run** applies to the whole batch and leaves the Preferences default unchanged. Verify the model and endpoint, edit the instructions or slide focus as needed, and start the run. Edited instructions apply to this run unless you choose to save them for the selected papers.

Full reviews send extracted PDF text to your configured model. Slide generation sends verified review sections and captions. Charges and first-use downloads may apply. When verified sections are available, **Regenerate slides** reuses them by default. Uncheck reuse to request a fresh review. Published artwork is optional and sends the DOI to NCBI.

Keep the local server running. The status banner lets you stop a batch after the current paper. Saved reviews and editable PowerPoint files appear in the reader. Earlier files are archived under the profile’s `archive` directory. If slide generation fails after the review was saved as a draft, inspect the draft before retrying.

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

Set keywords for **Core**, **Adjacent** and **Explore**. Noetic ranks arXiv and bioRxiv papers locally and shows which keywords matched. Use **Digest history** to revisit earlier recommendations.

![Setting interest keywords, enabling daily updates and browsing ranked papers with matching terms](docs/assets/daily-digest.gif)

</details>

## Optional AI reviews

Browsing and citation mapping work locally without an API key. For reviews, open **Preferences** and enter an OpenAI-compatible base URL and chat model ID or set up SSH / Tailscale. MinerU is prepared automatically on first use. Select **More → Review prompt** to inspect the text before sending it.

Reviews send extracted text to the model you choose. Check quotations, figures and citation matches against the original paper before presenting. [Review setup and privacy](docs/guide.md#review-a-paper)

## License

Noetic is available under the [MIT License](LICENSE). [Third-party software](THIRD_PARTY.md), including MinerU and its model weights, has separate terms.
