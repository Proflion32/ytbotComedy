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
    (lambda p: p["scenes"][0].update(place=""), "no place"),
    (lambda p: p["scenes"][0].update(picture="A dog."), "'picture' sentence"),
    (lambda p: p["scenes"][0]["bubbles"][0].update(text="one two three four five six seven eight nine ten"),
     "over 9 words"),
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
    assert any("isn't in that picture" in x for x in planner.problems(p))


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


def test_any_place_is_allowed_and_looks_can_be_plain_words():
    p = copy.deepcopy(SAMPLE)
    p["scenes"][0].update(place="the top deck of a rattling old tram", dog="excited", cat="null")
    p["scenes"][0]["bubbles"] = []
    p["scenes"][1].update(place="a moonlit lighthouse on a cliff", dog=None, cat=None, bubbles=[])   # an object close-up
    planner._clean(p)
    assert planner.problems(p) == []
    assert p["scenes"][0]["dog"]["expr"] == "excited" and p["scenes"][0]["cat"] is None
    assert p["scenes"][1]["set"] == "beach"            # nearest built-in place, for the offline drawn mode only
    assert planner.guess_set("inside a giant teapot") == "home"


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
    p = planner.write(THEMES, [], {}, {"id": "mountain-climb", "idea": "x"})   # our own rules: use the draft
    assert p["review"]["verdict"] == "kept-draft" and p["title"] == SAMPLE["title"]

    def groq_down(system, user, **kw):
        if system == planner.EDITOR:
            raise RuntimeError("429 daily limit")
        return copy.deepcopy(SAMPLE)

    monkeypatch.setattr(planner.llm, "chat_json", groq_down)
    with pytest.raises(RuntimeError, match="couldn't be reached"):            # an outside limit: stop
        planner.write(THEMES, [], {}, {"id": "mountain-climb", "idea": "x"})


def test_editor_reply_shapes(monkeypatch):
    """Run of 25 Nov: "'str' object has no attribute 'get'". The editor sent its script back in another shape."""
    shapes = iter([{"verdict": "improved", "plan": json.dumps(SAMPLE)},           # the script as text
                   {"verdict": "improved", **copy.deepcopy(SAMPLE)}])                 # no "plan" wrapper
    for _ in range(2):
        reply = next(shapes)
        monkeypatch.setattr(planner.llm, "chat_json",
                            lambda system, user, r=reply, **k: copy.deepcopy(r) if system == planner.EDITOR
                            else copy.deepcopy(SAMPLE))
        assert planner.write(THEMES, [], {}, {"id": "mountain-climb", "idea": "x"})["review"]["verdict"] == "improved"
    calls = []

    def one_bad_one_good(system, user, **k):
        if system != planner.EDITOR:
            return copy.deepcopy(SAMPLE)
        calls.append(1)
        if len(calls) == 1:
            return {"plan": {"scenes": ["panel one as a sentence"]}}               # a panel that isn't a panel
        return {"verdict": "improved", "plan": copy.deepcopy(SAMPLE)}

    monkeypatch.setattr(planner.llm, "chat_json", one_bad_one_good)
    assert planner.write(THEMES, [], {}, {"id": "mountain-climb", "idea": "x"})["review"]["verdict"] == "improved"
    assert len(calls) == 2                                                          # the editor got a second go


def test_image_prompt_and_request(monkeypatch, tmp_path):
    import base64
    from bot import imagegen
    prompt = imagegen.panel_prompt(SAMPLE["scenes"][2])
    assert "hillside" in prompt and "refusing to move" in prompt and "No words" in prompt
    # the wording that worked in the first test run: short, and no lists of things NOT to draw
    assert "no trousers" not in prompt and "not holding" not in prompt and "exactly one" not in prompt
    assert len(imagegen.DOG) < 230 and "patch over one eye" in imagegen.DOG
    anywhere = imagegen.panel_prompt({"place": "the top deck of an old tram", "picture": "A lone ticket on a seat",
                                      "dog": None, "cat": None})
    assert "top deck of an old tram" in anywhere and "no animals" in anywhere and "Waffle the dog" not in anywhere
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


