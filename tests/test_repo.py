import json
import os
import re
import unittest

from _load import ROOT

SKILLS = [
    "trader-alerts", "trader-analyst", "trader-broker", "trader-budget",
    "trader-entry", "trader-exit", "trader-insider", "trader-news",
    "trader-risk", "trader-scanner", "trader-timemachine",
]
ABOUT = ("Eleven Claude skills for NSE cash-equity research and trade planning "
         "using Indian symbols, IST, and INR. Broker integration is preview-only; "
         "no orders are submitted.")
ORDER_PATH = [
    "trader-scanner", "trader-entry", "trader-exit", "trader-timemachine",
    "trader-budget", "trader-risk", "trader-broker", "trader-alerts",
]
REQUIRED_TOOLS = {
    "trader-alerts": "alerts.py",
    "trader-analyst": "facts.py",
    "trader-broker": "ticket.py",
    "trader-budget": "size.py",
    "trader-entry": "entry.py",
    "trader-exit": "exit.py",
    "trader-insider": "insider.py",
    "trader-news": "news.py",
    "trader-risk": "check.py",
    "trader-scanner": "scan.py",
    "trader-timemachine": "timemachine.py",
}
V1_ONLY = ["trader-copycat", "trader-screener", "trader-tax", "trader-rebalance"]


def frontmatter(path):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    return (match.group(1) if match else ""), text


def every_text_file():
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in files:
            if name.endswith((".md", ".py", ".json", ".csv", ".txt", ".xml")) or name == "LICENSE":
                yield os.path.join(base, name)


def tree_files(folder):
    found = {}
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            path = os.path.join(base, name)
            rel = os.path.relpath(path, folder)
            with open(path, "rb") as fh:
                found[rel] = fh.read()
    return found


