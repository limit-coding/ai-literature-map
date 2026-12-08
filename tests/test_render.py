"""Contract and command-line coverage for the offline atlas renderer."""

from collections import Counter
from html.parser import HTMLParser
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from scripts.render_html import render


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "web/template.html"


def sample_graph():
    domain_names = [
        ("foundations", "基础架构", "Foundations", "#60a5fa"),
        ("cv", "计算机视觉", "Vision", "#43b780"),
        ("pretraining", "模型预训练", "Pretraining", "#ffa060"),
        ("posttraining", "后训练", "Post-training", "#ac83ff"),
        ("rl", "强化学习", "Reinforcement Learning", "#d8aa4e"),
        ("agents", "智能体", "Agents", "#db80a6"),
        ("world_models", "世界模型", "World Models", "#4cbbdd"),
        ("embodied", "具身智能", "Embodied AI", "#aa9977"),
    ]
    eras = [
        ("dawn", "奠基期", 1948, 2011), ("dl_boom", "深度学习爆发", 2012, 2016),
        ("transformer", "Transformer 与规模化", 2017, 2021),
        ("llm_era", "大模型与对齐", 2022, 2024),
        ("agentic_world", "推理与世界模型", 2025, 2026),
    ]
    rows = [
        ("information", 1948, "foundations", "landmark", "missing", []),
        ("vision", 2012, "cv", "core", "local_file", ["information"]),
        ("attention", 2017, "foundations", "landmark", "in_zotero_pdf", ["information"]),
        ("retrieval", 2022, "pretraining", "survey", "in_zotero_meta", ["attention"]),
        ("agent", 2025, "agents", "core", "missing", ["vision", "retrieval"]),
        ("agent_review", 2025, "agents", "survey", "missing", ["agent"]),
    ]
    papers = []
    subtracks = {
        "information": "信息论", "attention": "Transformer 与缩放律",
        "retrieval": "检索增强", "agent": "工具使用", "agent_review": "工具使用",
    }
    awards = {"attention": "Best Paper", "retrieval": "Outstanding Paper",
              "agent": "Test-of-Time Award"}
    for pid, year, domain, tier, status, parents in rows:
        in_zotero = status.startswith("in_zotero")
        lists = ["Ilya 30"] if tier == "landmark" else []
        if pid in awards:
            lists.append(awards[pid])
        papers.append({
            "id": pid, "year": year, "domain": domain, "tier": tier, "parents": parents,
            **({"subtrack": subtracks[pid]} if pid in subtracks else {}),
            "title": f"Example Paper on {pid.title()}", "short_title": pid.title(),
            "zh_title": "示例研究", "authors": "Chen et al.", "venue": "示例会议",
            "secondary_domains": [], "lists": lists,
            "summary_zh": '含有 </script> 与 </ScRiPt >、<!-- <script> 以及 "引号" 的摘要。',
            "key_contribution": "跨领域的模型表示与信息整合，含 __GRAPH_DATA_JSON__ 字面量。",
            "url": "https://arxiv.org/abs/1706.03762", "arxiv_id": "1706.03762",
            "local": {
                "status": status, "zotero_key": pid.upper() if in_zotero else None,
                "zotero_url": f"zotero://select/library/items/{pid.upper()}" if in_zotero else None,
                "zotero_collections": ["核心文献"] if in_zotero else [],
                "local_path": f"/example/{pid}.pdf" if status in {"local_file", "in_zotero_pdf"} else None,
                "matched_title": pid.title() if status != "missing" else None,
            },
        })
    primary = {p["id"]: p["domain"] for p in papers}
    edges = [
        {"source": parent, "target": p["id"],
         "relation": "evolves" if primary[parent] == p["domain"] else "cross_domain"}
        for p in papers for parent in p["parents"]
    ]
    return {
        "meta": {"title": "AI 系统文献演进全景图 (1948–2026)", "generated_at": "2026-12-08T12:00:00Z",
                 "total_papers": len(papers), "total_edges": len(edges),
                 "local_stats": dict(Counter(p["local"]["status"] for p in papers))},
        "domains": [{"id": did, "name_zh": zh, "name_en": en, "color": color,
                     "order": i, "description": f"{zh}领域文献"}
                    for i, (did, zh, en, color) in enumerate(domain_names)],
        "eras": [{"id": key, "label": f"{name} ({start}–{end})", "start": start, "end": end}
                 for key, name, start, end in eras],
        "papers": papers, "edges": edges,
    }


class AtlasParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.scripts = []
        self.external_assets = []
        self.in_script = False
        self.declarations = []
        self.ends = []

    def handle_decl(self, decl):
        self.declarations.append(decl.lower())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "script":
            self.in_script = True
            self.scripts.append((attrs, []))
        if tag in ("script", "link", "img", "iframe") and (attrs.get("src") or attrs.get("href")):
            self.external_assets.append(attrs)

    def handle_endtag(self, tag):
        self.ends.append(tag)
        if tag == "script":
            self.in_script = False

    def handle_data(self, data):
        if self.in_script:
            self.scripts[-1][1].append(data)


class RenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = sample_graph()
        cls.template = TEMPLATE.read_text(encoding="utf-8")

    def verify_html(self, output):
        self.assertNotIn("__GRAPH_DATA_JSON__", output)
        page = AtlasParser()
        page.feed(output)
        page.close()
        self.assertEqual(page.declarations, ["doctype html"])
        self.assertEqual(page.ends[-2:], ["body", "html"])
        self.assertEqual(page.external_assets, [])
        self.assertEqual(len(page.scripts), 2)
        self.assertEqual(len(page.ids), len(set(page.ids)))
        attrs, chunks = page.scripts[0]
        self.assertEqual(attrs, {"id": "graph-data", "type": "application/json"})
        payload = "".join(chunks)
        self.assertIn(r"<\/script>", payload)
        self.assertNotRegex(payload, r"(?i)</script")
        self.assertNotIn("<!--", payload)
        self.assertEqual(json.loads(payload), self.graph)
        return page

    def test_safe_json_and_interactive_structure(self):
        page = self.verify_html(render(self.graph, self.template))
        for element_id in ("metrics", "quick-filters", "domain-filters", "subtrack-row",
                           "subtrack-filters", "search", "view-map", "lineage-dock", "focus-lineage",
                           "atlas", "nodes", "edges", "era-nav", "view-road", "roadmap",
                           "view-gaps", "gap-rows", "inspector", "theme-toggle", "fit"):
            with self.subTest(element=element_id):
                self.assertIn(element_id, page.ids)
        js = "".join(page.scripts[1][1])
        for function in ("layoutGraph", "renderGraph", "computeLineage", "centerOnPaper",
                         "fitGraph", "renderLineageDock", "renderInspector", "renderRoadmap", "renderGaps",
                         "exportBibTeX", "exportMarkdown", "downloadGaps"):
            with self.subTest(function=function):
                self.assertIn(f"function {function}(", js)
        self.assertIn("ai_lit_map_progress_v1", js)
        self.assertRegex(js, r'\["best",\s*"🏅 顶会获奖",\s*hasAward\]')
        self.assertIn("of groupBySubtrack(group)", js)
        self.assertIn('"subtrack-heading"', js)

    def test_cli_creates_parent_and_matches_render(self):
        with TemporaryDirectory() as work:
            base = Path(work)
            source, dest = base / "graph.json", base / "dist/atlas.html"
            source.write_text(json.dumps(self.graph, ensure_ascii=False), encoding="utf-8")
            subprocess.run([sys.executable, str(ROOT / "scripts/render_html.py"),
                            "--input", str(source), "--template", str(TEMPLATE), "--output", str(dest)],
                           cwd=base, check=True, capture_output=True, text=True)
            result = dest.read_text(encoding="utf-8")
            self.verify_html(result)
            self.assertEqual(result, render(self.graph, self.template))

    def test_requires_one_placeholder(self):
        for template in ("", "__GRAPH_DATA_JSON__ __GRAPH_DATA_JSON__"):
            with self.subTest(template=template), self.assertRaisesRegex(ValueError, "exactly one"):
                render(self.graph, template)

    def test_cli_defaults_in_project_layout(self):
        with TemporaryDirectory() as work:
            project = Path(work) / "atlas"
            for directory in ("scripts", "web", "data"):
                (project / directory).mkdir(parents=True)
            cli = project / "scripts/render_html.py"
            copyfile(ROOT / "scripts/render_html.py", cli)
            copyfile(TEMPLATE, project / "web/template.html")
            (project / "data/merged_graph.json").write_text(json.dumps(self.graph), encoding="utf-8")
            subprocess.run([sys.executable, str(cli)], cwd=work, check=True, capture_output=True)
            self.verify_html((project / "dist/ai_literature_map.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
