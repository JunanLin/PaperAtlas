# PaperAtlas user guide

[Quick start](../README.md#quick-start) · [Citation map](#reading-the-citation-map) · [Reviews](#review-a-paper) · [Daily digest](#daily-digest) · [Remote models](#remote-models)

## Library and exports

1. Choose **Preferences** to check the source. The default is the Zotero data directory containing both zotero.sqlite and storage. Selecting an ordinary PDF folder also works, with filename-based metadata. Use a dedicated input directory.
2. The library checks for additions on startup and hourly while open. Choose **Sync local papers** in the sidebar to check immediately. Saving Preferences also triggers a sync. Leave the window open or minimized. There is no login item or system daemon.
3. Search for a title or author and filter by topic and Zotero collection. Selecting a row displays the abstract, embedded review slides when available and a collapsible list of citation matches. **Select All** and **Deselect All** affect the current filter. **Uncheck all** also clears hidden rows. **Citation map** keeps the filtered set on a year-by-topic canvas. Scroll to zoom, drag to pan, and click a node to emphasize its links. **Show list** reveals the filtered papers. Dot radius grows logarithmically with incoming citation matches.
4. In Library, **View slides** opens the stored presentation. On the map, **View slides** in the paper panel displays the deck in place. Use **More → Open Slide File** for the PowerPoint file. Check multiple rows, then use **Export** to create a single editable deck, oldest first. Checked papers persist across filters until cleared. Without checkmarks, export uses the current paper. Exports rebuild from the records. Save hand edits in a separate copy because regenerated files can be replaced.
5. Choose Atlantic, Midnight or Folio in Preferences. To supply your own background and branding, save a 16:9 PowerPoint as a .pptx with zero slides, keeping your slide master and a Blank layout. Clear the master path to return to built-ins. Choose a matching light or dark design for the text. The renderer positions its own text boxes. It does not infer arbitrary placeholders, copy existing content slides or merge manual edits. A change affects new decks and exports.
6. **More → Open review folder** shows `papers/<ID>/paper.json`, review.md and slides.pptx. Use active.json as the agent index. Removed items leave the active list but their files remain. Local PDF text, model outputs, file paths and metadata are plaintext. Keep this folder private. Back it up before moving machines.

Choose **Manage families** in the sidebar to add a family or remove an unused custom one. Built-in families stay available. Custom families are assigned manually. Choose **Change family** beside the topic in a paper’s details or under **More**. The chosen family replaces the automatic topics in the library filter and sets the map lane. PaperAtlas keeps this choice across syncs for the same paper ID. Select **Automatic** to restore the inferred topics. This change stays local and leaves existing slides and notes untouched.

## Reading the citation map

**Exclude reviews** temporarily hides likely review articles, surveys and meta-analyses from the map and its list. Click again to restore them. Hover over a flagged dot to see the signal. PaperAtlas looks for English phrases in the title and abstract and article labels at the start of the PDF. It can miss reviews and misclassify original research. This filter is independent of saved slides and review drafts.

**Thicker lines** indicate more in-text mentions. Hover for the count in each direction. Width grows logarithmically up to a cap. Reciprocal links use the larger count. Frequency is a rough indicator of attention. A paper can depend on a method it cites only once.

The automatic library scan uses local PDF text with no added API calls or model costs. Hover over a line for the count, inferred style and confidence. The confidence labels describe rules, not measured probabilities.

- **High confidence** requires a uniquely matched numbered reference and square brackets. For example, [27], [12, 27] and [26–28] each count once for reference 27. Plain 27 is ignored.
- **Medium confidence** covers inferred citations. Parenthetical numbers must use multiple valid labels and pass checks for nearby equation, figure and section labels. When those styles are absent, PaperAtlas looks for repeated small, raised digits after prose. It checks candidate pages with PDFium and caches the counts by PDF fingerprint. For unnumbered bibliographies, it looks for forms like (Smith, 2023) and Smith et al. (2023), skipping ambiguous author–year pairs among linked papers.
- **Unavailable** means the scan found insufficient evidence. These links keep the same thin line as a single mention. Mixed styles, scanned pages, unusual bibliography numbering and isolated superscripts can lead to missed counts. Footnotes and mathematical notation can still resemble citations.

A centered arrow points from the citing PDF to the cited paper. Select a dot to see orange outgoing matches, blue incoming matches and purple double arrows for reciprocal matches. At overview scale, zoom in for short or overlapping connections. Hover over a line for the match method, dates and available PDF page, reference number and arXiv ID. These are local text matches. Reference numbers and nearby identifiers are inferred from surrounding text. Dashed lines flag a missing or ambiguous date, a reversed date order, or a match made without a clear reference section. A later revision can legitimately cite a paper that appeared after the original version.

Use **?** beside **Timeline** to compare date sources. **Find missing dates** checks the current filter in every mode.

- **First appearance** looks for the earliest known date, including preprints. A manual override takes priority.
- **Journal publication** uses a verified Crossref journal article date, a published date printed in the PDF or a Zotero journal date. Lookup leaves the first appearance untouched. A preprint may never have a journal record.

Papers without evidence stay undated. Year-only and month-only positions use July 1 and the 15th respectively.

The default timeline uses Zotero dates, filename years and inferred arXiv months. Paper details link to a Zotero DOI or fall back to the saved HTTP(S) URL. Use **Citation map → Find missing dates** for filtered papers with incomplete dates, **More → Timeline date** for one record or enable online lookup in Preferences for new imports. These send identifiers to Crossref, OpenAlex, PubMed, arXiv and/or bioRxiv. For records without identifiers, tick **Include titles** to send normalized titles to OpenAlex. The count on **Find dates** shows how many papers will be checked. Automatic imports never use title search. A unique match must agree on title and first author surname with publication years within two years. The app checks source dates and leaves uncertain matches unresolved. Crossref supplies exact publication or posting dates. OpenAlex helps locate preprints. The earliest supported day may be a preprint date. Choose **Verify date** in paper details. Crossref records show publication dates in a dialog with optional publisher and raw JSON links. Older records retrieve missing details by DOI when opened. Preprint links open the source website. A differing Crossref journal date is shown separately. Manual overrides are preserved. Only linked versions are checked. A journal paper can have an earlier unlinked preprint. No exhaustive earliest-date guarantee. Citation matches come from local text and can miss abbreviated references or match unrelated passages. Only links inside the filtered set are visible.

More → Timeline date allows manual year, month or day precision and removal of the override. Identifier lookup uses OpenAlex for journal DOIs and arXiv or bioRxiv when linked. Timeline changes do not rewrite existing presentations.

**Update citation counts** queries OpenAlex for the whole library each time you click. It sends DOI identifiers, including inferred arXiv DOIs, then normalized titles for unmatched papers with an author. Check that you can share those titles before using it. A unique title match must agree with author and year when available. Counts persist across restarts. Unmatched dots use incoming matches in the current view. Hover over a dot to see which source it uses.

## Review a paper

On startup and hourly, PaperAtlas indexes new PDFs locally with PDFium for search, classification and citation matching. No review, slide deck or full Markdown is created at this point unless auto-send is enabled for a new paper. Existing offline previews are ignored. The Library shows the abstract and a review invitation until a review is available.

### Automatic PDF extraction

MinerU converts a PDF into page-numbered Markdown for reviews. PaperAtlas detects the managed 4.4.6 installation automatically. The macOS build includes a compressed Python runtime and MinerU dependencies. PaperAtlas unpacks and checks them on first use if needed. Running from source uses uv to download the pinned environment if missing. Both use the basic tier automatically. Model weights are separate and may download on the first extraction. Allow several GB and leave the app open.

New releases can pin a newer version alongside the old one. A version change can create a separate source Markdown file. Keep any edits to the older file. See the [review pipeline comparison](summarizers.md).

### Choose a model

In **Preferences**, enter the OpenAI-compatible base URL and optional API key. Click **Test and fetch models** to request only the model list. Select a chat model or type an ID if the service lacks model discovery. Changing the endpoint clears the current model and switches to the saved key for the new URL, if any. Use **SSH / Tailscale setup** for a remote host.

The standard connection uses bearer authentication and appends `/models` and `/chat/completions` to your URL. Include any required version prefix, usually `/v1`. Remote URLs require HTTPS. Local loopback HTTP is supported. Services requiring other request formats, special headers or native APIs need a compatible endpoint. Listing models cannot test the context window or JSON output.

- For an OpenAI-compatible chat endpoint set the base URL, exact model ID and optional API key in Preferences. Examples include http://127.0.0.1:11434/v1 for Ollama and http://127.0.0.1:1234/v1 for LM Studio. Start the server and load a model with sufficient context first. The prompt includes the full text of the selected Markdown source. **Review paper** opens the review queue for one paper. The optional auto-send setting covers previously unseen papers, including bulk imports. API keys default to session-only. To reuse a key after restarting, select **Save key locally for this connection (unencrypted)** and save. Each endpoint or advanced connection has its own plaintext file under the profile’s `api-keys/` folder, with owner-only permissions (folder 0700, files 0600). Other software running as your user and backups can access these files. Keep this folder out of version control and shared copies. Uncheck and save to remove the saved copy. Clear the field too to end session use. Auto-send resets on every launch. A failed automatic review leaves the paper unreviewed and logs the error in last-errors.txt. Retry manually.
- To reach a workstation, use a secured HTTPS endpoint or an SSH tunnel such as `ssh -N -L 127.0.0.1:11435:127.0.0.1:11434 user@workstation`, then set http://127.0.0.1:11435/v1. This requires authorized SSH access and a route to the host via a LAN, VPN or gateway. Keep the inference server on loopback. Do not expose an unauthenticated model service to the internet.
- The app checks that supporting quotations occur on the specified page. This cannot establish whether the conclusion follows from that quotation. Verify claims before presenting. Check provider terms, costs and permissions before sending copyrighted, sensitive or unpublished work.

### Check the source and run a review

PDFium indexes papers and pdfplumber helps locate visual regions. The review model receives text extracted locally with MinerU.

**More → Edit source Markdown** opens the file used for review. Save corrections in place and preserve every `## PDF page N` heading in order. **More → Review prompt** refreshes after saves. Every review reads the file again, omitting legacy page links and separators. Changes do not trigger a paid request or replace a deck.  **More → Review Markdown** opens the generated summary, which is separate from the source. Changing PDF content or the bundled extractor version may select a separate source file. Edits stay with the previous source.

The standard model request includes full text and guidance. Original images and PDFs stay local. Check cost and context limits before bulk reviews. The deck builder locates captions for suggested exhibits and crops the PDF locally. Check the resulting crops, especially for multi-column layouts.

### Choosing prompts

Open **Prompts** in the sidebar to manage **Full review prompt** and **Slide prompt** independently. Select **Global default** to change the fallback for that stage. **Restore built-in** loads the original instructions from the app. Confirm with **Save global defaults and presets**. This does not regenerate existing reviews or presentations.

To create a preset, edit the text, choose **Save as new preset**, name it and check the families that should use it. For example, you could assign a Biology preset to Protein modeling and a CS preset to Machine learning. Repeat on the other tab if desired. Each family can use one preset per stage. Save before leaving the manager.

In **Review paper**, **Automatic** looks for a saved choice for the paper, then the first assigned family in its topic list, then the global default. A manual family takes priority over automatic classification. The same rules apply to automatic reviews. In a batch, select a row to preview the prompts that Automatic picks for that paper. Choosing a specific preset or editing the text applies to all checked papers for that run. Slide focus adds keywords to the slide request.

**Remember prompt changes for checked papers only** saves the stages or focus you changed. A saved preset follows edits to that preset. Custom text remains specific to the paper. Choose **Follow family settings** and save to clear a stage override. **Use global default** bypasses family assignments for that stage. **More → Review prompt** lets you inspect the prompt with the paper text and **Save for this paper** without sending a model request. These controls leave global defaults unchanged.

When reusing a saved review, edit **Slide prompt** and click **Regenerate slides**. To apply a full review prompt to a previously reviewed paper, uncheck **Reuse saved reviews or drafts**. PaperAtlas appends the required evidence and JSON instructions automatically.

1. The first request produces a full review with headings suited to the paper. Each section includes a PDF page and an exact passage that PaperAtlas checks locally. The instructions are editable. The evidence format stays fixed so the software can validate it.
2. The slide request includes sections with matched quotations, the slide focus and short captions detected in the PDF. It targets a five-minute briefing covering the question, method, main results, comparisons with earlier work, limitations and takeaways. The model selects artwork by label and writes speaker notes. PaperAtlas checks section indices, adds quotations to the notes and renders editable text and embedded pictures locally.

PaperAtlas checks each passage locally, with no extra model calls. It looks on the cited PDF page first, then up to two pages before or after it. A unique match nearby corrects the page and records the original number. A missing, malformed or ambiguous quotation leaves the section visible as **Unverified** with the reason. Compare it against the PDF. A matching passage alone cannot establish that a claim is accurate.

If no quotations match, PaperAtlas skips slides and keeps the prior deck. **Read draft** opens the latest full review when slide creation was skipped or failed. If any quotations matched, you can reuse that draft to retry slides without resending the paper. Drafts are specific to this paper and file fingerprint.

For a manual run you can opt into **Prefer published artwork**. PaperAtlas sends the DOI to NCBI and uses the [PMC Open Data service](https://pmc.ncbi.nlm.nih.gov/tools/cloud/) to look up the latest listed article version. It checks the DOI, label and opening caption words, then downloads matching PNG or JPEG files for selected exhibits. Accepted files stay in the profile’s figures folder for offline export. If access fails, the image is too small or the table is available only as XML, PaperAtlas uses the local crop when possible. Check reuse rights before sharing.

Both manual and automatic runs save the raw model text locally before parsing it, including malformed JSON. Look in the profile’s `runs/<timestamp>/` folder for `<paper ID>.review.txt` and `<paper ID>.slides.txt`. These plaintext files can contain sensitive excerpts. Keep them private.

**Read review** displays the Markdown. **View slides** shows the deck. Select **Reuse saved reviews or drafts** to make new slides from a two-stage review with one request. This uses the structured review in the paper record. When all selected papers have usable reviews, reuse is checked by default. Reusing the current saved review preserves its Markdown file. Manual Markdown edits do not change the structured input. Legacy records require a fresh review. If slide generation fails in a manual run, the validated first stage remains in `runs/<timestamp>/<paper ID>.json`. Check the [prompts](review-prompts.md) and the [previous one-pass instructions](previous-review-prompt.md).

- Choose **More → Review prompt** to inspect the exact evidence and change guidance. Choose **Review paper** for one paper or check Library rows and choose **Review checked**. The searchable dialog shows new work, replacements and previous models. For batches of multiple papers, same-model papers are unchecked by default. A known change of endpoint counts as a different provider. Legacy reviews with no endpoint match by model name. Changing the extractor alone leaves same-model rows unchecked. Check those rows explicitly to rerun them. Bulk check and clear affect visible rows only. The summary includes hidden checked rows.
- Reviews run sequentially. **Stop after this paper** leaves later items untouched. Successful replacements archive the prior files under `archive/<ID>`. Reports live under runs/. Always check quotations and original exhibits before presenting. A model ID records the configured model, which may be a provider alias.

### Figures and tables

Reviews extract text and crop exhibits directly from the PDF without saving full-page screenshots. **More → Export original pages** explicitly creates local per-page PNGs and JSON layout text plus candidate tables under layout/<fingerprint>. Inspect numbers against page images. These files are not automatically sent to models. The app looks above figure captions and below table titles. Click an image in the slide viewer for a larger view, then choose **Actual size** to inspect detail. Scanned pages, ambiguous labels, unusual caption positions or missing text may leave slides without artwork. Check crop boundaries, relevance and reuse permission. Optional paper.json visuals use zero-based section keys and [one-based page, left, top, right, bottom] normalized coordinates. Optional headlines override section titles.

## Daily digest

The daily digest uses arXiv RSS (quant-ph, cs.LG, cs.AI, q-bio.BM) and the previous calendar day's bioRxiv API results, capped at 1,500 records. Customize three comma-separated lists in Preferences. Change caps on Daily digest before fetching. The overall limit truncates in tier order. Local ranking favors title matches, excludes known titles and returns up to 6 core, 4 adjacent and 2 exploratory results. No personal library is sent to feed services. Scheduling checks run every minute while open, with no backfill of skipped days. The retrieval date can differ from the feed announcement date. A partial fetch shows a warning. If feeds are unreachable, the last saved digest remains available. While daily fetching is enabled and the app is open, network failures retry after about 2, 5 and 15 minutes, then hourly. Use **Fetch new papers** to retry. **Digest history** displays saved recommendations by fetch date, newest first. When a refresh changes the recommendations on the same day, earlier lists are preserved locally. Changing interests or limits affects future fetches. Browsing history does not fetch papers or change Zotero.

## Remote models

### Direct Tailscale

1. Start Strata and load a model on the host computer. Connect both devices to the same permitted tailnet.
2. In **Preferences**, choose **SSH / Tailscale setup**. Choose **Direct Tailscale**. Enter only the workstation’s Tailscale IPv4 address and set Strata port to 8080. No SSH login is involved.
3. Paste the Strata API key alone. Click **Test and list models**, select the model ID and save. The test sends a models request without paper content.
4. Try **Review paper** on one unreviewed paper. Check the returned text against the PDF. A successful model listing does not guarantee enough context, valid JSON or exact quotations.
5. Enter the key each session unless you saved it for this connection. Auto-send is off after startup or connection changes. Enable it in Preferences only after testing.

Direct mode sends HTTP to the specified IP without system proxies or redirects. Its confidentiality relies on Tailscale. Confirm the peer in Tailscale before entering the key. The IP range alone does not authenticate a device. Restrict access to Strata using workstation firewall and tailnet rules. Do not expose it publicly.

### Managed SSH

Choose Managed SSH and supply your usual trusted SSH hostname or IP, SSH username on the host, SSH port (normally 22), Strata port and API key. Leave the forwarding checkbox off for a Strata server listening on workstation localhost. If it only listens on the Tailscale IP, use that IP for the workstation and enable the checkbox. Test, select and save.

PaperAtlas uses macOS OpenSSH with strict host verification, noninteractive authentication and a private Unix socket. It opens the tunnel on test, reconnects on launch and after interruptions, and closes it on normal exit. A failed connection backs off for a minute. No Terminal or local port 11435 is needed. For SSH-only access, Strata can listen on loopback alone. Disconnect under Strata to return to ordinary API settings.

A password-only SSH login, an untrusted host key, a locked key unavailable to GUI applications or disabled TCP forwarding can prevent automatic login. Use Direct Tailscale if available. The Strata key is unrelated to the SSH login. If you use an SSH config alias, avoid aliases with additional LocalForward rules that conflict with existing sessions.

Direct Tailscale uses the model API and requires no SSH username. SSH and Direct Tailscale allow 15 minutes of idle time per model request by default. Change **Review timeout (min)** in the connection dialog for slower models. Batch reports in `runs/` include elapsed seconds per stage.

A 401/403 indicates an authorization problem. A 404 can mean a wrong port or incompatible API. If model listing works but review generation fails, check the model, context window, provider timeout and response formatting. The desktop model adapter sends full Markdown text.

## Troubleshooting

### Extractor setup

Check **Preferences → PDF extraction**. If setup fails, check disk space, access to model downloads and the installation under `~/.local/share/paperatlas/mineru-4.4.6`. Keep edited sources and the previous environment when troubleshooting.
### Test network access

The macOS bundle self-test constructs a verified TLS context. Run the built executable with --network-test to probe public endpoints without using a key or any library data. An HTTP 401 from the DeepSeek models endpoint is expected without a key.
