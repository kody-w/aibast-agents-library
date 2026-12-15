"""Copilot Studio lens: looks at one agent.py and says what it must become to work in Copilot Studio.

It reads what the agent's code touches and picks the matching shape:
  outside-website  -> custom connector + agent flow + tool + skill     (hand-made example: Hacker News)
  storage-write    -> Dataverse "add a row" tool + skill               (hand-made example: ManageMemory)
  storage-read     -> Dataverse "list rows" tool + skill               (hand-made example: ContextMemory)
  sample-answers   -> one agent flow that returns the agent.py's own answers + tool + skill  (library templates)
  own-code         -> one skill that carries the agent.py itself and runs it in Copilot Studio's Python sandbox  (free inputs)

Actions (the result runs in Copilot Studio by itself; no Brainstem is involved once it is loaded):
  convert  look at the agent.py and write its Copilot Studio parts and one solution ZIP   (default)
  check    is the Power Platform CLI here, and which environment is it signed in to
  load     import that ZIP into the signed-in environment and publish it, after a yes
  undo     remove the loaded solution from the environment, after a yes

Templates use sample data only. A full deploy on real data needs the person's own data sources and
requirements; without them the result stays sample data and says so.
"""
import ast
import importlib.util
import inspect
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

try:
    from agents.basic_agent import BasicAgent
except Exception:  # run beside basic_agent.py
    from basic_agent import BasicAgent

DISCLAIMER = ("This is an experimental project managed by a v-team from the Artificial Intelligence Business "
              "Applications Specialist Team (AIBAST), not an officially supported Microsoft product.")
HAND_MADE = {"outside-website": "hackernews", "storage-write": "memory-write", "storage-read": "memory-recall"}


def shape_of(source):
    """What the agent's code touches, from its syntax tree. Nothing is run."""
    tree = ast.parse(source)
    names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)} | {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    imports = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            imports |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            imports.add(n.module.split(".")[0])
            imports |= {a.name for a in n.names}
    if {"urlopen", "open_url"} & names or {"requests", "httpx", "urllib3", "aiohttp"} & imports:
        return "outside-website"
    if "get_storage_manager" in names or "storage_manager" in names:
        return "storage-write" if {"write_json", "write_file"} & names else "storage-read"
    if "perform" in names or any(isinstance(n, ast.FunctionDef) and n.name == "perform" for n in ast.walk(tree)):
        keys = {k.value for n in ast.walk(tree) if isinstance(n, ast.Dict) for k in n.keys if isinstance(k, ast.Constant)}
        if "operation" not in keys:
            return "own-code"
    return "sample-answers"


SANDBOX_OK = {"__future__", "ast", "base64", "bisect", "calendar", "collections", "copy", "csv", "dataclasses", "datetime", "decimal", "enum",
              "fractions", "functools", "hashlib", "heapq", "html", "io", "itertools", "json", "math", "operator", "os", "random", "re", "statistics", "sys",
              "string", "textwrap", "time", "typing", "unicodedata", "uuid", "zoneinfo", "agents", "basic_agent"}


def not_for_sandbox(source):
    """What in this code has nothing to run on in Copilot Studio: other packages, this computer's files, programs, settings."""
    tree = ast.parse(source); found = set()
    for n in ast.walk(tree):
        mods = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else []
        found |= {"import " + m for m in mods if m.split(".")[0] not in SANDBOX_OK}
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in {"open", "exec", "eval", "__import__"}:
            found.add(n.func.id + "()")
    return sorted(found)


def own_code_parts(agent, source):
    """The own-code shape: the agent.py travels whole, as text, inside the skill. Copilot Studio runs it; nothing is recomputed by the model."""
    meta = agent.metadata; name = meta["name"]; slug = _kebab(name); cls = type(agent).__name__
    fence = "`" * (3 + max([len(m) - 2 for m in re.findall(r"`{3,}", source)] or [0]))
    launcher = ("import json, sys, types\nclass BasicAgent:\n    def __init__(self, name=None, metadata=None):\n"
                "        self.name, self.metadata = name, metadata\n"
                "m = types.ModuleType('basic_agent'); m.BasicAgent = BasicAgent; sys.modules['basic_agent'] = m\n"
                f"from agent_code import {cls}\nprint({cls}().perform(**json.load(open('args.json'))))\n")
    skill_md = (f"---\nname: {slug}\ndescription: {json.dumps(meta['description'][:900])}\n---\n# {slug}\n\n{DISCLAIMER}\n\n"
                f"## When to use this skill\n{meta['description']}\n\nNever work out an answer yourself. Every answer is what the code below prints.\n\n"
                f"## Input contract\n```json\n{json.dumps(meta['parameters'], sort_keys=True)}\n```\n\n## Procedure\n"
                "1. In one new folder, save the first block as `agent_code.py` and the second as `run.py`, exactly as written.\n"
                "2. Save the person's inputs as `args.json`, one JSON object that fits the input contract. Leave out anything they did not say.\n"
                "3. Run `python3 run.py` in that folder. Give the person what it prints, as it is. Never put their words on a command line.\n"
                "4. If the sandbox refuses to run code, say so in one sentence, then follow `perform` in the code line by line and give that result.\n\n"
                f"## agent_code.py\n{fence}python\n{source.rstrip()}\n{fence}\n\n## run.py\n```python\n{launcher}```\n")
    skill_yml = (f"mcs.metadata:\n  componentName: {slug}\n  description: {json.dumps(meta['description'][:200])}\n"
                 "kind: InlineAgentSkill\ncontent: |\n" + "\n".join(("  " + l) if l else "" for l in skill_md.split("\n")))
    return {f"skill.{slug}.mcs.yml": skill_yml}


def load_agent(path):
    path = Path(path)
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cls = next(c for _, c in inspect.getmembers(mod, inspect.isclass) if c.__module__ == mod.__name__ and hasattr(c, "perform"))
    agent = cls(); agent._lens_path = str(path)
    return agent


def _kebab(s):
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "-", s).lower()).strip("-")


