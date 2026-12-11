"""The Copilot Studio lens: convert an agent.py, then load or remove it, asking first."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "agents" / "@aibast-agents-library" / "templates"
SAMPLE = ROOT / "agents" / "@aibast-agents-library" / "b2b_sales_stacks" / "deal_progression_stack" / "revenue_forecast_agent.py"


def _lens():
    sys.path.insert(0, str(TEMPLATES))
    spec = importlib.util.spec_from_file_location("copilot_studio_lens_agent", TEMPLATES / "copilot_studio_lens_agent.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fake_pac(mod, monkeypatch, calls, listing=""):
    def pac(*args, timeout=900):
        calls.append(args)
        if args[:2] == ("org", "who"):
            return True, "Friendly Name: Test Env\nOrg URL: https://example.crm.dynamics.com/"
        return True, "done"
    monkeypatch.setattr(mod, "_pac", pac)
    monkeypatch.setattr(mod, "_pac_all", lambda *a: (True, listing))


def test_convert_writes_one_package(tmp_path):
    mod = _lens()
    out = json.loads(mod.CopilotStudioLensAgent().perform(agent_file=str(SAMPLE), out_dir=str(tmp_path), package_name="Lens Test"))
    assert out["status"] == "ok" and out["data"] == "sample"
    assert Path(out["package"]).is_file()
    assert "action=load" in out["next"]


def test_load_and_undo_ask_first(tmp_path, monkeypatch):
    mod = _lens(); calls = []
    _fake_pac(mod, monkeypatch, calls)
    pkg = tmp_path / "x.zip"; pkg.write_bytes(b"zip")
    agent = mod.CopilotStudioLensAgent()
    assert json.loads(agent.perform(action="load", package=str(pkg)))["status"] == "needs-yes"
    assert json.loads(agent.perform(action="undo", package_name="Lens Test"))["status"] == "needs-yes"
    assert not [c for c in calls if c[0] == "solution"]


def test_load_imports_and_publishes(tmp_path, monkeypatch):
    mod = _lens(); calls = []
    _fake_pac(mod, monkeypatch, calls)
    pkg = tmp_path / "x.zip"; pkg.write_bytes(b"zip")
    out = json.loads(mod.CopilotStudioLensAgent().perform(action="load", package=str(pkg), confirm=True))
    assert out["status"] == "ok" and out["environment"] == "Test Env"
    assert ("solution", "import", "--path", str(pkg), "--publish-changes") in calls


def test_undo_removes_the_solution_and_the_agent(monkeypatch):
    mod = _lens(); calls = []
    bot = "d1b09982-4349-4333-99b0-31eb2ad717a6"
    _fake_pac(mod, monkeypatch, calls, listing=f"Name   Copilot ID\nLens Test   {bot} Published\n")
    out = json.loads(mod.CopilotStudioLensAgent().perform(action="undo", package_name="Lens Test", confirm=True))
    assert out["status"] == "ok" and out["agent_removed"] is True
    assert ("solution", "delete", "--solution-name", "aibast_LensTest") in calls
    assert ("copilot", "delete", "--bot", bot, "--confirm") in calls


def test_output_hides_the_sign_in_name(monkeypatch):
    mod = _lens()
    class R: returncode = 0; stdout = "Connected as someone@example.com\nok"; stderr = ""
    monkeypatch.setattr(mod.shutil, "which", lambda n: "/x/pac")
    monkeypatch.setattr(mod.subprocess, "run", lambda *a, **k: R())
    assert "@" not in mod._pac("org", "who")[1]


FREE = """
try:
    from agents.basic_agent import BasicAgent
except ImportError:
    from basic_agent import BasicAgent
EXTRA
class AddAgent(BasicAgent):
    def __init__(self):
        self.name = "Add"
        self.metadata = {"name": "Add", "description": "Adds.", "parameters": {"type": "object", "properties": {"a": {"type": "number"}}, "required": ["a"]}}
        super().__init__(self.name, self.metadata)
    def perform(self, **kw):
        return "Result %s" % (kw["a"] + 1)
"""


def test_free_input_agent_carries_code_that_really_runs(tmp_path):
    import re, subprocess, zipfile
    mod = _lens(); src = tmp_path / "add_agent.py"; src.write_text(FREE.replace("EXTRA", ""))
    out = json.loads(mod.CopilotStudioLensAgent().perform(agent_file=str(src), out_dir=str(tmp_path / "o"), package_name="Add Test"))
    assert out["status"] == "ok" and out["shape"] == "own-code"
    z = zipfile.ZipFile(out["package"])
    assert not [n for n in z.namelist() if n.startswith("Workflows/")]
    data = z.read(next(n for n in z.namelist() if n.endswith("/data"))).decode()
    text = "\n".join(l[2:] for l in data.split("content: |\n")[1].split("\n"))
    for name, code in re.findall(r"## (agent_code.py|run.py)\n```python\n(.*?)```", text, re.S):
        (tmp_path / name).write_text(code)
    (tmp_path / "args.json").write_text('{"a": 41}')
    assert subprocess.run([sys.executable, "run.py"], cwd=tmp_path, capture_output=True, text=True).stdout.strip() == "Result 42"


def test_agent_that_needs_this_computer_is_refused(tmp_path):
    mod = _lens(); src = tmp_path / "bad_agent.py"; src.write_text(FREE.replace("EXTRA", "import subprocess"))
    out = json.loads(mod.CopilotStudioLensAgent().perform(agent_file=str(src), out_dir=str(tmp_path / "o"), package_name="Bad"))
    assert out["status"] == "needs-authoring" and "subprocess" in out["note"]


def test_library_agent_with_extra_inputs_runs_its_own_code(tmp_path):
    """Saved answers would ignore account_name; the code itself must run (sys and os proven in the Copilot Studio sandbox, 3 of 3)."""
    mod = _lens()
    src = ROOT / "agents" / "@aibast-agents-library" / "b2b_sales_stacks" / "account_intelligence_stack" / "account_intelligence_agent.py"
    out = json.loads(mod.CopilotStudioLensAgent().perform(agent_file=str(src), out_dir=str(tmp_path / "o"), package_name="Acct"))
    assert out["status"] == "ok" and out["shape"] == "own-code"
