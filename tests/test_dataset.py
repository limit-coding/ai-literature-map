"""Contract and end-to-end checks for the literature dataset and acquisition lists."""

from __future__ import annotations

import json
import re
import unittest
from collections import Counter
from datetime import datetime
from graphlib import TopologicalSorter
from pathlib import Path
from urllib.parse import urlparse

from scripts.build_dataset import LocalMatcher, build_bibtex, build_graph, build_markdown

ROOT = Path(__file__).resolve().parents[1]
DOMAIN_IDS = {"foundations", "cv", "pretraining", "posttraining", "rl", "agents", "world_models", "embodied"}
STATUSES = {"in_zotero_pdf", "in_zotero_meta", "local_file", "missing"}
PAPER_FIELDS = {
    "id", "title", "short_title", "zh_title", "year", "authors", "venue", "domain", "secondary_domains",
    "tier", "lists", "summary_zh", "key_contribution", "url", "arxiv_id", "parents", "local",
}
LOCAL_FIELDS = {"status", "zotero_key", "zotero_url", "zotero_collections", "local_path", "matched_title"}


class DatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = json.loads((ROOT / "data/local_index.json").read_text(encoding="utf-8"))
        cls.graph = json.loads((ROOT / "data/merged_graph.json").read_text(encoding="utf-8"))
        cls.papers = cls.graph["papers"]
        cls.by_id = {paper["id"]: paper for paper in cls.papers}
        cls.by_zotero_key = {item["zotero_key"]: item for item in cls.index["zotero_items"]}
        cls.local_paths = {item["local_path"] for item in cls.index["local_files"]}
        cls.markdown = (ROOT / "dist/missing_papers.md").read_text(encoding="utf-8")
        cls.bibtex = (ROOT / "dist/missing_papers.bib").read_text(encoding="utf-8")

    def test_graph_schema(self):
        self.assertEqual(set(self.graph), {"meta", "domains", "eras", "papers", "edges"})
        meta = self.graph["meta"]
        self.assertEqual(set(meta), {"title", "generated_at", "total_papers", "total_edges", "local_stats"})
        self.assertTrue(meta["title"])
        self.assertIsNotNone(datetime.fromisoformat(meta["generated_at"]).utcoffset())
        self.assertEqual(meta["total_papers"], len(self.papers))
        self.assertEqual(meta["total_edges"], len(self.graph["edges"]))
        self.assertEqual(set(meta["local_stats"]), STATUSES)
        counts = Counter(paper["local"]["status"] for paper in self.papers)
        self.assertEqual(meta["local_stats"], {status: counts[status] for status in STATUSES})

        domains = self.graph["domains"]
        self.assertEqual(len(domains), len(DOMAIN_IDS))
        self.assertEqual({domain["id"] for domain in domains}, DOMAIN_IDS)
        self.assertEqual([domain["order"] for domain in domains], list(range(len(domains))))
        for domain in domains:
            self.assertEqual(set(domain), {"id", "name_zh", "name_en", "color", "order", "description"})
            self.assertRegex(domain["color"], r"^#[0-9a-fA-F]{6}$")
        eras = self.graph["eras"]
        self.assertEqual([era["id"] for era in eras], ["dawn", "dl_boom", "transformer", "llm_era", "agentic_world"])
        first_year = 1948
        for era in eras:
            self.assertEqual(set(era), {"id", "label", "start", "end"})
            self.assertEqual(era["start"], first_year)
            self.assertGreaterEqual(era["end"], era["start"])
            first_year = era["end"] + 1
        self.assertEqual(first_year, 2027)

    def test_paper_schema_and_coverage(self):
        self.assertGreaterEqual(len(self.papers), 140)
        self.assertLessEqual(len(self.papers), 165)
        self.assertEqual(len(self.by_id), len(self.papers))
        self.assertEqual(len({p["title"].casefold() for p in self.papers}), len(self.papers))
        self.assertEqual({p["domain"] for p in self.papers}, DOMAIN_IDS)
        self.assertEqual((min(p["year"] for p in self.papers), max(p["year"] for p in self.papers)), (1948, 2026))
        self.assertGreaterEqual(sum("Ilya 30" in p["lists"] for p in self.papers), 22)
        for paper in self.papers:
            with self.subTest(paper=paper["id"]):
                self.assertEqual(set(paper), PAPER_FIELDS)
                self.assertRegex(paper["id"], r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$")
                self.assertIs(type(paper["year"]), int)
                for key in (
                    "title", "short_title", "zh_title", "authors", "venue", "summary_zh", "key_contribution", "url",
                ):
                    self.assertIsInstance(paper[key], str)
                    self.assertTrue(paper[key].strip())
                self.assertIn(len(paper["short_title"].split()), range(1, 5))
                self.assertRegex(paper["zh_title"], r"[\u3400-\u9fff]")
                self.assertRegex(paper["summary_zh"], r"[\u3400-\u9fff]")
                self.assertIn(paper["tier"], {"landmark", "core", "survey"})
                url = urlparse(paper["url"])
                self.assertIn(url.scheme, {"http", "https"})
                self.assertTrue(url.netloc)
                if paper["arxiv_id"] is not None:
                    self.assertRegex(paper["arxiv_id"], r"^(?:\d{4}\.\d{4,5}|[a-z][a-z.-]*/\d{7})$")
                for field in ("lists", "secondary_domains", "parents"):
                    self.assertIsInstance(paper[field], list)
                    self.assertTrue(all(isinstance(value, str) for value in paper[field]))
                    self.assertEqual(len(paper[field]), len(set(paper[field])))
                self.assertLessEqual(set(paper["secondary_domains"]), DOMAIN_IDS - {paper["domain"]})
                local = paper["local"]
                self.assertEqual(set(local), LOCAL_FIELDS)
                self.assertIn(local["status"], STATUSES)
                self.assertIsInstance(local["zotero_collections"], list)
                for key in ("zotero_key", "zotero_url", "local_path", "matched_title"):
                    if local[key] is not None:
                        self.assertIsInstance(local[key], str)

    def test_edges_are_derived_and_acyclic(self):
        expected = set()
        for child in self.papers:
            for parent_id in child["parents"]:
                self.assertIn(parent_id, self.by_id)
                parent = self.by_id[parent_id]
                self.assertLessEqual(parent["year"], child["year"], (parent_id, child["id"]))
                relation = "evolves" if parent["domain"] == child["domain"] else "cross_domain"
                expected.add((parent_id, child["id"], relation))
        actual = set()
        for edge in self.graph["edges"]:
            self.assertEqual(set(edge), {"source", "target", "relation"})
            actual.add((edge["source"], edge["target"], edge["relation"]))
        self.assertEqual(len(actual), len(self.graph["edges"]))
        self.assertEqual(actual, expected)

        order = tuple(TopologicalSorter({p["id"]: p["parents"] for p in self.papers}).static_order())
        self.assertEqual(len(order), len(self.papers))
        positions = {paper_id: position for position, paper_id in enumerate(order)}
        for source, target, relation in actual:
            self.assertLess(positions[source], positions[target])
        self.assertGreater(sum(relation == "cross_domain" for _, _, relation in actual), 40)
        for source, target in (
            ("vit", "clip"), ("attention_is_all_you_need", "dit"), ("dit", "sora"), ("clip", "rt2"),
            ("ppo", "deepseek_r1"), ("deepseekmath", "deepseek_r1"), ("deepseek_r1", "search_r1"),
            ("deepseek_r1", "ragen"), ("deepseek_r1", "swe_rl"), ("diffusion_policy", "pi0"),
            ("clip", "pi0"), ("pi0", "groot_n1"), ("pi0", "aw0"),
        ):
            self.assertIn(source, self.by_id[target]["parents"])

    def test_named_local_matches(self):
        for paper_id in (
            "attention_is_all_you_need", "deepseek_r1", "openvla", "pi0", "react", "diffusion_policy", "alexnet",
        ):
            with self.subTest(paper=paper_id):
                local = self.by_id[paper_id]["local"]
                self.assertEqual(local["status"], "in_zotero_pdf")
                self.assertTrue(local["local_path"])
                item = self.by_zotero_key[local["zotero_key"]]
                self.assertTrue(item["has_pdf"])
                self.assertEqual(local["zotero_url"], item["zotero_url"])
                self.assertEqual(local["local_path"], item["local_path"])
                self.assertEqual(local["matched_title"], item["title"])

        for paper_id, stem in {
            "shannon": "shannon1948",
            "alvinn": "NIPS-1988-alvinn-an-autonomous-land-vehicle-in-a-neural-network-Paper",
            "sutton_barto": "RLbook2020",
            "rt2": "2307.15818v1",
        }.items():
            with self.subTest(paper=paper_id):
                local = self.by_id[paper_id]["local"]
                self.assertEqual(local["status"], "local_file")
                self.assertIn(local["local_path"], self.local_paths)
                self.assertEqual(Path(local["local_path"]).stem, stem)

        # The supplied index has the Nature record but no standalone or Zotero PDF.
        local = self.by_id["dreamerv3"]["local"]
        self.assertEqual(local["status"], "in_zotero_meta")
        self.assertEqual(local["matched_title"], "Mastering Diverse Control Tasks through World Models")
        self.assertFalse(self.by_zotero_key[local["zotero_key"]]["has_pdf"])
        self.assertIsNone(local["local_path"])

    def test_generated_artifacts_match_catalog_and_inventory(self):
        rebuilt = build_graph(self.index)
        rebuilt["meta"]["generated_at"] = self.graph["meta"]["generated_at"]
        self.assertEqual(rebuilt, self.graph)
        self.assertEqual(build_markdown(self.graph), self.markdown)
        self.assertEqual(build_bibtex(self.graph), self.bibtex)

    def test_acquisition_report_contains_only_downloads(self):
        expected_by_domain = Counter()
        report_lines = [line for line in self.markdown.splitlines() if line.startswith("- ")]
        self.assertEqual(len(set(report_lines)), len(report_lines))
        for paper in self.papers:
            status = paper["local"]["status"]
            link = f"[{paper['title']}]({paper['url']})"
            matches = [line for line in report_lines if line.endswith(link)]
            with self.subTest(paper=paper["id"]):
                if status in {"missing", "in_zotero_meta"}:
                    expected_by_domain[paper["domain"]] += 1
                    self.assertEqual(len(matches), 1)
                    self.assertIn("Zotero 缺 PDF" if status == "in_zotero_meta" else "未入库", matches[0])
                else:
                    self.assertFalse(matches)
        self.assertEqual(len(report_lines), sum(expected_by_domain.values()))
        for domain in self.graph["domains"]:
            count = expected_by_domain[domain["id"]]
            if count:
                self.assertIn(f"## {domain['name_zh']}（{count} 项）", self.markdown.splitlines())

    def test_bibtex_contains_only_missing_entries(self):
        entries = dict(re.findall(r"(?m)^@\w+\{([a-z0-9_]+),\n((?:[ \t]+.*\n)+)\}$", self.bibtex))
        missing = {p["id"] for p in self.papers if p["local"]["status"] == "missing"}
        self.assertEqual(set(entries), missing)
        self.assertEqual(self.bibtex.count("\n}"), len(entries))
        for paper_id, entry in entries.items():
            paper = self.by_id[paper_id]
            self.assertIn(f"year = {{{paper['year']}}}", entry)
            self.assertIn(f"url = {{{paper['url']}}}", entry)
            self.assertRegex(entry, r"title = \{\{.+\}\}")
            self.assertRegex(entry, r"author = \{.+\}")
            if paper["arxiv_id"]:
                self.assertIn(f"eprint = {{{paper['arxiv_id']}}}", entry)


class LocalMatcherTests(unittest.TestCase):
    @staticmethod
    def zotero(title, key, *, arxiv_id=None, pdf=False):
        return {
            "title": title, "arxiv_id": arxiv_id, "zotero_key": key,
            "has_pdf": pdf, "zotero_url": f"zotero://select/library/items/{key}",
            "local_path": f"/zotero/{key}.pdf" if pdf else None, "collections": ["Research"],
        }

    @staticmethod
    def file(title, arxiv_id=None):
        return {"title": title, "arxiv_id": arxiv_id, "local_path": f"/papers/{title}.pdf"}

    @staticmethod
    def match(paper_id, title, *, arxiv_id=None, zotero=(), files=()):
        matcher = LocalMatcher({"zotero_items": zotero, "local_files": files})
        return matcher.match({"id": paper_id, "title": title, "arxiv_id": arxiv_id})

    def test_zotero_pdf_preference_then_arxiv_then_full_title(self):
        title = "A sufficiently long paper title: Subtitle"
        records = [
            self.zotero(title, "META", arxiv_id="2501.01234"),
            self.zotero("A sufficiently long paper title: Other subtitle", "MAIN", pdf=True),
            self.zotero(title, "TITLE", pdf=True),
            self.zotero("Foreign catalog title", "ARXIV", arxiv_id="2501.01234v3", pdf=True),
        ]
        local = self.match("example", title, arxiv_id="2501.01234", zotero=records,
                           files=[self.file("2501.01234v1", "2501.01234")])
        self.assertEqual(local["status"], "in_zotero_pdf")
        self.assertEqual(local["zotero_key"], "ARXIV")

        local = self.match("example", title, arxiv_id="2501.01234", zotero=records[:-1])
        self.assertEqual(local["zotero_key"], "TITLE")
        local = self.match("example", title, zotero=records[1:2])
        self.assertEqual(local["zotero_key"], "MAIN")

    def test_standalone_pdf_completes_zotero_metadata(self):
        local = self.match(
            "dreamerv3", "Mastering Diverse Control Tasks through World Models", arxiv_id="2301.04104",
            zotero=[self.zotero("Mastering Diverse Domains through World Models", "DREAMER")],
            files=[self.file("2301.04104v2", "2301.04104")],
        )
        self.assertEqual(local["status"], "local_file")
        self.assertEqual(local["zotero_key"], "DREAMER")
        self.assertEqual(local["zotero_collections"], ["Research"])
        self.assertEqual(local["local_path"], "/papers/2301.04104v2.pdf")

    def test_aliases_and_normalization(self):
        file = self.file(r"\pi_0")
        local = self.match("pi0", "π₀: A Vision-Language-Action Flow Model for General Robot Control", files=[file])
        self.assertEqual(local["status"], "local_file")
        item = self.zotero("Let's Verify Step by Step", "PRM", pdf=True)
        self.assertEqual(self.match("prm", "Let’s Verify Step by Step", zotero=[item])["zotero_key"], "PRM")
        short_alias = self.zotero("Dream to Control: Alternate subtitle", "D1", pdf=True)
        local = self.match("dreamer", "Dream to Control: Learning Behaviors by Latent Imagination", zotero=[short_alias])
        self.assertEqual(local["zotero_key"], "D1")

    def test_short_generic_titles_and_conflicting_arxiv_ids_do_not_match(self):
        local = self.match("example", "World Models: One approach", files=[self.file("World Models: Unrelated")])
        self.assertEqual(local["status"], "missing")
        local = self.match("example", "Shared title", arxiv_id="2501.01234",
                           zotero=[self.zotero("Shared title", "OTHER", arxiv_id="2501.01235", pdf=True)])
        self.assertEqual(local["status"], "missing")


if __name__ == "__main__":
    unittest.main()
