import json

from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QWidget

from atlas import batch, prompts, review
from atlas.prompt_editor import PromptEditor


def test_session_prompts(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    window = QWidget()
    window.home = tmp_path
    window.cfg = dict(
        model="test", endpoint="https://example.org/v1", review_prompt="Saved review"
    )
    section = dict(heading="Result", text="Tests.", quote="Measured outcome.", page=1)
    paper = dict(id="p", title="Demo", mode="AI draft", sections=[section])
    remember = False

    def edit(d):
        d.show()
        app.processEvents()
        tabs = d.findChild(PromptEditor)
        assert tabs.currentIndex() == 1
        for key, editor in tabs.editors.items():
            tabs.setCurrentIndex(prompts.KEYS.index(key))
            assert editor.isEnabled() and not editor.isReadOnly()
            editor.setPlainText("A long instruction.\n" * 100)
            app.processEvents()
            scroll = editor.verticalScrollBar()
            scroll.setValue(scroll.maximum())
            assert scroll.value() > 0
            tabs.cornerWidget().click()
            assert editor.toPlainText() == prompts.global_text(window.cfg, key)
            editor.setPlainText("Custom " + key)
        for check in d.findChildren(QCheckBox):
            if check.text().startswith("Remember prompt"):
                check.setChecked(remember)
        d.hide()
        return 1

    monkeypatch.setattr(QDialog, "exec", edit)
    assert batch.plan(window, [paper]) == [paper]
    assert window.cfg["review_prompt"] == "Saved review"
    assert "slide_prompt" not in window.cfg
    calls = []

    def complete(cfg, key, msg):
        calls.append(msg)
        return json.dumps(
            {
                "slides": [
                    {
                        "headline": "Results",
                        "points": [
                            {"section": 1, "label": "Result", "text": "Outcome"}
                        ],
                    }
                ]
            }
        )

    monkeypatch.setattr(review, "complete", complete)
    cfg = dict(window.cfg, **window.session_prompts, reuse_review=True)
    review.generate(paper, [], cfg, "")
    assert len(calls) == 1 and calls[0].startswith("Custom slide_prompt")
    assert review.SLIDE_FORMAT in calls[0]
    assert "Custom review_prompt" not in calls[0]
    assert review.prompt(paper, [], prompts.for_paper(cfg, paper)).startswith(
        "Custom review_prompt"
    )
    remember = True
    batch.plan(window, [paper])
    saved = json.loads((tmp_path / "settings.json").read_text())
    assert "slide_prompt" not in saved
    assert saved["review_prompt"] == "Saved review"
    assert prompts.for_paper(saved, paper)["slide_prompt"] == "Custom slide_prompt"
    assert prompts.for_paper(saved, paper)["review_prompt"] == "Custom review_prompt"
    assert prompts.for_paper(saved, dict(id="other"))["review_prompt"] == "Saved review"


def test_presets_and_scope(monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QInputDialog

    from atlas.prompt_editor import PresetPage

    app = QApplication.instance() or QApplication([])
    cfg = dict(review_prompt="global")
    for key in prompts.KEYS:
        page = PresetPage(cfg, key, key, ["Protein modeling", "Machine learning"])
        for i, name in enumerate(["Biology", "CS"]):
            monkeypatch.setattr(QInputDialog, "getText", lambda *args: (name, True))
            page.editor.setPlainText(name + " " + key)
            page.create()
            page.families.item(i).setCheckState(Qt.Checked)
            page.select.setCurrentIndex(0)
        page.apply(cfg)
    assert cfg["review_prompt"] == "global"
    bio = dict(id="bio", topics=["Protein modeling", "Machine learning"])
    cs = dict(id="cs", topics=["Machine learning"])
    editor = PromptEditor(cfg, bio)
    assert editor.overrides() == {}
    assert editor.values()["review_prompt"] == "Biology review_prompt"
    editor.selectors["slide_prompt"].setCurrentIndex(3)
    editor.show_paper(cs)
    assert editor.values() == dict(
        review_prompt="CS review_prompt", slide_prompt="Biology slide_prompt"
    )
    assert editor.overrides() == {"slide_prompt": {"preset": "Biology"}}
    prompts.save_choices(cfg, [cs], editor.overrides())
    assert prompts.for_paper(cfg, cs)["slide_prompt"] == "Biology slide_prompt"
    assert (
        prompts.for_paper(cfg, dict(cs, id="other"))["slide_prompt"]
        == "CS slide_prompt"
    )
    editor.selectors["slide_prompt"].setCurrentIndex(1)
    prompts.save_choices(cfg, [cs], editor.overrides())
    assert prompts.for_paper(cfg, cs)["slide_prompt"] == "CS slide_prompt"
    assert (
        prompts.for_paper(cfg, dict(bio, manual_family="Machine learning"))[
            "review_prompt"
        ]
        == "CS review_prompt"
    )
    assert app


def test_help_text():
    from atlas.help import MISSING, TIMELINE, formatted

    assert "Find missing dates" not in TIMELINE
    assert "OpenAlex" in MISSING
    assert "&lt;title&gt;" in formatted("<title>\nDates · 2024")


def test_mixed_batch_uses_stage_specific_presets(monkeypatch):
    cfg = dict(
        model="test",
        endpoint="https://example.org/v1",
        reuse_review=True,
        prompt_presets={
            "slide_prompt": {
                "Bio": "Review control groups.",
                "CS": "Explain complexity.",
            }
        },
        prompt_families={
            "slide_prompt": {"Machine learning": "CS", "Protein modeling": "Bio"}
        },
        paper_focus={"1": "gene expression"},
    )
    messages = []

    def complete(cfg, key, message):
        messages.append(message)
        return json.dumps(
            {
                "slides": [
                    {
                        "headline": "Example",
                        "points": [
                            {"label": "Result", "text": "Example", "section": 1}
                        ],
                    }
                ]
            }
        )

    monkeypatch.setattr(review, "complete", complete)
    for i, topic in enumerate(["Protein modeling", "Machine learning"], 1):
        p = dict(
            id=str(i),
            topics=[topic],
            sections=[
                dict(
                    heading="Result", text="Full section", quote="Exact passage", page=1
                ),
                dict(
                    heading="Excluded",
                    text="Unverified paragraph",
                    verification="unverified",
                ),
            ],
        )
        review.generate(p, ["Do not send full paper"], cfg, "")
    assert (
        messages[0].startswith("Review control groups.")
        and "gene expression" in messages[0]
    )
    assert (
        messages[1].startswith("Explain complexity.")
        and "gene expression" not in messages[1]
    )
    assert all(
        "Full section" in m
        and "Unverified paragraph" not in m
        and "Do not send full paper" not in m
        for m in messages
    )
