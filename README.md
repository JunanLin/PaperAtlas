# PaperAtlas · macOS preview

Open **PaperAtlas Dev.app**. This build is for Apple Silicon on macOS 14 or later. It bundles Python and Qt. You can move the app into Applications after quitting it. This is a local development build with an ad hoc signature. Public distribution, notarization and Windows/Linux packages remain future work.

## Try it

1. Choose **Preferences** to check the source. The default is the Zotero data directory containing both zotero.sqlite and storage. Selecting an ordinary PDF folder also works, with filename-based metadata. Use a dedicated input directory.
2. The library checks for additions on startup and every minute while open. Leave the window open or minimized. There is no login item or system daemon.
3. Search for a title or author and filter by topic and Zotero collection. Selecting a row displays the abstract, embedded review slides when available and a collapsible list of citation matches. **Check visible** and **Uncheck visible** affect the current filter. **Uncheck all** also clears hidden rows. **Citation map** keeps the filtered set on a year-by-topic canvas. Scroll to zoom, drag to pan, and click a node to emphasize its links. **Show list** reveals the filtered papers. Dot radius grows logarithmically with incoming citation matches. OpenAlex counts sends filtered DOIs to OpenAlex and uses local counts for unmatched records.
4. In Library, **Slides** opens the stored presentation. On the map, **Preview slides** in the paper panel displays the deck in place. Use **More → Open Slide File** for the PowerPoint file. Check multiple rows, then use **Export** to create a single editable deck, oldest first. Checked papers persist across filters until cleared. Without checkmarks, export uses the current paper. Exports rebuild from the records. Save hand edits in a separate copy because regenerated files can be replaced.
5. Choose Atlantic, Midnight or Folio in Preferences. To supply your own background and branding, save a 16:9 PowerPoint as a .pptx with zero slides, keeping your slide master and a Blank layout. Clear the master path to return to built-ins. Choose a matching light or dark design for the text. The renderer positions its own text boxes. It does not infer arbitrary placeholders, copy existing content slides or merge manual edits. A change affects new decks and exports.
6. **More → Open review folder** shows papers/<ID>/paper.json, review.md and slides.pptx. Use active.json as the agent index. Removed items leave the active list but their files remain. Local PDF text, model outputs, file paths and metadata are plaintext. Keep this folder private. Back it up before moving machines.

## Reading the citation map

An arrow points from the citing PDF to the cited paper. Select a dot to see orange outgoing matches, blue incoming matches and purple double arrows for reciprocal matches. At overview scale, zoom in for short or overlapping connections. Hover over a line for the match method, dates and available PDF page, reference number and arXiv ID. These are local text matches. Reference numbers and nearby identifiers are inferred from surrounding text. Dashed lines flag a missing or ambiguous date, a reversed date order, or a match made without a clear reference section. A later revision can legitimately cite a paper that appeared after the original version.

The timeline changes positions while keeping the same local PDF matches. **First appearance** uses the earliest known date or your override. **Find missing dates** applies to this view. **Local PDF version** reads recognizable arXiv, posting or publication stamps on the first page. **Journal publication** uses the saved Crossref journal date, then publication statements or Zotero dates for journal articles. Neither the first-page stamp nor the Zotero date guarantees the exact revision date. Missing dates stay in the undated column. Year-only and month-only positions use July 1 and the 15th respectively.

## Model options

On startup and every minute, PaperAtlas indexes new PDFs locally with PDFium for search, classification and citation matching. No review, slide deck or full Markdown is created at this point unless auto-send is enabled for a new paper. Existing offline previews are ignored. The Library shows the abstract and a review invitation until a review is available.