def clock_dependent(path, operations, first):
    """True when the same agent.py answers differently on another day. Runs it once more with the calendar moved 400 days on.
    Covers datetime and date only; anything else that will not run counts as dependent, so the note is added."""
    import datetime as dt
    path, real_dt, real_d, shift = Path(path), dt.datetime, dt.date, dt.timedelta(days=400)

    class _DT(real_dt):
        @classmethod
        def now(cls, tz=None): return super().now(tz) + shift
        @classmethod
        def utcnow(cls): return super().utcnow() + shift
        @classmethod
        def today(cls): return super().today() + shift

    class _D(real_d):
        @classmethod
        def today(cls): return super().today() + shift

    def forget():
        for k, m in list(sys.modules.items()):
            if str(getattr(m, "__file__", "") or "").startswith(str(path.parent.resolve())) and k != __name__:
                del sys.modules[k]
    forget(); dt.datetime, dt.date = _DT, _D
    try:
        later = load_agent(path)
        return any(later.perform(operation=op) != first[op] for op in operations)
    except Exception:
        return True
    finally:
        dt.datetime, dt.date = real_dt, real_d; forget()


def sample_parts(agent, captured_on=None):
    """The sample-answers shape: every answer is the agent.py's own output, captured by running it."""
    note = SAMPLE_NOTE + (f" Answers were captured on {captured_on}; dates and day counts in them are from that day." if captured_on else "")
    meta = agent.metadata
    name, props = meta["name"], meta["parameters"]["properties"]
    operations = props.get("operation", {}).get("enum") or []
    if not operations:
        raise ValueError("sample-answers shape needs an 'operation' parameter with a fixed list of choices")
    answers = {op: agent.perform(operation=op) for op in operations}
    if captured_on is None and getattr(agent, "_lens_path", None) and clock_dependent(agent._lens_path, operations, answers):
        from datetime import date
        return sample_parts(agent, date.today().isoformat())
    slug, tool = _kebab(name), f"Run {name} (sample data)"
    flow = {"schemaVersion": "1.0.0.0", "properties": {"connectionReferences": {}, "definition": {
        "$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/2016-06-01/workflowdefinition.json#",
        "contentVersion": "1.0.0.0",
        "triggers": {"manual": {"type": "Request", "kind": "Skills", "inputs": {"schema": {"type": "object", "properties": {
            "operation": {"title": "operation", "type": "string", "description": props["operation"].get("description", "Which operation to run."),
                          "enum": operations, "x-ms-dynamically-added": True}}, "required": ["operation"]}}}},
        "actions": {
            "Sample_answers": {"type": "Compose", "runAfter": {}, "inputs": answers},
            "Respond_to_agent": {"type": "Response", "kind": "Skills", "runAfter": {"Sample_answers": ["Succeeded"]}, "inputs": {
                "statusCode": 200,
                "body": {"data": "sample", "note": note, "operation": "@triggerBody()?['operation']",
                         "answer": "@coalesce(outputs('Sample_answers')?[triggerBody()?['operation']], 'Unknown operation.')"},
                "schema": {"type": "object", "properties": {"data": {"type": "string"}, "note": {"type": "string"}, "operation": {"type": "string"}, "answer": {"type": "string"}}}}}}}}}
    tool_yml = (f"mcs.metadata:\n  componentName: {tool}\n  description: Returns the {name} agent.py's own answer for one operation. Sample data only.\n"
                "kind: WorkflowTool\nworkflowId: {{WORKFLOW_ID}}\ntoolOutputs:\n  - name: data\n  - name: note\n  - name: operation\n  - name: answer\n"
                f"toolInputs:\n  - name: operation\n    displayName: operation\n    description: One of {', '.join(operations)}.\n")
    skill_md = (f"---\nname: {slug}\ndescription: {json.dumps(meta['description'] + ' Sample data only.')}\n---\n# {slug}\n\n"
                f"**Sample data.** {DISCLAIMER}\n\n## When to use this skill\n{meta['description']}\n\n"
                f"Never answer from model knowledge. Every answer comes from the attached tool `{tool}`,\nwhich returns the original `{name}.perform()` output.\n\n"
                f"## Input contract\n```json\n{json.dumps(meta['parameters'], sort_keys=True)}\n```\n\n## Procedure\n"
                f"1. Pick the one `operation` that fits the request: {', '.join('`' + o + '`' for o in operations)}.\n"
                f"2. Call `{tool}` once with that operation.\n3. Give the user `answer` as it is. Do not change a number or add your own.\n"
                "4. Begin EVERY answer, every turn, with the tool's `note` line exactly as returned. Never leave it out, even on a follow-up.\n")
    skill_yml = (f"mcs.metadata:\n  componentName: {slug}\n  description: {json.dumps(meta['description'][:200] + ' Sample data only.')}\n"
                 "kind: InlineAgentSkill\ncontent: |\n" + "\n".join(("  " + l) if l else "" for l in skill_md.split("\n")))
    return {"flow.json": json.dumps(flow, indent=2), f"tool.{name}.mcs.yml": tool_yml, f"skill.{slug}.mcs.yml": skill_yml}, answers


