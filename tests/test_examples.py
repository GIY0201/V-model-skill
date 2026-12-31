# SPDX-License-Identifier: MPL-2.0
"""From the repository root, run python3 -B tests/test_examples.py."""
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "vmodel-skill"
LANGUAGES = {"en": "README.en.md", "ko": "README.md",
             "zh-CN": "README.zh-CN.md", "ja": "README.ja.md"}


def check(path, *flags):
    run = subprocess.run(
        [sys.executable, str(SKILL / "scripts/check_design.py"), str(path), "--json", *flags],
        cwd=ROOT, capture_output=True, encoding="utf-8", timeout=10)
    return run.returncode, json.loads(run.stdout)


class PublicExamples(unittest.TestCase):
    def test_skill_identity_and_invocation(self):
        entry = SKILL / "SKILL.md"
        self.assertEqual(list(ROOT.glob("*/SKILL.md")), [entry])
        header = entry.read_text(encoding="utf-8").split("\n---\n", 1)[0]
        self.assertIn(f"name: {SKILL.name}", header.splitlines())
        for lang, readme in LANGUAGES.items():
            with self.subTest(language=lang):
                doc = (ROOT / readme).read_text(encoding="utf-8")
                for prefix in ("$", "/"):
                    self.assertIn(f"`{prefix}{SKILL.name}`", doc)
                for folder in (".agents", ".claude", ".gemini"):
                    self.assertIn(f"`{folder}/skills/{SKILL.name}/`", doc)

    def test_license_in_source_and_standalone_skill(self):
        text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertEqual(text, (SKILL / "LICENSE").read_text(encoding="utf-8"))
        self.assertTrue(text.startswith("Mozilla Public License Version 2.0"))
        self.assertIn("Exhibit A - Source Code Form License Notice", text)
        self.assertIn("Exhibit B -", text)
        entry = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("\nlicense: MPL-2.0\n", entry.split("\n---\n", 1)[0])
        sources = [ROOT / name for name in LANGUAGES.values()]
        for doc in sources:
            self.assertIn("[MPL-2.0](LICENSE)", doc.read_text(encoding="utf-8"))
        for folder in (SKILL, ROOT / "docs/images", ROOT / "examples", ROOT / "tests"):
            sources.extend(p for p in folder.rglob("*") if p.suffix in (".py", ".md", ".svg"))
        for src in sources:
            with self.subTest(file=src.name):
                self.assertIn("SPDX-License-Identifier: MPL-2.0", src.read_text(encoding="utf-8")[:1024])

    def test_readme_graphics_match_example(self):
        """Keep the illustrated decision/test pairs in sync with the actual record."""
        for lang, readme in LANGUAGES.items():
            with self.subTest(language=lang):
                doc = (ROOT / readme).read_text(encoding="utf-8")
                for kind in ("banner", "v-model"):
                    path = f"docs/images/{kind}.{lang}.svg"
                    self.assertIn(f"]({path})", doc)
                    svg = ElementTree.parse(ROOT / path).getroot()
                    self.assertEqual(svg.get("{http://www.w3.org/XML/1998/namespace}lang"), lang)
                    self.assertTrue(svg.findtext("{*}title"))
                    self.assertTrue(svg.findtext("{*}desc"))
                code, report = check(f"examples/handover.{lang}.md")
                self.assertEqual(code, 0)
                tests = {row["id"]: row["tests"] for row in report["matrix"]}
                pairs = []
                for group in svg.findall(".//{*}g"):
                    ids = [node.text for node in group.findall("{*}text")
                           if re.fullmatch(r"[GRDIV]-\d+", node.text or "")]
                    if ids:
                        self.assertEqual(len(ids), 2)
                        self.assertIn(ids[1], tests[ids[0]])
                        pairs.append(ids[0][0])
                self.assertEqual(pairs, ["G", "R", "I", "D"])

    def test_relative_links_and_language_switcher(self):
        docs = [*ROOT.glob("README*.md"), *SKILL.rglob("*.md"), *(ROOT / "examples").glob("*.md")]
        for doc in docs:
            with self.subTest(path=doc.name):
                links = re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8"))
                for url in links:
                    if url.startswith("https://"):
                        continue
                    filename, _, fragment = url.partition("#")
                    path = (doc.parent / filename).resolve() if filename else doc
                    self.assertIn(ROOT, path.parents)
                    self.assertTrue(path.is_file(), str(path))
                    if fragment:
                        headings = re.findall(r"^## (.+)$", path.read_text(encoding="utf-8"), re.M)
                        self.assertIn(fragment, [h.lower() for h in headings])
                if doc.name in LANGUAGES.values():
                    self.assertTrue(set(LANGUAGES.values()) - {doc.name} <= set(links))

    def test_release_links_and_contributors(self):
        source = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        version = re.search(r'^  version: "(\d+\.\d+\.\d+(?:rc\d+)?)"$', source, re.M)
        self.assertIsNotNone(version)
        candidate = version.group(1)
        # During development, public download links must still target the released package.
        prerelease = "rc" in candidate
        channel = "candidate" if prerelease else "stable"
        self.assertIn(f'  channel: "{channel}"', source.split("\n---\n", 1)[0].splitlines())
        tag = "v1.5.5" if prerelease else "v"+candidate
        repo = "https://github.com/GIY0201/V-model-skill"
        releases = repo + "/releases"
        for lang, readme in LANGUAGES.items():
            with self.subTest(language=lang):
                doc = (ROOT / readme).read_text(encoding="utf-8")
                links = re.findall(r"\]\((https://[^)]+)\)", doc)
                self.assertIn(candidate,doc)
                if prerelease:
                    self.assertFalse(any(candidate in url for url in links))
                self.assertIn(f"{releases}/tag/{tag}", links)
                self.assertIn(f"{releases}/download/{tag}/{SKILL.name}-{tag}.zip", links)
                self.assertIn(f"{repo}/archive/refs/tags/{tag}.zip", links)
                self.assertIn(releases, links)
                self.assertIn(releases + "/latest", links)
                self.assertIn(repo + "/graphs/contributors", links)
                example = ROOT / f"examples/handover.{lang}.md"
                self.assertIn(f"](../{readme})", example.read_text(encoding="utf-8"))

    def test_localized_workflows(self):
        baseline = None
        for lang, readme in LANGUAGES.items():
            with self.subTest(language=lang):
                doc = (ROOT / readme).read_text(encoding="utf-8")
                example = f"examples/handover.{lang}.md"
                self.assertIn(f"]({example})", doc)
                cmd = f"python3 {SKILL.name}/scripts/check_design.py {example}"
                self.assertIn(cmd + "\n" + cmd + " --final", doc)
                code, plan = check(example)
                self.assertEqual(code, 0, plan)
                self.assertEqual(len(plan["verdicts"]), 5)
                if baseline is None:
                    baseline = plan["matrix"]
                self.assertEqual(plan["matrix"], baseline)
                code, final = check(example, "--final")
                self.assertEqual(code, 1)
                self.assertEqual(len(final["errors"]), 5)
                self.assertTrue(all(x["status"] == "pending" for x in final["verdicts"].values()))
                code, changed = check(example, "--changed", "R-01")
                self.assertEqual(code, 0)
                self.assertTrue({"M-01", "M-02", "V-01", "V-02"} <= set(changed["impact"]["affected"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