- Choose **More → Review prompt** to inspect the exact evidence and change guidance. Choose **Review paper** for one paper or check Library rows and choose **Review checked**. The searchable dialog shows new work, replacements and previous models. Same-model papers are unchecked by default. A known change of endpoint counts as a different provider. Legacy reviews with no endpoint match by model name. Changing the extractor alone leaves same-model rows unchecked. Check those rows explicitly to rerun them. Bulk check and clear affect visible rows only. The summary includes hidden checked rows.
- Reviews run sequentially. **Stop after this paper** leaves later items untouched. Successful replacements archive the prior files under archive/<ID>. Reports live under runs/. Always check quotations and original exhibits before presenting. A model ID records the configured model, which may be a provider alias.
- For an OpenAI-compatible chat endpoint set the base URL, exact model ID and optional API key in Preferences. Examples include http://127.0.0.1:11434/v1 for Ollama and http://127.0.0.1:1234/v1 for LM Studio. Start the server and load a model with sufficient context first. The prompt includes the full text of the selected Markdown source. **Review paper** opens the review queue for one paper. The optional auto-send setting covers previously unseen papers, including bulk imports. API keys default to session-only. To reuse a key after restarting, select **Save key locally for this connection (unencrypted)** and save. Each endpoint or advanced connection has its own plaintext file under the profile’s `api-keys/` folder, with owner-only permissions (folder 0700, files 0600). Other software running as your user and backups can access these files. Keep this folder out of version control and shared copies. Uncheck and save to remove the saved copy. Clear the field too to end session use. Auto-send resets on every launch. A failed automatic review leaves the paper unreviewed and logs the error in last-errors.txt. Retry manually.
- To reach a workstation, use a secured HTTPS endpoint or an SSH tunnel such as `ssh -N -L 127.0.0.1:11435:127.0.0.1:11434 user@workstation`, then set http://127.0.0.1:11435/v1. This requires authorized SSH access and a route to the host via a LAN, VPN or gateway. Keep the inference server on loopback. Do not expose an unauthenticated model service to the internet.
- The app checks that supporting quotations occur on the specified page. This cannot establish whether the conclusion follows from that quotation. Verify claims before presenting. Check provider terms, costs and permissions before sending copyrighted, sensitive or unpublished work.

## Discovery and provenance

The daily digest uses arXiv RSS (quant-ph, cs.LG, cs.AI, q-bio.BM) and the previous calendar day's bioRxiv API results, capped at 1,500 records. Customize three comma-separated lists in Preferences. Change caps on Daily digest before fetching. The overall limit truncates in tier order. Local ranking favors title matches, excludes known titles and returns up to 6 core, 4 adjacent and 2 exploratory results. No personal library is sent to feed services. Scheduling checks while open, with no backfill of skipped days. The retrieval date can differ from the feed announcement date. A partial fetch shows a warning. If feeds are unreachable, the last saved digest remains available. While daily fetching is enabled and the app is open, network failures retry after about 2, 5 and 15 minutes, then hourly. Use **Fetch new papers** to retry. **Digest history** displays saved recommendations by fetch date, newest first. When a refresh changes the recommendations on the same day, earlier lists are preserved locally. Changing interests or limits affects future fetches. Browsing history does not fetch papers or change Zotero.

The default timeline uses Zotero dates, filename years and inferred arXiv months. Paper details link to a Zotero DOI or fall back to the saved HTTP(S) URL. Use **Citation map → Find missing dates** for filtered papers with incomplete dates, **More → Timeline date** for one record or enable online lookup in Preferences for new imports. These send identifiers to Crossref, OpenAlex, PubMed, arXiv and/or bioRxiv. For records without identifiers, tick **Include titles** to send normalized titles to OpenAlex. The count on **Find dates** shows how many papers will be checked. Automatic imports never use title search. A unique match must agree on title and first author surname with publication years within two years. The app checks source dates and leaves uncertain matches unresolved. Crossref supplies exact publication or posting dates. OpenAlex helps locate preprints. The earliest supported day may be a preprint date. Choose **Verify date** in paper details. Crossref records show publication dates in a dialog with optional publisher and raw JSON links. Older records retrieve missing details by DOI when opened. Preprint links open the source website. A differing Crossref journal date is shown separately. Manual overrides are preserved. Only linked versions are checked. A journal paper can have an earlier unlinked preprint. No exhaustive earliest-date guarantee. Citation matches come from local text and can miss abbreviated references or match unrelated passages. Only links inside the filtered set are visible.

## Development

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) once. Run these commands from the repository root. uv selects Python 3.12, downloads it if needed and manages the project's local `.venv`. No activation is required.

```sh
uv sync --locked
uv run --locked python main.py --dev
```

For tests and local Apple Silicon builds:

```sh
uv run --locked python main.py --self-test
uv run --locked pytest -q
uv run --locked ruff check atlas tests
uv run --locked sh packaging/dev.sh
```