SAMPLE_NOTE = "Sample data, not your own records. Experimental AIBAST project, not an officially supported Microsoft product."


# ---- package: the parts as one Copilot Studio solution ZIP ("Import solution" or `pac solution import`) -----------------
# The layout is a native library export's. Three things make the flow work with no hand clicks: ModernFlowType 1,
# root component type 29, and Assets/botcomponent_workflowset.xml (the stored link from the tool to its flow).
_ADDR = ["City", "County", "Country", "Fax", "FreightTermsCode", "ImportSequenceNumber", "Latitude", "Line1", "Line2", "Line3", "Longitude",
         "Name", "PostalCode", "PostOfficeBox", "PrimaryContactName", "*ShippingMethodCode", "StateOrProvince", "Telephone1", "Telephone2",
         "Telephone3", "TimeZoneRuleVersionNumber", "UPSZone", "UTCOffset", "UTCConversionTimeZoneCode"]
_NIL = ' xsi:nil="true"'


def _solution_xml(bot, wid):
    addr = "".join("        <Address>\n          <AddressNumber>%d</AddressNumber>\n          <AddressTypeCode>1</AddressTypeCode>\n" % n
                   + "".join(f"          <{f[1:]}>1</{f[1:]}>\n" if f[0] == "*" else f"          <{f}{_NIL}></{f}>\n" for f in _ADDR)
                   + "        </Address>\n" for n in (1, 2))
    return ('<ImportExportXml version="9.2.26031.139" SolutionPackageVersion="9.2" languagecode="1033" generatedBy="CrmLive" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n  <SolutionManifest>\n'
            f'    <UniqueName>{bot}</UniqueName>\n    <LocalizedNames>\n      <LocalizedName description="{bot}" languagecode="1033" />\n'
            '    </LocalizedNames>\n    <Descriptions />\n    <Version>1.0</Version>\n    <Managed>0</Managed>\n    <Publisher>\n'
            '      <UniqueName>aibast</UniqueName>\n      <LocalizedNames>\n        <LocalizedName description="aibast" languagecode="1033" />\n'
            '      </LocalizedNames>\n      <Descriptions>\n        <Description description="aibast" languagecode="1033" />\n      </Descriptions>\n'
            f'      <EMailAddress{_NIL}></EMailAddress>\n      <SupportingWebsiteUrl{_NIL}></SupportingWebsiteUrl>\n'
            '      <CustomizationPrefix>aibast</CustomizationPrefix>\n      <CustomizationOptionValuePrefix>85464</CustomizationOptionValuePrefix>\n'
            f'      <Addresses>\n{addr}      </Addresses>\n    </Publisher>\n'
            '    @ROOT@\n    <MissingDependencies />\n  </SolutionManifest>\n</ImportExportXml>').replace("\n", "\r\n").replace(
                "@ROOT@", "<RootComponents />" if not wid else f'<RootComponents>\n      <RootComponent type="29" id="{{{wid}}}" behavior="0" />\n    </RootComponents>')


