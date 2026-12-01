"""Write the plugin marketplace: .claude-plugin/marketplace.json and plugins/<name>/.

One plugin per industry, each holding that industry's Brainstem skills, plus
`aibast-start` with the one start-here skill. The skills are copies of the files
tools/build_brainstem_skills.py writes, so run that first.

The whole tree under plugins/ is generated. Do not edit it by hand.
Run with --check to fail when the committed tree is out of date.
"""
import json, pathlib, shutil, sys, tempfile, urllib.parse
ROOT = pathlib.Path(__file__).resolve().parent.parent
HOME = "https://microsoft.github.io/aibast-agents-library/"
NAMES = {
    "b2b_sales": "B2B Sales", "b2c_sales": "B2C Sales", "energy": "Energy",
    "financial_services": "Financial Services", "general": "General",
    "healthcare": "Healthcare", "human_resources": "Human Resources",
    "manufacturing": "Manufacturing", "professional_services": "Professional Services",
    "retail_cpg": "Retail and Consumer Goods", "slg_government": "State and Local Government",
    "software_digital_products": "Software and Digital Products",
    "telecom_media_gaming": "Telecom, Media and Gaming",
}
START = ROOT / "skills" / "aibast-brainstem-start" / "SKILL.md"
NOTE = "Experimental, not an officially supported Microsoft product. Every solution answers from sample data."


def _vertical(recipe):
    # Older records carry only the full address of the agent file.
    where = recipe.get("source_path") or urllib.parse.urlparse(recipe.get("source_url", "")).path
    parts = pathlib.PurePosixPath(urllib.parse.unquote(where)).parts
    stack = next(p for p in parts if p.endswith("_stacks"))
    vertical = stack[: -len("_stacks")]
    return {"software_dp": "software_digital_products"}.get(vertical, vertical)


def _dump(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def tree():
    """Every generated file as {relative path: text}."""
    groups = {}
    for d in sorted((ROOT / "solutions").iterdir()):
        dep, skill = d / "deployment.json", d / "brainstem" / "SKILL.md"
        if not dep.exists():
            continue
        if not skill.exists():
            raise SystemExit(f"{skill.relative_to(ROOT)} is missing; run python tools/build_brainstem_skills.py")
        recipe = json.loads(dep.read_text(encoding="utf-8"))
        groups.setdefault(_vertical(recipe), []).append((d.name, recipe["display_name"], skill.read_text(encoding="utf-8")))
    files, entries = {}, []

    def plugin(name, title, description, skills):
        base = f"plugins/{name}"
        files[f"{base}/.claude-plugin/plugin.json"] = _dump({
            "name": name, "displayName": title, "description": description,
            "author": {"name": "AIBAST"}, "homepage": HOME,
            "keywords": ["aibast", "brainstem", "rapp"],
        })
        for folder, text in skills:
            files[f"{base}/skills/{folder}/SKILL.md"] = text
        entries.append({"name": name, "source": f"./{base}", "description": description, "category": "aibast"})

    plugin("aibast-start", "AIBAST: start here",
           "One skill that looks at your Brainstem, asks what you want to get done, and adds the solution that fits. " + NOTE,
           [("aibast-brainstem-start", START.read_text(encoding="utf-8"))])
    for vertical in sorted(groups):
        title = NAMES.get(vertical, vertical.replace("_", " ").title())
        items = sorted(groups[vertical])
        names = ", ".join(t for _, t, _ in items[:3])
        more = f" and {len(items) - 3} more" if len(items) > 3 else ""
        plugin("aibast-" + vertical.replace("_", "-"), f"AIBAST: {title}",
               f"{len(items)} {title} solution{'s' if len(items) != 1 else ''} you can add to your own Brainstem in one line: {names}{more}. " + NOTE,
               [(f"use-{slug}", text) for slug, _, text in items])
    files[".claude-plugin/marketplace.json"] = _dump({
        "name": "aibast-agents-library",
        "owner": {"name": "AIBAST"},
        "description": "AIBAST Agents Library solutions as skills for a person's own Brainstem, grouped by industry. " + NOTE,
        "plugins": entries,
    })
    return files


def main(argv):
    files = tree()
    if "--check" in argv:
        stale = [p for p, text in files.items() if not (ROOT / p).exists() or (ROOT / p).read_text(encoding="utf-8") != text]
        have = {str(p.relative_to(ROOT).as_posix()) for p in (ROOT / "plugins").rglob("*") if p.is_file()} if (ROOT / "plugins").exists() else set()
        extra = sorted(have - set(files))
        if stale or extra:
            print("The plugin marketplace is out of date; run python tools/build_plugin_marketplace.py")
            for p in stale:
                print("  stale:", p)
            for p in extra:
                print("  not generated:", p)
            return 1
        print(f"{len(files)} marketplace files are current")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        for p, text in files.items():
            out = pathlib.Path(tmp) / p
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
        shutil.rmtree(ROOT / "plugins", ignore_errors=True)
        shutil.copytree(pathlib.Path(tmp) / "plugins", ROOT / "plugins")
        (ROOT / ".claude-plugin").mkdir(exist_ok=True)
        shutil.copy(pathlib.Path(tmp) / ".claude-plugin" / "marketplace.json", ROOT / ".claude-plugin" / "marketplace.json")
    print(f"wrote {len(files)} marketplace files")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