class Repo(unittest.TestCase):
    def test_eleven_nse_skill_folders_at_the_root(self):
        found = sorted(
            name for name in os.listdir(ROOT)
            if os.path.isfile(os.path.join(ROOT, name, "SKILL.md"))
        )
        self.assertEqual(found, sorted(SKILLS))
        for skill, tool in REQUIRED_TOOLS.items():
            self.assertTrue(os.path.isfile(os.path.join(ROOT, skill, "SKILL.md")), skill)
            self.assertTrue(os.path.isfile(os.path.join(ROOT, skill, tool)), "%s/%s" % (skill, tool))

    def test_project_installation_matches_all_source_skills_and_shared_code(self):
        installed_root = os.path.join(ROOT, ".claude", "skills")
        installed = sorted(os.listdir(installed_root))
        self.assertEqual(installed, sorted(SKILLS + ["trader_common"]))
        for folder in SKILLS + ["trader_common"]:
            self.assertEqual(
                tree_files(os.path.join(ROOT, folder)),
                tree_files(os.path.join(installed_root, folder)),
                folder,
            )

    def test_root_contents_are_expected(self):
        root = sorted(name for name in os.listdir(ROOT) if name != ".git")
        expected = [".claude", ".claude-plugin", "LICENSE", "README.md",
                    "tests", "trader_common"] + SKILLS
        self.assertEqual(root, sorted(expected))

    def test_frontmatter_names_descriptions_and_usable_guides(self):
        for skill in SKILLS:
            path = os.path.join(ROOT, skill, "SKILL.md")
            metadata, text = frontmatter(path)
            self.assertIn("name: %s\n" % skill, metadata + "\n", skill)
            self.assertRegex(metadata, r"description: ", skill)
            self.assertGreater(len(metadata), 200, "%s description is too thin" % skill)
            self.assertGreater(len(text.splitlines()), 30, skill)
            self.assertIn("not financial advice", text.lower(), skill)

    def test_order_preview_is_not_misrepresented_as_execution(self):
        for skill in ORDER_PATH:
            _, text = frontmatter(os.path.join(ROOT, skill, "SKILL.md"))
            self.assertIn("not financial advice", " ".join(text.lower().split()), skill)
        _, broker = frontmatter(os.path.join(ROOT, "trader-broker", "SKILL.md"))
        broker = " ".join(broker.lower().split())
        self.assertIn("never submits orders", broker)
        self.assertIn("no fyers connector", broker)

    def test_plugin_manifests_describe_the_nse_pack(self):
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as fh:
            plugin = json.load(fh)
        self.assertEqual(plugin["name"], "day-trader-skill")
        self.assertEqual(plugin["skills"], "./")
        self.assertEqual(plugin["description"], ABOUT)
        self.assertIn("nse", plugin["keywords"])
        self.assertNotIn("paper-trading", plugin["keywords"])
        with open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8") as fh:
            market = json.load(fh)
        self.assertEqual(market["name"], "day-trader-skill")
        self.assertEqual(market["plugins"][0]["name"], "day-trader-skill")
        self.assertEqual(market["plugins"][0]["description"], ABOUT)

    def test_all_json_examples_and_manifests_are_valid(self):
        for path in every_text_file():
            if not path.endswith(".json"):
                continue
            with open(path, encoding="utf-8") as fh:
                json.load(fh)

    def test_readme_lists_all_skills_and_safety_limits(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as fh:
            readme = " ".join(fh.read().split()).lower()
        self.assertTrue(readme.startswith("# nse day trader skills"))
        for skill in SKILLS:
            self.assertIn("/" + skill, readme, skill)
        for required in ("09:15-15:30 ist", "verified only for 2026",
                         "preview-only", "no order is placed", "200 days",
                         "python3 -m unittest discover -s tests -v"):
            self.assertIn(required, readme)

    def test_no_em_dashes_or_personal_email(self):
        for path in every_text_file():
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            rel = os.path.relpath(path, ROOT)
            if not rel.startswith(os.path.join("tests", "fixtures")):
                self.assertNotIn("\u2014", text, rel)
            self.assertNotIn("jakeschincariol" + "@" + "gmail.com", text, rel)

    def test_no_v1_only_skill_is_left_behind(self):
        for path in every_text_file():
            rel = os.path.relpath(path, ROOT)
            if rel.startswith("tests" + os.sep) or rel == "README.md":
                continue
            with open(path, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
            for old in V1_ONLY:
                self.assertNotIn(old, text, rel)

    def test_tools_and_shared_code_remain_python_38_compatible(self):
        for folder in SKILLS + ["trader_common"]:
            for name in os.listdir(os.path.join(ROOT, folder)):
                if not name.endswith(".py"):
                    continue
                path = os.path.join(ROOT, folder, name)
                with open(path, encoding="utf-8") as fh:
                    source = fh.read()
                for bad in ("import zoneinfo", "from zoneinfo", ".removeprefix(",
                            ".removesuffix(", "match ", "list[", "dict[", "tuple["):
                    if bad == "match ":
                        self.assertNotRegex(source, r"(?m)^\s+match \w+.*:$", "%s/%s" % (folder, name))
                    elif bad.endswith("["):
                        self.assertNotRegex(source, r"(?<![\w.])%s" % re.escape(bad), "%s/%s" % (folder, name))
                    else:
                        self.assertNotIn(bad, source, "%s/%s" % (folder, name))

    def test_inr_fyers_example_config_disables_execution(self):
        with open(os.path.join(ROOT, "trader-budget", "config.example.json"), encoding="utf-8") as fh:
            config = json.load(fh)
        for key in ("max_loss_per_trade_inr", "max_daily_loss_inr",
                    "max_trades_per_day", "min_reward_risk", "require_stop",
                    "no_entries_after", "flat_by", "execution_enabled"):
            self.assertIn(key, config, key)
        self.assertEqual(config["broker"], "fyers")
        self.assertIs(config["execution_enabled"], False)
        self.assertIs(config["require_stop"], True)
        self.assertIs(config["allow_short"], False)
        self.assertIs(config["allow_margin"], False)
        self.assertNotIn("paper", config)


if __name__ == "__main__":
    unittest.main()