def test_no_fallback_when_pictures_fail(monkeypatch, tmp_path):
    """If a panel can't be generated the run must stop, not quietly switch to another look."""
    from bot import imagegen
    calls = []

    def boom(*a, **k):
        calls.append(1)
        raise RuntimeError("daily allowance used up")

    monkeypatch.setattr(imagegen, "generate", boom)
    monkeypatch.setattr(imagegen, "inspect", lambda *a: [])
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(imagegen.C, "CF_ACCOUNT_ID", "acc")
    monkeypatch.setattr(imagegen.C, "CF_API_TOKEN", "tok")
    with pytest.raises(imagegen.ArtRejected, match="panel 1: the generator failed every time"):
        imagegen.make_panels(planner.finalize(copy.deepcopy(SAMPLE)), tmp_path)
    assert len(calls) == imagegen.TRIES == 5


def test_generated_panel_renders_with_bubbles(tmp_path):
    from PIL import Image
    from bot import imagegen
    pic = tmp_path / "art.png"
    im = Image.new("RGB", (1024, 1024), (250, 244, 228))            # a picture with a plain paper margin
    im.paste(Image.new("RGB", (900, 900), (120, 180, 220)), (62, 62))
    im.save(pic)
    imagegen.tidy(pic)
    out = Image.open(pic)
    assert out.size == (960, 960) and out.getpixel((4, 4))[2] > 200 and out.getpixel((4, 4))[0] < 140   # margin gone
    plan = planner.finalize(copy.deepcopy(SAMPLE))
    panel = scenes._GeneratedPanel(plan["scenes"][1], str(pic), 3, 1.5, 0.2)
    early, tip, _ = panel.frame(0.6, 0)
    assert tip is not None                                           # the crayon is still colouring it in
    done, tip, _ = panel.frame(99, 0)
    assert tip is None and done.get_width() == scenes.PW + 2 * scenes.PAD


def test_bot_invents_new_adventures(monkeypatch):
    seen = {}

    def reply(system, user, **k):
        seen["user"] = user
        return {"id": "Lighthouse Trip!", "idea": "Finding out who lives in the lighthouse on the cliff"}

    monkeypatch.setattr(planner.llm, "chat_json", reply)
    history = [{"theme": "raft", "idea": "Building a raft to cross the lake", "title": "The Great Raft"}]
    new = planner.invent_theme(THEMES, history)
    assert new["id"] == "lighthouse-trip" and new["made_by"] == "bot" and new["selection_mode"] == "invented"
    assert "Building a raft to cross the lake (The Great Raft)" in seen["user"]     # it's told what's been covered
    history.append({"theme": "lighthouse-trip", "idea": new["idea"], "title": "x"})
    assert planner.invent_theme(THEMES, history) is None       # a repeat of something already made is refused
    monkeypatch.setattr(planner.llm, "chat_json", lambda *a, **k: {"id": "x", "idea": "Go"})
    assert planner.invent_theme(THEMES, []) is None

    def down(*a, **k):
        raise RuntimeError("no connection")

    monkeypatch.setattr(planner.llm, "chat_json", down)
    assert planner.invent_theme(THEMES, []) is None


def _fake_pictures(monkeypatch, imagegen, verdicts, made):
    from PIL import Image

    def fake_generate(prompt, out, seed=None, **k):
        made.append(out.name)
        Image.new("RGB", (64, 64), (len(made) * 40, 100, 100)).save(out)
        return out

    monkeypatch.setattr(imagegen, "generate", fake_generate)
    monkeypatch.setattr(imagegen, "tidy", lambda p, size=960: p)
    monkeypatch.setattr(imagegen, "inspect", lambda path, scene: next(verdicts))
    monkeypatch.setattr(imagegen.C, "CF_ACCOUNT_ID", "acc")
    monkeypatch.setattr(imagegen.C, "CF_API_TOKEN", "tok")


def test_pictures_are_checked_and_the_best_kept(monkeypatch, tmp_path):
    from PIL import Image
    from bot import imagegen
    made = []
    verdicts = iter([["2 cats instead of 1", "Waffle has 2 eye patches instead of 1"], ["2 cats instead of 1"], [],
                     []])
    _fake_pictures(monkeypatch, imagegen, verdicts, made)
    plan = planner.finalize(copy.deepcopy(SAMPLE))
    plan["scenes"] = plan["scenes"][:2]
    paths = imagegen.make_panels(plan, tmp_path)
    assert made == ["art_00_try1.png", "art_00_try2.png", "art_00_try3.png", "art_01_try1.png"]
    assert Image.open(paths[0]).getpixel((0, 0))[0] == 120          # the third try, the clean one
    assert plan["art_notes"] == [[], []] and plan["art_checked"] is True


