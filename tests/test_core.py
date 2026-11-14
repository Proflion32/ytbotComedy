import copy
import json
import random
from pathlib import Path

import pytest

from bot import art, assemble, keys, planner, scenes, tts

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = json.loads((ROOT / "sample_plan.json").read_text())
THEMES = json.loads((ROOT / "data" / "themes.json").read_text())["themes"]


def test_sample_plan_is_clean():
    assert planner.problems(planner._clean(copy.deepcopy(SAMPLE))) == []


def test_finalize_adds_metadata():
    p = planner.finalize(copy.deepcopy(SAMPLE))
    assert p["main_set"] == "mountain"
    assert "#shorts" in p["description"] and planner.C.CHANNEL_LINE in p["description"]
    assert "cat and dog" in p["tags"] and p["header"] == SAMPLE["title"]


@pytest.mark.parametrize("change, expected", [
    (lambda p: p.update(title=""), "no title"),
    (lambda p: p.update(scenes=p["scenes"][:3]), "panels"),
    (lambda p: p["scenes"][0].update(narration=""), "no narration"),
    (lambda p: p["scenes"][0].update(set="castle"), "isn't one of"),
    (lambda p: p["scenes"][0]["bubbles"][0].update(text="one two three four five six seven eight nine ten"),
     "over 9 words"),
    (lambda p: p["scenes"][0].update(dog=None, cat=None), "nobody"),
    (lambda p: p["scenes"][1].update(narration="Crumb is so stupid about snacks."), "too harsh"),
    (lambda p: [s.update(cat=None, bubbles=[]) for s in p["scenes"]], "cat never appears"),
])
def test_problems_catch_mistakes(change, expected):
    p = copy.deepcopy(SAMPLE)
    change(p)
    assert any(expected in x for x in planner.problems(p))


def test_bubble_from_someone_not_drawn():
    p = copy.deepcopy(SAMPLE)
    p["scenes"][1]["cat"] = None
    assert any("isn't drawn" in x for x in planner.problems(p))


def test_clean_repairs_small_slips():
    p = copy.deepcopy(SAMPLE)
    s = p["scenes"][0]
    s["tone"] = "Serious"
    s["dog"].update(expr="confused", arms="juggling", pose="handstand", extra=["sweat", "fireworks", "heart", "zzz"])
    s["narration"] = "Today we climb. [laughs] [exasperated sigh] The hill."
    planner._clean(p)
    assert s["tone"] == "deadpan"
    assert (s["dog"]["expr"], s["dog"]["arms"], s["dog"]["pose"]) == ("neutral", "down", "stand")
    assert s["dog"]["extra"] == ["sweat", "heart"]
    assert s["narration"] == "Today we climb. [exasperated sigh] The hill."


def test_map_panel_has_labels_and_no_cast():
    p = copy.deepcopy(SAMPLE)
    p["scenes"][0].update(set="map", labels=["Home", "Scary pond", "Treasure", "Extra"])
    planner._clean(p)
    s = p["scenes"][0]
    assert s["dog"] is None and s["cat"] is None and s["labels"] == ["Home", "Scary pond", "Treasure"]
    assert planner.problems(p) == []
    s["labels"] = ["A very long label indeed"]
    assert any("map label" in x for x in planner.problems(p))


def test_nobody_flops_in_the_boat():
    p = copy.deepcopy(SAMPLE)
    p["scenes"][2]["set"] = "lake"
    planner._clean(p)
    assert p["scenes"][2]["cat"]["pose"] == "stand"


def test_one_sound_only():
    p = copy.deepcopy(SAMPLE)
    p["scenes"][0]["narration"] += " [giggling]"
    assert any("more than one [sound]" in x for x in planner.problems(p))


def test_prompts_carry_the_characters():
    for prompt in (planner.SYSTEM, planner.EDITOR):
        assert planner.C.DOG_NAME in prompt and planner.C.CAT_NAME in prompt
        assert "chaos" in prompt and "Adventurous" in prompt


def test_theme_rotation_prefers_unused():
    history = [{"theme": t["id"], "title": "x"} for t in THEMES[:-3]]
    picks = {planner.choose_theme(THEMES, history, {}, random.Random(i))["id"] for i in range(40)}
    third = len(THEMES) // 3
    allowed = {t["id"] for t in THEMES[-3:]} | {t["id"] for t in THEMES[:third - 3]}   # unused, then oldest
    assert picks <= allowed and len(picks) >= 3


def test_theme_ids_unique():
    ids = [t["id"] for t in THEMES]
    assert len(ids) == len(set(ids))


def test_sound_tags():
    assert tts.keep_sounds("Fine. [exasperated sigh] Sure. [laughs]") == "Fine. [exasperated sigh] Sure."
    assert tts.strip_tags("Fine. [exasperated sigh] Sure.") == "Fine. Sure."


def test_captions_use_handwriting(tmp_path):
    words = [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.3} for i, w in enumerate("I ask her if".split())]
    out = tmp_path / "c.ass"
    assemble.write_captions(words, out)
    text = out.read_text()
    assert "Patrick Hand" in text and "IF" not in text   # mixed case, not shouted


