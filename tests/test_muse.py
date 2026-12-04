import copy
import json
from pathlib import Path

import pytest
from PIL import Image

import muse
from bot import config, imagegen, planner

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = json.loads((ROOT / "sample_plan.json").read_text())


@pytest.fixture
def repo(monkeypatch, tmp_path):
    monkeypatch.setattr(muse, "ROOT", tmp_path)
    monkeypatch.setattr(muse, "DRAFT", tmp_path / "muse" / "draft")
    monkeypatch.setattr(muse, "PLAN", tmp_path / "muse" / "draft" / "plan.json")
    monkeypatch.setattr(muse, "STATUS", tmp_path / "muse" / "status.md")
    monkeypatch.setattr(config, "OUT_DIR", tmp_path / "out")
    monkeypatch.setattr(config, "HISTORY_FILE", tmp_path / "history.json")
    monkeypatch.setattr(muse, "write_plan", lambda *a: planner.finalize(copy.deepcopy(SAMPLE)))

    def make_panels(plan, out):
        paths = []
        for i, _ in enumerate(plan["scenes"]):
            p = out / f"art_{i:02d}.png"
            Image.new("RGB", (64, 64), (200, 10 * i, 0)).save(p)
            paths.append(str(p))
        plan["art_notes"] = [[] for _ in paths]
        plan["art_checked"] = True
        return paths

    monkeypatch.setattr(imagegen, "make_panels", make_panels)
    return tmp_path


def test_draft_redraw_publish(monkeypatch, repo):
    n = len(SAMPLE["scenes"])
    muse.draft(tries=3)
    files = sorted(p.name for p in muse.DRAFT.iterdir())
    assert files == sorted(["REVIEW.md", "plan.json"] + [f"panel{i}.jpg" for i in range(1, n + 1)])
    review = (muse.DRAFT / "REVIEW.md").read_text()
    assert "## Panel 1: panel1.jpg" in review and "Automatic check: clean" in review

    sent = {}
    monkeypatch.setattr(imagegen, "generate", lambda prompt, out, seed=None: (sent.update(prompt=prompt),
                                                                             Image.new("RGB", (64, 64), "blue").save(out)))
    monkeypatch.setattr(imagegen, "tidy", lambda p: p)
    monkeypatch.setattr(imagegen, "inspect", lambda p, s: ["the cat isn't grey"])
    result = muse.redraw(2, "Crumbs naps in a basket while Waffle points at the map", None)
    assert "redraw 1" in result and "the cat isn't grey" in result
    plan = json.loads(muse.PLAN.read_text())
    assert plan["scenes"][1]["picture"].startswith("Crumbs naps") and plan["redraws"][1] == 1
    assert "The cat naps in a basket" in sent["prompt"] and "Crumbs" not in sent["prompt"]
    assert Image.open(muse.DRAFT / "panel2.jpg").getpixel((5, 5))[2] > 200          # the new picture is in place

    got = {}
    monkeypatch.setattr(muse, "voice_panels", lambda plan, out: plan.update(voice="orpheus") or [])
    monkeypatch.setattr(muse, "render_and_upload", lambda plan, voiced, out, history: got.update(plan=plan) or "abc")
    assert "shorts/abc" in muse.publish()
    assert got["plan"]["art_checked"] is True and got["plan"]["made_by"] == "muse"
    assert all(Path(a).is_absolute() for a in got["plan"]["art"])
    assert not muse.DRAFT.exists()                                                   # cleared after posting


def test_status_file_reports_failures(monkeypatch, repo):
    monkeypatch.setattr("sys.argv", ["muse.py", "publish"])
    with pytest.raises(SystemExit):
        muse.main()
    assert "publish FAILED. there is no draft" in muse.STATUS.read_text()
    (repo / "muse" / "request.json").write_text(json.dumps({"step": "redraw", "panel": 9}))
    muse.draft(tries=1)
    monkeypatch.setattr("sys.argv", ["muse.py", "request", str(repo / "muse" / "request.json")])
    with pytest.raises(SystemExit):
        muse.main()
    assert "redraw FAILED. panel 9 doesn't exist" in muse.STATUS.read_text()
