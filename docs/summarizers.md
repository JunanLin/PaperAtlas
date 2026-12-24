# Choosing a scientific review pipeline

PaperAtlas gives one model the full page-indexed Markdown, requests six sections and checks one quotation per field. A quotation can match the page even when another claim in that field lacks support. The comparison below reviews published evidence and code. No competing model was run on a private library.

| Project | Evidence and relevance |
| --- | --- |
| [Paper2Slides](https://github.com/HKUDS/Paper2Slides) | The closest match for slide production. It separates document retrieval, structured summaries, exhibit selection and slide planning. Its examples do not establish higher accuracy on six-section reviews. |
| [PaperQA2](https://github.com/Future-House/paper-qa) | Gathers and grades evidence before answering. Its [evaluations](https://paper.wikicrow.ai) concern literature search, scientific questions and synthesis. This is a strong design to test for individual claims. Retrieval can also omit relevant appendices. |
| [LongCite](https://github.com/THUDM/LongCite) | LongBench-Cite measures correctness and citation quality in long-context answers using an automated judge. Sentence-level attribution is useful here. Correct citation location alone cannot establish correct interpretation of a table. |
| [SciTLDR](https://github.com/allenai/scitldr) | Its [benchmark](https://arxiv.org/abs/2004.15011) targets extreme scientific summarization. A one-sentence contribution is useful for titles but cannot test coverage of limitations or matched baselines. |
| [Paper2Poster](https://arxiv.org/abs/2505.21497) | Its authors report stronger results than GPT-4o-based multi-agent poster systems on most measures. PaperQuiz tests how much a reader can recover from a poster. The task combines text and visual layout and does not isolate summary accuracy. |

## Decision

Keep the full-document prompt as a baseline. No reviewed study directly establishes superiority over this prompt with the same model, papers and output budget. The most useful next experiment is evidence selection and verification for each bullet.

Use identical source Markdown, model version and output limits. Include both quantitative and theoretical papers. Blind reviewers to the pipeline and ask them to check every numerical claim, denominator, unit, uncertainty, comparison and page. Count unsupported claims per claim and missing required findings per paper. Report paired differences by paper alongside latency and total token cost. Keep model-written drafts separate from edited references.