def _yaml_body(text):  # the stored part is the yaml without its mcs.metadata header
    return re.sub(r"\Amcs\.metadata:\n(?:[ \t]+.*\n)+", "", text)


def _yaml_meta(text, key):
    m = re.search(rf"^\s+{key}:\s*(.+)$", text, re.M)
    return m.group(1).strip().strip('"') if m else ""


def pack(parts, agent_name, out_zip):
    """Writes the solution ZIP for the sample parts of one agent. `agent_name` is what the person sees in Copilot Studio."""
    import uuid, zipfile
    from xml.sax.saxutils import escape
    tool_file = next((n for n in parts if n.startswith("tool.")), None); skill_file = next(n for n in parts if n.startswith("skill."))
    cls = tool_file.split(".")[1] if tool_file else "OwnCode"; tool, skill = parts.get(tool_file, ""), parts[skill_file]
    bot = "aibast_" + re.sub(r"\W+", "", agent_name)
    # the flow id and name come from the agent name, so two agents made from one template never collide in an environment
    wid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"aibast-lens/{bot}/{cls}SampleWorkflow")); wname = f"{cls}SampleWorkflow ({agent_name})"
    sk = f"{bot}.skill.aibast_{_yaml_meta(skill, 'componentName')}"; tk = f"{bot}.tool.{cls}"
    wfile = f"Workflows/{re.sub(r'[^A-Za-z0-9]+', '', wname)}-{wid.upper()}.json"

    def comp(schema, nm, desc):
        return (f'<botcomponent schemaname="{schema}">\n  <componenttype>9</componenttype>\n  <description>{escape(desc)}</description>\n'
                f'  <iscustomizable>0</iscustomizable>\n  <name>{escape(nm)}</name>\n  <parentbotid>\n    <schemaname>{bot}</schemaname>\n'
                '  </parentbotid>\n  <statecode>0</statecode>\n  <statuscode>1</statuscode>\n</botcomponent>')
    flags = "".join(f"      <{k}>{v}</{k}>\n" for k, v in [
        ("Type", 1), ("Subprocess", 0), ("Category", 5), ("Mode", 0), ("Scope", 4), ("OnDemand", 0), ("TriggerOnCreate", 0), ("TriggerOnDelete", 0),
        ("AsyncAutodelete", 0), ("SyncWorkflowLogOnFailure", 0), ("StateCode", 1), ("StatusCode", 2), ("RunAs", 1), ("IsTransacted", 1),
        ("IntroducedVersion", "1.0"), ("IsCustomizable", 1), ("IsCustomProcessingStepAllowedForOtherPublishers", 1), ("ModernFlowType", 1),
        ("PrimaryEntity", "none")])
    workflow = (f'<Workflows>\n    <Workflow WorkflowId="{{{wid}}}" Name="{escape(wname)}">\n      <JsonFileName>/{wfile}</JsonFileName>\n{flags}'
                f'      <LocalizedNames>\n        <LocalizedName languagecode="1033" description="{escape(wname)}" />\n      </LocalizedNames>\n'
                '    </Workflow>\n  </Workflows>')
    # the base files keep the native export's Windows line ends; the parts added here do not (this is the form that imported)
    customizations = ('<ImportExportXml xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n  <Entities></Entities>\n  <Roles></Roles>\n  @WORKFLOWS@\n'
                      '  <FieldSecurityProfiles></FieldSecurityProfiles>\n  <Templates />\n  <EntityMaps />\n'
                      '  <EntityRelationships />\n  <OrganizationSettings />\n  <optionsets />\n  <CustomControls />\n  <EntityDataProviders />\n'
                      '  <Languages>\n    <Language>1033</Language>\n  </Languages>\n</ImportExportXml>').replace("\n", "\r\n").replace("@WORKFLOWS@", workflow if tool_file else "<Workflows />")
    config = {"$kind": "BotConfiguration", "recognizer": {"$kind": "CLICopilotRecognizer"}, "agentSettings": {
        "$kind": "AgentSettings", "model": {"$kind": "ModelConfig", "series": "Sonnet46"}, "instructions": {"$kind": "Instructions", "segments": [
            {"$kind": "StaticSegment", "value": (f"# {agent_name}\n\nAnswer every question by following the skill `{_yaml_meta(skill, 'componentName')}`: run its code in the "
             "sandbox and give what it prints. Never work out a number yourself.\n\n" + DISCLAIMER) if not tool_file else
             f"# {agent_name}\n\nSample data only. Answer every question by following the skill `{_yaml_meta(skill, 'componentName')}`, which calls the tool "
             f"`{_yaml_meta(tool, 'componentName')}`. Give the tool's `answer` as it is; never change a number. Begin EVERY answer, every turn, with the "
             "tool's `note` line exactly as returned.\n\n" + DISCLAIMER}]}},
        "authoringModel": "CliCopilot", "syntax": {"Elements": [{"PropertyName": "recognizer"}, {"PropertyName": "agentSettings"}, {"PropertyName": "authoringModel"}]}}
    bot_xml = (f'<bot schemaname="{bot}">\n  <authenticationmode>2</authenticationmode>\n  <authenticationtrigger>1</authenticationtrigger>\n'
               f'  <iconbase64></iconbase64>\n  <iscustomizable>0</iscustomizable>\n  <language>1033</language>\n  <name>{escape(agent_name)}</name>\n'
               '  <runtimeprovider>0</runtimeprovider>\n  <template>cliagent-1.0.0</template>\n  <timezoneruleversionnumber>4</timezoneruleversionnumber>\n</bot>').replace("\n", "\r\n")
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="utf-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                               '<Default Extension="xml" ContentType="application/octet-stream" /><Default Extension="json" ContentType="application/octet-stream" />'
                               + "".join(f'<Override PartName="/botcomponents/{k}/data" ContentType="application/octet-stream" />' for k in ((sk, tk) if tool_file else (sk,))) + '</Types>',
        "solution.xml": _solution_xml(bot, wid if tool_file else None), "customizations.xml": customizations,
        f"bots/{bot}/bot.xml": bot_xml, f"bots/{bot}/configuration.json": json.dumps(config, indent=2),
        f"botcomponents/{sk}/botcomponent.xml": comp(sk, _yaml_meta(skill, "componentName"), _yaml_meta(skill, "description")[:900]),
        f"botcomponents/{sk}/data": _yaml_body(skill),}
    if tool_file:
        files.update({
        f"botcomponents/{tk}/botcomponent.xml": comp(tk, _yaml_meta(tool, "componentName"), _yaml_meta(tool, "description")),
        f"botcomponents/{tk}/data": _yaml_body(tool).replace("{{WORKFLOW_ID}}", wid).rstrip() + "\nconnectionProperties:\n  $kind: ConnectionProperties\n  diagnostics:\n  mode: Invoker\n",
        wfile: parts["flow.json"],
        "Assets/botcomponent_workflowset.xml": "<botcomponent_workflowset>\n"
            f'  <botcomponent_workflow botcomponentid.schemaname="{tk}" workflowid.workflowid="{wid}">\n'
            "    <iscustomizable>1</iscustomizable>\n  </botcomponent_workflow>\n</botcomponent_workflowset>"})
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for n, body in files.items():
            z.writestr(zipfile.ZipInfo(n, (2026, 1, 1, 0, 0, 0)), body, zipfile.ZIP_DEFLATED)   # fixed date: same input, same bytes
    return str(out_zip)


