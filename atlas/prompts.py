"""Resolve each stage independently, including in mixed-family batches."""

KEYS = ("review_prompt", "slide_prompt")


def global_text(cfg, key):
    from .review import DEFAULT_REVIEW, DEFAULT_SLIDES

    if key == "slide_prompt":
        return cfg.get(key) or DEFAULT_SLIDES
    return "\n".join(
        filter(None, [cfg.get(key) or DEFAULT_REVIEW, cfg.get("guidance")])
    )


def resolve(cfg, paper, key, choice=None):
    """A session choice overrides paper settings, then family, then global."""
    presets = cfg.get("prompt_presets", {}).get(key, {})
    saved = cfg.get("paper_prompts", {}).get(paper.get("id"), {})
    choice = choice or saved.get(key) or {}
    if choice.get("text"):
        return choice["text"], "Paper override"
    name = choice.get("preset")
    if name in presets:
        return presets[name], name
    if not choice.get("global"):
        families = (
            [paper["manual_family"]]
            if paper.get("manual_family")
            else paper.get("topics", [])
        )
        mapping = cfg.get("prompt_families", {}).get(key, {})
        for family in families:
            name = mapping.get(family)
            if name in presets:
                return presets[name], f"{name} · {family}"
    return global_text(cfg, key), "Global default"


def for_paper(cfg, paper):
    choices = cfg.get("prompt_choices", {})
    return dict(
        cfg,
        guidance="",
        slide_keywords=cfg.get(
            "session_focus",
            cfg.get("paper_focus", {}).get(
                paper.get("id"), cfg.get("slide_keywords", "")
            ),
        ),
        **{key: resolve(cfg, paper, key, choices.get(key))[0] for key in KEYS},
    )


def save_choices(cfg, papers, choices):
    """Only changed stages are pinned. Following family settings removes a pin."""
    saved = cfg.setdefault("paper_prompts", {})
    for p in papers:
        entry = saved.setdefault(p["id"], {})
        for key, choice in choices.items():
            if choice.get("family"):
                entry.pop(key, None)
            else:
                entry[key] = choice
        if not entry:
            saved.pop(p["id"])