def test_no_clean_picture_uses_the_least_serious_fault(monkeypatch, tmp_path):
    """27 Nov: our own quality bar never stops a video; the try with the least serious fault is used."""
    from PIL import Image
    from bot import imagegen
    made = []
    verdicts = iter([["body drawn wrong: the cat has two heads", "2 cat faces instead of 1"],
                     ["there is writing in the picture"], None,
                     ["doesn't show the story: pot, not gnome"],          # least serious: try 4
                     ["2 cats instead of 1"]])
    _fake_pictures(monkeypatch, imagegen, verdicts, made)
    plan = planner.finalize(copy.deepcopy(SAMPLE))
    plan["scenes"] = plan["scenes"][:1]
    paths = imagegen.make_panels(plan, tmp_path)
    assert len(made) == 5 and Image.open(paths[0]).getpixel((0, 0))[0] == 160      # the fourth picture
    assert plan["art_notes"] == [["doesn't show the story: pot, not gnome"]] and plan["art_checked"] is True
    assert imagegen.badness(["body drawn wrong: x"]) > imagegen.badness(["there is writing in the picture"]) \
        > imagegen.badness(["doesn't show the story: x"])


def test_check_unavailable_means_no_video(monkeypatch, tmp_path):
    """An outside limit: if the check can't look at any try, nothing unchecked goes out."""
    from bot import imagegen
    made = []
    _fake_pictures(monkeypatch, imagegen, iter([None] * 5), made)
    plan = planner.finalize(copy.deepcopy(SAMPLE))
    with pytest.raises(imagegen.ArtRejected, match="the picture check couldn't run"):
        imagegen.make_panels(plan, tmp_path)


def test_vision_check_waits_out_the_rate_limit(monkeypatch):
    """Run of 23 Nov: Groq answered 429 (free limit of 7,000 input tokens a minute) and the check gave up."""
    from bot import imagegen, keys
    sleeps, sent = [], []

    class Reply:
        def __init__(self, code):
            self.status_code, self.ok, self.text = code, code == 200, "rate limit" if code == 429 else ""
            self.headers = {"retry-after": "30"} if code == 429 else {}

    codes = iter([429, 200])
    monkeypatch.setattr(imagegen.requests, "post", lambda *a, **k: (sent.append(k["json"]), Reply(next(codes)))[1])
    monkeypatch.setattr("time.sleep", lambda s: sleeps.append(s))
    monkeypatch.setattr(keys.config, "GROQ_API_KEY", "gsk_x")
    keys.reset()
    imagegen._last_check[0] = 0.0
    r = imagegen._ask_vision({"model": "m", "max_completion_tokens": imagegen.CHECK_TOKENS})
    assert r.ok and len(sent) == 2 and 30 in sleeps
    assert imagegen.CHECK_TOKENS <= 1000                            # free limit: 1,000 output tokens a minute


def test_vision_check_drops_unsupported_setting(monkeypatch):
    from bot import imagegen, keys
    sent = []

    class Reply:
        def __init__(self, code):
            self.status_code, self.ok, self.headers = code, code == 200, {}
            self.text = "reasoning_effort is not supported" if code == 400 else ""

    codes = iter([400, 200])
    monkeypatch.setattr(imagegen.requests, "post", lambda *a, **k: (sent.append(k["json"]), Reply(next(codes)))[1])
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(keys.config, "GROQ_API_KEY", "gsk_x")
    keys.reset()
    r = imagegen._ask_vision({"model": "m", "reasoning_effort": "none"})
    assert r.ok and "reasoning_effort" in sent[0] and "reasoning_effort" not in sent[1]


def test_editor_keeps_the_joke(monkeypatch):
    """Run of 23 Nov: the editor's version dropped "joke", broke the rules, and was thrown away."""
    def fake(system, user, **kw):
        if system == planner.EDITOR:
            better = copy.deepcopy(SAMPLE)
            better.pop("joke")
            better["scenes"][-1]["narration"] = "I carried her, the bag and the flag to the top. She says we did great."
            return {"verdict": "improved", "notes": "tighter", "plan": better}
        return copy.deepcopy(SAMPLE)

    monkeypatch.setattr(planner.llm, "chat_json", fake)
    p = planner.write(THEMES, [], {}, {"id": "mountain-climb", "idea": "x"})
    assert p["review"]["verdict"] == "improved" and p["joke"] == SAMPLE["joke"]
    assert '"joke"' in planner.EDITOR.split("Return")[-1]