def _pac(*args, timeout=900):
    """Runs the Power Platform CLI under the person's own sign-in. Returns (ok, last lines of output)."""
    if not shutil.which("pac"):
        return False, "The Power Platform CLI (pac) is not installed on this computer."
    try:
        r = subprocess.run(["pac", *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, "The Power Platform CLI did not finish in time."
    out = (r.stdout or "") + (r.stderr or "")
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    lines = [re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "[the signed-in person]", l) for l in lines]
    return r.returncode == 0 and not any(l.lower().startswith("error") for l in lines), "\n".join(lines[-8:])


def _pac_all(*args):
    try:
        r = subprocess.run(["pac", *args], capture_output=True, text=True, timeout=300)
        return r.returncode == 0, r.stdout or ""
    except Exception as e:
        return False, str(e)


def environment():
    ok, out = _pac("org", "who", timeout=120)
    name = re.search(r"Friendly Name:\s*(.+)", out); url = re.search(r"Org URL:\s*(\S+)", out)
    return {"ok": bool(ok and name), "environment": name.group(1).strip() if name else None,
            "address": url.group(1) if url else None, "detail": None if ok and name else out}


def solution_name(agent_name):
    return "aibast_" + re.sub(r"\W+", "", agent_name)


def load(package, confirm):
    env = environment()
    if not env["ok"]:
        return {"status": "error", "message": "Not signed in to an environment. Run: pac auth create", "detail": env["detail"]}
    if not Path(package).is_file():
        return {"status": "error", "message": f"No package at {package}. Run convert with a package_name first."}
    if not confirm:
        return {"status": "needs-yes", "message": f"This will import {Path(package).name} into the environment "
                f"'{env['environment']}' and publish it. Ask the person, then call again with confirm=true."}
    ok, out = _pac("solution", "import", "--path", str(package), "--publish-changes")
    return {"status": "ok" if ok else "error", "environment": env["environment"], "package": str(package), "detail": out,
            "message": ("Loaded and published. The agent now runs in Copilot Studio by itself."
                        if ok else "The import did not finish.")}


def undo(agent_name, confirm):
    env = environment(); name = solution_name(agent_name)
    if not env["ok"]:
        return {"status": "error", "message": "Not signed in to an environment.", "detail": env["detail"]}
    if not confirm:
        return {"status": "needs-yes", "message": f"This will remove the solution {name} and its agent from the environment "
                f"'{env['environment']}'. Ask the person, then call again with confirm=true."}
    ok, out = _pac("solution", "delete", "--solution-name", name)
    # Deleting an unmanaged solution leaves its agent behind, so remove the agent by its id as well.
    _, listing = _pac_all("copilot", "list")
    row = next((l for l in listing.splitlines() if l.startswith(agent_name + " ")), "")
    bot = re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", row)
    gone = True
    if bot:
        gone, out2 = _pac("copilot", "delete", "--bot", bot.group(0), "--confirm")
        out += "\n" + out2
    done = (ok or bool(bot)) and gone   # a second undo finds the solution already gone; that is still a clean result
    return {"status": "ok" if done else "error", "environment": env["environment"], "solution": name, "solution_removed": ok,
            "agent_removed": bool(bot and gone), "detail": out}


class CopilotStudioLensAgent(BasicAgent):
    def __init__(self):
        self.name = "CopilotStudioLens"
        self.metadata = {"name": self.name,
                         "description": ("Converts one agent.py into a Copilot Studio agent and loads it into the person's own environment, where it runs "
                                         "by itself with no Brainstem. Use ONLY when the user asks to convert, move, load, deploy or remove an agent "
                                         "in Copilot Studio. action=convert writes the parts and a solution ZIP; action=check says which environment "
                                         "is signed in; action=load imports and publishes the ZIP; action=undo removes it. load and undo change the "
                                         "environment, so call them with confirm=true only after the person says yes. Sample data unless the person "
                                         "gives their own data sources and requirements."),
                         "parameters": {"type": "object", "properties": {
                             "action": {"type": "string", "enum": ["convert", "check", "load", "undo"], "description": "Default convert."},
                             "agent_file": {"type": "string", "description": "convert: path to the agent.py to look at."},
                             "package": {"type": "string", "description": "load: full path of the solution ZIP that convert wrote."},
                             "confirm": {"type": "boolean", "description": "load and undo: true only after the person said yes."},
                             "data_sources": {"type": "array", "items": {"type": "string"}, "description": "The person's own data sources, in their words. Leave empty for sample data."},
                             "requirements": {"type": "string", "description": "What the person needs from a full deploy. Leave empty for sample data."},
                             "out_dir": {"type": "string", "description": "Folder to write the parts into. Optional."},
                             "package_name": {"type": "string", "description": "convert: the agent's name in Copilot Studio; also writes one solution ZIP (sample data). undo: the name it was loaded under."}},
                             "required": []}}
        super().__init__(name=self.name, metadata=self.metadata)

    def perform(self, **kwargs):
        action = kwargs.get("action") or "convert"
        if action == "check":
            env = environment()
            env["message"] = (f"Signed in to the environment '{env['environment']}'." if env["ok"]
                              else "Not ready. Install the Power Platform CLI and run: pac auth create")
            return json.dumps(env, indent=2)
        if action == "load":
            return json.dumps(load(kwargs.get("package") or "", kwargs.get("confirm") is True), indent=2)
        if action == "undo":
            if not (kwargs.get("package_name") or "").strip():
                return json.dumps({"status": "error", "message": "Give package_name: the name the agent was loaded under."})
            return json.dumps(undo(kwargs["package_name"].strip(), kwargs.get("confirm") is True), indent=2)
        path = Path(kwargs.get("agent_file", ""))
        if not path.is_file():
            return json.dumps({"status": "error", "message": f"No agent file at {path}"})
        shape = shape_of(path.read_text(encoding="utf-8"))
        sources, needs = kwargs.get("data_sources") or [], (kwargs.get("requirements") or "").strip()
        full = bool(sources and needs)
        report = {"status": "ok", "agent_file": str(path), "shape": shape, "data": "your data sources" if full else "sample",
                  "disclaimer": DISCLAIMER, "parts": []}
        if shape in HAND_MADE:
            report["hand_made_mapping"] = HAND_MADE[shape]
            report["note"] = "This shape has a proven hand-made mapping; use it."
        elif full:
            report["status"] = "needs-authoring"
            report["note"] = ("A full deploy maps each operation to the person's own sources. That mapping is not written yet for this agent; "
                              "nothing was generated. Sources given: " + ", ".join(sources))
        else:
            if shape == "sample-answers":
                extra = sorted(set(load_agent(path).metadata.get("parameters", {}).get("properties", {})) - {"operation"})
                if extra and not not_for_sandbox(path.read_text(encoding="utf-8")):
                    shape = report["shape"] = "own-code"  # saved answers would ignore these inputs, so run the code itself
                elif extra:
                    report["limits"] = "Saved answers cover the default inputs only; these inputs are ignored: " + ", ".join(extra)
            if shape == "own-code":
                source = path.read_text(encoding="utf-8"); blocked = not_for_sandbox(source)
                if blocked:
                    report.update(status="needs-authoring", note="This agent uses things Copilot Studio's sandbox does not have, so nothing was generated: " + ", ".join(blocked))
                    return json.dumps(report, indent=2)
                report["data"] = "the person's own inputs"
                parts = own_code_parts(load_agent(path), source)
            else:
                parts, _ = sample_parts(load_agent(path))
            report["parts"] = sorted(parts)
            if sources or needs:
                report["note"] = "A full deploy needs both the data sources and the requirements. Only one was given, so this is still sample data."
            if kwargs.get("out_dir"):
                out = Path(kwargs["out_dir"]); out.mkdir(parents=True, exist_ok=True)
                for n, body in parts.items():
                    (out / n).write_text(body, encoding="utf-8")
                report["out_dir"] = str(out)
            if (kwargs.get("package_name") or "").strip():
                name = kwargs["package_name"].strip()
                folder = Path(kwargs.get("out_dir") or Path.home() / "Downloads"); folder.mkdir(parents=True, exist_ok=True)
                report["package"] = pack(parts, name, folder / (re.sub(r"\W+", "", name) + "-copilot-studio-sample.zip"))
                report["next"] = ("Ask the person for a yes, then call action=load with this package. "
                                  "" + ("It runs the agent file's own code on what the person types." if shape == "own-code" else
                                  "The agent answers from sample data and says so in every answer."))
        return json.dumps(report, indent=2)