The app and development tools use `pyproject.toml` and `uv.lock`. The optional MinerU environment stays separate. Existing users can run `uv sync --locked` in the checkout. This removes extra packages from the project environment, so keep unrelated tools elsewhere. Bundled app users need no setup.

- atlas/library.py copies a stable database and WAL snapshot into a temporary directory, runs SQLite checks there, ignores trashed attachments and groups by DOI or title. Only PDF files under storage are indexed. Supplement detection and primary-file selection are heuristic. Large libraries may need a change feed. The app never writes to Zotero.
- atlas/extract.py handles PDFium, keyword tags, date hints and local reference matches. atlas/review.py defines the chat contract and Markdown renderer. atlas/decks.py renders native PowerPoint shapes and speaker notes.
- atlas/index.py serializes processing and caches by metadata, path, modification time and size. Changed records may need a fresh review. Previous edited reviews are archived. The local JSON index is intended for one desktop user. Do not run multiple writers.
- atlas/discovery.py handles opt-in network requests. atlas/app.py and widgets.py implement the PySide6 UI and worker dispatch.
- Run tests with temporary fixtures. Never commit the local data directory, PDFs, tokens or generated decks. Check dependency licenses, OS signing and update strategy before redistribution.

Next engineering priorities are resilient background jobs, metadata-only refresh without losing edits, model evaluation against expert reviews, richer preprint matching, full-library timeline navigation, and release testing across platforms.

## Visual evidence

Layout creates local per-page PNGs and JSON layout text plus candidate tables under layout/<fingerprint>. Inspect numbers against page images. These files are not automatically sent to models. New exports can include a candidate figure cropped above a caption. Check crop boundaries, relevance and reuse permission. Optional paper.json visuals use zero-based section keys and [one-based page, left, top, right, bottom] normalized coordinates. Optional headlines override section titles.
# PaperAtlas with Strata on a personal Mac

Quit PaperAtlas. Unzip PaperAtlas-Dev.zip, then drag the application into Applications and replace the old copy. Keep the existing Application Support folder. This is an Apple Silicon preview with an ad hoc signature and no Apple notarization. Use a trusted copy only.

## Direct Tailscale

1. Start Strata and load a model on Linux. Connect both devices to the same permitted tailnet.
2. In **Preferences**, choose **Advanced · SSH / Tailscale**. Choose **Direct Tailscale**. Enter only the workstation’s Tailscale IPv4 address and set Strata port to 8080. No SSH login is involved.
3. Paste the Strata API key alone. Click **Test and list models**, select the model ID and save. The test sends a models request without paper content.
4. Try **Review** on one unreviewed paper. Check the returned text against the PDF. A successful model listing does not guarantee enough context, valid JSON or exact quotations.
5. Enter the key each session unless you saved it for this connection. Auto-send is off after startup or connection changes. Enable it in Preferences only after testing.

Direct mode sends HTTP to the specified IP without system proxies or redirects. Its confidentiality relies on Tailscale. Confirm the peer in Tailscale before entering the key. The IP range alone does not authenticate a device. Restrict access to Strata using workstation firewall and tailnet rules. Do not expose it publicly.

## Managed SSH

Choose Managed SSH and supply your usual trusted SSH hostname or IP, Linux username, SSH port (normally 22), Strata port and API key. Leave the forwarding checkbox off for a Strata server listening on workstation localhost. If it only listens on the Tailscale IP, use that IP for the workstation and enable the checkbox. Test, select and save.

PaperAtlas uses macOS OpenSSH with strict host verification, noninteractive authentication and a private Unix socket. It opens the tunnel on test, reconnects on launch and after interruptions, and closes it on normal exit. A failed connection backs off for a minute. No Terminal or local port 11435 is needed. For SSH-only access, Strata can listen on loopback alone. Disconnect under Strata to return to ordinary API settings.

A password-only SSH login, an untrusted host key, a locked key unavailable to GUI applications or disabled TCP forwarding can prevent automatic login. Use Direct Tailscale if available. The Strata key is unrelated to the SSH login. If you use an SSH config alias, avoid aliases with additional LocalForward rules that conflict with existing sessions.

A 401/403 indicates an authorization problem. A 404 can mean a wrong port or incompatible API. If model listing works but review generation fails, check the model, context window, provider timeout and response formatting. The desktop model adapter sends full Markdown text.