def test_keys_never_printed(capsys, monkeypatch):
    monkeypatch.setattr(keys.config, "GROQ_API_KEY", "gsk_secret_one")
    monkeypatch.setattr(keys.config, "GROQ_API_KEY_2", "gsk_secret_two")
    keys.reset()
    keys.give_up("llm", "gsk_secret_one", "test")
    assert "gsk_secret" not in capsys.readouterr().out
    keys.reset()


def test_every_place_pose_and_expression_draws():
    """Every drawing option builds without errors and stays inside (or just around) the panel."""
    arms, exprs = list(art.ARMS), list(art.EXPRESSIONS)
    n = 0
    for k, kind in enumerate(art.SETS):
        for j in range(max(len(arms), len(exprs))):
            scene = {"set": kind,
                     "dog": {"expr": exprs[j % len(exprs)], "arms": arms[j % len(arms)],
                             "extra": [art.EXTRAS[j % len(art.EXTRAS)]], "pose": "flop" if j % 5 == 4 else "stand"},
                     "cat": {"expr": exprs[(j + 4) % len(exprs)], "arms": arms[(j + 5) % len(arms)],
                             "pose": "flop" if j % 5 == 2 else "stand", "look": art.LOOKS[j % 3]},
                     "bubbles": [{"who": "cat", "text": "Are you even listening to me right now?"},
                                 {"who": "dog", "text": "Yes.", "kind": "thought"}],
                     "labels": ["Home", "Scary pond", "Treasure"]}
            d = scenes.build_panel(planner._clean({"scenes": [scene]})["scenes"][0], k * 100 + j).finish(1.0)
            n += 1
            for op in d.ops:
                if op.kind == "shape":
                    assert op.pts[:, 0].min() > -80 and op.pts[:, 0].max() < art.PW + 80, (kind, scene)
                    assert op.pts[:, 1].min() > -80 and op.pts[:, 1].max() < art.PH + 80, (kind, scene)
    assert n > 100


def test_one_character_alone_is_centred():
    d = scenes.build_panel({"set": "forest", "cat": {"expr": "happy"}}, 1)
    assert d.ops   # builds


def test_write_uses_editor_and_falls_back(monkeypatch):
    def fake(system, user, **kw):
        if system == planner.EDITOR:
            better = copy.deepcopy(SAMPLE)
            better["scenes"][-1]["narration"] = "I carried her, the bag and the flag to the top. She says we did great."
            return {"verdict": "improved", "notes": "tighter ending", "plan": better}
        return copy.deepcopy(SAMPLE)

    monkeypatch.setattr(planner.llm, "chat_json", fake)
    p = planner.write(THEMES, [], {}, {"id": "mountain-climb", "idea": "x"})
    assert p["review"]["verdict"] == "improved" and p["theme"] == "mountain-climb"
    assert p["scenes"][-1]["narration"].startswith("I carried her")

    def broken_editor(system, user, **kw):
        if system == planner.EDITOR:
            return {"plan": {"title": "oops", "scenes": []}}
        return copy.deepcopy(SAMPLE)

    monkeypatch.setattr(planner.llm, "chat_json", broken_editor)
    p = planner.write(THEMES, [], {}, {"id": "mountain-climb", "idea": "x"})
    assert p["review"]["verdict"] == "kept-draft" and p["title"] == SAMPLE["title"]


def test_image_prompt_and_request(monkeypatch, tmp_path):
    import base64
    from bot import imagegen
    prompt = imagegen.panel_prompt(SAMPLE["scenes"][2])
    assert "mountain" in prompt and "lying flat" in prompt and "No words" in prompt
    assert "No characters" in imagegen.panel_prompt({"set": "map"})
    sent = {}

    class Reply:
        ok, status_code, headers, text = True, 200, {"content-type": "application/json"}, ""

        def json(self):
            return {"success": True, "result": {"image": base64.b64encode(b"PNGDATA").decode()}}

    def post(url, headers, files, timeout):
        sent.update(url=url, files=files, auth=headers["Authorization"])
        return Reply()

    monkeypatch.setattr(imagegen.requests, "post", post)
    monkeypatch.setattr(imagegen.C, "CF_ACCOUNT_ID", "acc")
    monkeypatch.setattr(imagegen.C, "CF_API_TOKEN", "tok")
    out = imagegen.generate(prompt, tmp_path / "p.png", seed=7)
    assert out.read_bytes() == b"PNGDATA"
    assert sent["url"].endswith("/accounts/acc/ai/run/@cf/black-forest-labs/flux-2-klein-4b")
    assert {"prompt", "width", "height", "seed", "input_image_0", "input_image_1", "input_image_2"} <= set(sent["files"])
    assert "steps" not in sent["files"]


def test_reference_pictures_fit_the_limit():
    from PIL import Image
    from bot import imagegen
    for name in imagegen.REFERENCES:
        w, h = Image.open(ROOT / "assets" / "reference" / name).size
        assert w < 512 and h < 512   # Cloudflare: reference pictures must be smaller than 512x512