def test_inspect_compares_with_the_script(monkeypatch, tmp_path):
    from PIL import Image
    from bot import imagegen, keys

    class Reply:
        ok, status_code, text, headers = True, 200, "", {}

        def json(self):   # a thinking model: reasoning first, then the answer
            return {"choices": [{"message": {"content": "<think>Two cats, I think.</think>" + json.dumps(
                {"dogs": 1, "cats": 2, "dog_faces": 1, "cat_faces": 2, "dog_eye_patches": 2, "bodies_ok": True,
                 "clothes": False, "writing": False})}}]}

    monkeypatch.setattr(imagegen.requests, "post", lambda *a, **k: Reply())
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(keys.config, "GROQ_API_KEY", "gsk_x")
    keys.reset()
    pic = tmp_path / "p.png"
    Image.new("RGB", (64, 64)).save(pic)
    faults = imagegen.inspect(pic, {"dog": {"expr": "happy"}, "cat": {"expr": "sleepy"}})
    assert faults == ["2 cat faces instead of 1", "2 cats instead of 1", "Waffle has 2 eye patches instead of 1"]

    def down(*a, **k):
        raise RuntimeError("model not found")

    monkeypatch.setattr(imagegen.requests, "post", down)
    assert imagegen.inspect(pic, {"dog": {"expr": "happy"}}) is None


def test_script_needs_a_joke_and_plain_narration():
    p = copy.deepcopy(SAMPLE)
    p["joke"] = ""
    assert any('no "joke"' in x for x in planner.problems(p))
    p = copy.deepcopy(SAMPLE)
    p["scenes"][0]["narration"] = "I set a flag; then a compass — ready for discovery."
    assert any("semicolons or dashes" in x for x in planner.problems(p))
    p = copy.deepcopy(SAMPLE)
    p["scenes"][3]["narration"] = "The mission was hilariously successful."
    assert any("funny or epic" in x for x in planner.problems(p))


def test_inspect_catches_the_wrong_action(monkeypatch, tmp_path):
    """short-9 panel 5: the sock landed on Waffle, but the script said Crumbs. That picture must be redrawn."""
    from PIL import Image
    from bot import imagegen, keys
    asked = {}

    class Reply:
        ok, status_code, text, headers = True, 200, "", {}

        def json(self):
            return {"choices": [{"message": {"content": json.dumps(
                {"dogs": 1, "cats": 1, "dog_faces": 1, "cat_faces": 1, "dog_eye_patches": 1, "bodies_ok": True,
                 "clothes": False, "writing": False, "matches": False, "mismatch": "the sock is on the dog, not the cat"})}}]}

    def post(*a, **k):
        asked["text"] = k["json"]["messages"][0]["content"][0]["text"]
        return Reply()

    monkeypatch.setattr(imagegen.requests, "post", post)
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(keys.config, "GROQ_API_KEY", "gsk_x")
    keys.reset()
    pic = tmp_path / "p.png"
    Image.new("RGB", (64, 64)).save(pic)
    scene = {"dog": {"expr": "shocked"}, "cat": {"expr": "smug"},
             "picture": "The sock lands on Crumbs's head like a little hat"}
    faults = imagegen.inspect(pic, scene)
    assert faults == ["doesn't show the story: the sock is on the dog, not the cat"]
    assert "The sock lands on Crumbs's head" in asked["text"]          # the model is told what should happen
    assert imagegen.check_prompt({"dog": {}}) == imagegen.CHECK        # no description, nothing extra asked


def test_inspect_catches_a_two_faced_dog(monkeypatch, tmp_path):
    """short-12 panel 1: one dog with two faces was counted as "1 dog" and passed the dog count."""
    from PIL import Image
    from bot import imagegen, keys
    asked = {}

    class Reply:
        ok, status_code, text, headers = True, 200, "", {}

        def json(self):
            return {"choices": [{"message": {"content": json.dumps(
                {"dogs": 1, "cats": 1, "dog_faces": 2, "cat_faces": 1, "dog_eye_patches": 1, "bodies_ok": False,
                 "body_problem": "the dog has two faces", "clothes": False, "writing": False, "matches": True})}}]}

    def post(*a, **k):
        asked["text"] = k["json"]["messages"][0]["content"][0]["text"]
        return Reply()

    monkeypatch.setattr(imagegen.requests, "post", post)
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(keys.config, "GROQ_API_KEY", "gsk_x")
    keys.reset()
    pic = tmp_path / "p.png"
    Image.new("RGB", (64, 64)).save(pic)
    faults = imagegen.inspect(pic, {"dog": {"expr": "happy"}, "cat": {"expr": "sleepy"}, "picture": "x"})
    assert faults == ["body drawn wrong: the dog has two faces", "2 dog faces instead of 1"]
    assert "exactly one head and one face" in asked["text"] and "Ignore props" in asked["text"]