## Development preview

Run `uv run --locked python main.py --dev` or build with `uv run --locked sh packaging/dev.sh`. This development build uses a separate PaperAtlas Dev data directory. Keep its name unchanged. In Preferences choose DeepSeek, OpenAI, Custom / local, or Advanced for managed SSH and direct Tailscale. This replaces the old Strata sidebar entry. Changing providers clears the session key and turns off auto-send. More → Review prompt previews the exact user message and accepts extra global guidance. Map positions use elapsed days with mid-month and mid-year proxies for incomplete dates. Double-click a dot or use Preview for an embedded reading view of the saved slides. It renders PaperAtlas text, lines and images, not arbitrary PowerPoint themes or animations.

## Sources and timeline metadata

Choose **Preferences → MinerU tier**. Start with Basic. MinerU produces the editable Markdown for review. PDFium indexes papers and pdfplumber helps locate visual regions. The first request to edit the source, preview a prompt or run a review creates Markdown and local page images for that PDF and extractor. The PDF is the reference document. Check tables and equations against the linked images.

**More → Edit source Markdown** opens the file used for review. Save corrections in place and preserve every `## PDF page N` heading in order. **More → Review prompt** refreshes after saves. Every review reads the file again, omitting generated page links and separators. Changes do not trigger a paid request or replace a deck. Explicitly check a same-model row to regenerate it. **More → Review Markdown** opens the generated summary, which is separate from the source. Changing PDF content, parser, external executable or MinerU tier may select a separate source file. Edits stay with the previous source.

The standard model request includes full text and guidance. Original images and PDFs stay local. Check cost and context limits before bulk reviews. The deck builder locates captions for suggested exhibits and crops the PDF locally. Check the resulting crops, especially for multi-column layouts.

New reviews put Contribution and Comparisons on slide one, Methods and Data or systems on slide two, and Findings and Limitations on slide three. Methods and Findings can each contain two bullets. Each section has a single supporting quotation, so check both bullets against the paper. Existing reviews keep their saved content until regenerated.

### Install MinerU for reviews

Choose **Preferences → Install MinerU 4.4.6**, then **Save**. First use also offers installation if the extractor is missing. The Apple Silicon app bundles uv and downloads isolated Python 3.12 and MinerU into user storage. The first parse can download additional model weights. No administrator access is needed. See [dependency terms](THIRD_PARTY.md).

The app offers the version tested with this build in Preferences. It never upgrades an existing environment in place. Switching versions can select new Markdown. Keep the previous environment to return to its edited sources. See the [review pipeline comparison](docs/summarizers.md).

### Manual installation

The local index works without MinerU. Reviews require a separate environment and model weights. Allow several gigabytes for downloads.

```sh
python3.12 -m venv "$HOME/MinerU"
"$HOME/MinerU/bin/python" -m pip install "mineru==4.4.6"
```

Choose the trusted **mineru-kit** executable inside the corresponding bin folder. MinerU also needs its environment's adjacent Python interpreter. Basic is the tested local tier. Flash, standard and advanced depend on hardware and model availability. First use downloads weights. A failed extractor stops that paper. Review source and review model are independent. Cached results are keyed by document content, executable path and modification time, and MinerU tier. Recreate the environment when upgrading a pinned version.

More → Timeline date allows manual year, month or day precision and removal of the override. Identifier lookup uses OpenAlex for journal DOIs and arXiv or bioRxiv when linked. Timeline changes do not rewrite existing presentations. OpenAlex counts refreshes the filtered set on demand. Cached DOI counts survive restarts. Unmatched papers use links inside the current filter.

The macOS bundle self-test constructs a verified TLS context. Run the built executable with --network-test to probe public endpoints without using a key or any library data. An HTTP 401 from the DeepSeek models endpoint is expected without a key.

## Reading preview

Daily digest uses direct bioRxiv v1 links for new announcements and repairs cached DOI links at display time. Long abstracts expand inline. Selecting a map dot centers it and opens its details. Expanding **Library citation matches** scrolls the list into view. Click again, click empty space or use Close paper to clear. Double-click for slides.


See [CONTRIBUTING.md](CONTRIBUTING.md) for development, testing and release management.