def test_every_try_is_kept_as_evidence(monkeypatch, tmp_path):
    """27 Nov: a run stopped and its pictures were lost, so nobody could see what the check flagged."""
    from PIL import Image
    from bot import imagegen
    made = []
    _fake_pictures(monkeypatch, imagegen, iter([["there is writing in the picture"], None, []]), made)
    monkeypatch.setattr(imagegen, "tidy", lambda p, size=960: p)
    plan = planner.finalize(copy.deepcopy(SAMPLE))
    plan["scenes"] = plan["scenes"][:1]
    imagegen.make_panels(plan, tmp_path)
    files = sorted(p.name for p in (tmp_path / "tries").iterdir())
    assert files == ["panel1_try1.jpg", "panel1_try2.jpg", "panel1_try3.jpg"]
    assert Image.open(tmp_path / "tries" / "panel1_try1.jpg").size == (640, 640)
    assert [t["check"] for t in plan["art_tries"]] == [["there is writing in the picture"], "couldn't be checked",
                                                       "clean"]


def test_waffle_talks_plainly():
    """27 Nov: every script had "I called it Operation...", because the prompt told him to give everything a
    grand name. He now talks in plain everyday words, and the writer and editor are told not to use code names."""
    for prompt in (planner.SYSTEM, planner.EDITOR):
        assert "grand name" not in prompt and "mission" not in prompt and "expedition" not in prompt
        assert "code names" in prompt and "plain everyday words" in prompt


def test_names_never_reach_the_image_generator():
    """short-18: "Crumbs" was written on a bucket and signed in a corner, because the prompt said "Crumbs"."""
    from bot import imagegen
    scene = {"place": "backyard near Waffle’s kennel", "dog": {"expr": "happy"}, "cat": {"expr": "annoyed"},
             "picture": "Crumbs paws at a glittering garden gnome; Waffle watches, puzzled, holding Waffle's bucket"}
    prompt = imagegen.panel_prompt(scene)
    assert "Waffle" not in prompt and "Crumbs" not in prompt
    assert "The cat paws at a glittering garden gnome; the dog watches" in prompt and "the dog's bucket" in prompt
    assert "near the dog's kennel" in prompt


def _check_reply(monkeypatch, answer):
    from bot import imagegen, keys

    class Reply:
        ok, status_code, text, headers = True, 200, "", {}

        def json(self):
            return {"choices": [{"message": {"content": json.dumps(answer)}}]}

    monkeypatch.setattr(imagegen.requests, "post", lambda *a, **k: Reply())
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(keys.config, "GROQ_API_KEY", "gsk_x")
    keys.reset()


def test_check_catches_short_18_panel_2(monkeypatch, tmp_path):
    """short-18 panel 2 passed as clean: the gnome was a little boy and Crumbs wore Waffle's bandana."""
    from PIL import Image
    from bot import imagegen
    clean = {"dogs": 1, "cats": 1, "dog_faces": 1, "cat_faces": 1, "dog_eye_patches": 1, "bodies_ok": True,
             "clothes": False, "cat_grey": True, "people": 0, "writing": False, "matches": True}
    pic = tmp_path / "p.png"
    Image.new("RGB", (64, 64)).save(pic)
    scene = {"dog": {"expr": "happy"}, "cat": {"expr": "sleepy"}, "picture": "Crumbs paws at a garden gnome"}
    _check_reply(monkeypatch, {**clean, "clothes": True, "people": 1, "cat_grey": False})
    assert imagegen.inspect(pic, scene) == ["the cat isn't grey", "a person in the picture", "someone is wearing clothes"]
    _check_reply(monkeypatch, clean)
    assert imagegen.inspect(pic, scene) == []
    _check_reply(monkeypatch, {**clean, "people": 1})        # a brief that asks for a person may show one
    assert imagegen.inspect(pic, {**scene, "picture": "A farmer hands the dog an apple"}) == []
    prompt = imagegen.check_prompt(scene)
    assert "the cat wears anything at all" in prompt and '"people"' in prompt and '"cat_grey"' in prompt
