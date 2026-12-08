#!/usr/bin/env python3
"""Build the literature graph and acquisition lists from the local inventory."""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import Counter
from collections.abc import Iterator
from datetime import datetime, timezone
from graphlib import TopologicalSorter
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
if __package__ is None:
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from data.papers_catalog import PAPERS, SUBTRACKS


DOMAINS = [
    {
        "id": "foundations", "name_zh": "基础理论与架构",
        "name_en": "Foundations & Architectures", "color": "#60a5fa", "order": 0,
        "description": "信息论、神经网络基础、注意力与高效架构演进",
    },
    {
        "id": "cv", "name_zh": "计算机视觉",
        "name_en": "Computer Vision", "color": "#a78bfa", "order": 1,
        "description": "卷积网络、视觉表征、图文对齐与生成模型",
    },
    {
        "id": "pretraining", "name_zh": "预训练与语言模型",
        "name_en": "Pretraining & Language Models", "color": "#38bdf8", "order": 2,
        "description": "序列建模、规模定律、检索与稀疏专家模型",
    },
    {
        "id": "posttraining", "name_zh": "后训练与推理",
        "name_en": "Post-training & Reasoning", "color": "#f472b6", "order": 3,
        "description": "指令微调、偏好对齐、推理训练与测试时计算",
    },
    {
        "id": "rl", "name_zh": "强化学习",
        "name_en": "Reinforcement Learning", "color": "#f59e0b", "order": 4,
        "description": "价值估计、策略优化、自博弈与离线学习",
    },
    {
        "id": "agents", "name_zh": "智能体与工具使用",
        "name_en": "Agents & Tool Use", "color": "#fb7185", "order": 5,
        "description": "工具调用、多步交互、软件工程智能体与智能体强化学习",
    },
    {
        "id": "world_models", "name_zh": "世界模型",
        "name_en": "World Models", "color": "#2dd4bf", "order": 6,
        "description": "潜空间动态、模型规划、视频生成与世界动作预测",
    },
    {
        "id": "embodied", "name_zh": "具身智能与机器人",
        "name_en": "Embodied AI & Robotics", "color": "#4ade80", "order": 7,
        "description": "操作模仿、动作生成、仿真与视觉语言动作模型",
    },
]

ERAS = [
    {"id": era_id, "label": f"{name} ({start}–{end})", "start": start, "end": end}
    for era_id, name, start, end in (
        ("dawn", "奠基期", 1948, 2011),
        ("dl_boom", "深度学习爆发", 2012, 2016),
        ("transformer", "Transformer 与规模化", 2017, 2021),
        ("llm_era", "大模型与对齐", 2022, 2024),
        ("agentic_world", "推理、Agentic RL 与世界模型", 2025, 2026),
    )
]
STATUSES = ("in_zotero_pdf", "in_zotero_meta", "local_file", "missing")
RESEARCH_COLLECTION_PREFIXES = (
    "LLM 科研路线｜",
    "动作重定向与模仿学习｜",
    "具身智能 2026/",
    "计算机视觉学习路线｜",
)

# Exact alternate titles and filenames, including short names unsafe for general
# prefix or substring matching. The build never reads the PDFs themselves.
ALIASES = {
    "shannon": ("shannon1948", "shannon 1948", "The Mathematical Theory of Communication"),
    "alvinn": ("alvinn", "NIPS-1988-alvinn-an-autonomous-land-vehicle-in-a-neural-network-Paper"),
    "sutton_barto": ("RLbook2020", "RLbook2018", "Reinforcement Learning: An Introduction (Second Edition)"),
    "alexnet": ("AlexNet",),
    "gan": ("Generative Adversarial Nets",),
    "attention_is_all_you_need": ("Transformer (Vaswani et al., 2017)",),
    "gpt1": ("GPT-1", "language_understanding_paper"),
    "gpt2": ("GPT-2",),
    "gpt3": ("GPT-3",),
    "instructgpt": ("InstructGPT",),
    "chinchilla": ("Chinchilla",),
    "latent_diffusion": ("Latent Diffusion Models", "LDM (Rombach et al., 2022)"),
    "act": ("ACT / ALOHA",),
    "pi0": (r"\pi_0", "π0", "Pi-Zero"),
    "dreamer": ("Dreamer", "Dream to Control"),
    "dreamerv2": ("DreamerV2",),
    "dreamerv3": ("DreamerV3", "Mastering Diverse Domains through World Models"),
    "td_mpc": ("TD-MPC",),
    "dreamzero": ("DreamZero", "NVIDIA DreamZero: World Action Models Are Zero-Shot Policies"),
    "open_x_embodiment": ("Open X-Embodiment: Robotic Learning Datasets and RT-X",),
    "distilled_feature_fields": ("Distilled Feature Fields Enable Few-Shot Manipulation",),
    "alphaedit": ("AlphaEdit: Null-Space Constrained Model Editing for Language Models",),
}

ARXIV_ID = re.compile(r"(\d{4}\.\d{4,5}|[a-z][a-z.-]*/\d{7})(?:v\d+)?", re.I)
PI_ZERO = re.compile(r"(?:\\pi|π|pi)[ _-]*\{?0\}?", re.I)
CONFERENCE = re.compile(r"^(?:NeurIPS|COLT|CVPR|ICCV|ECCV|ICML|ICLR|MICCAI|NAACL|ACL|UIST|CoRL|ICRA|COLM|Robotics:)")
JOURNAL = re.compile(
    r"^(?:Nature|Science|Bell System|Neural Computation|Psychological Review|Proceedings of the IEEE|"
    r"Machine Learning|ACM Transactions|Neurocomputing|JMLR|TMLR)"
)
LocalRecord = tuple[dict, Optional[str], set[str], set[str]]
MatchCandidate = tuple[int, dict]


def normalize_title(title: str) -> str:
    title = unicodedata.normalize("NFKC", title).casefold()
    title = PI_ZERO.sub("pi0", title)
    title = unicodedata.normalize("NFKD", title)
    title = "".join(char for char in title if not unicodedata.combining(char))
    # Straight and typographic apostrophes should agree with filenames where
    # the scanner dropped them entirely.
    title = title.replace("'", "").replace("’", "")
    return " ".join(re.findall(r"[^\W_]+", title))


def arxiv_id(value: str | None) -> str | None:
    match = ARXIV_ID.fullmatch((value or "").strip())
    return match[1].lower() if match else None


def title_keys(titles: list[str]) -> tuple[set[str], set[str]]:
    full = {normalize_title(title) for title in titles} - {""}
    main = {normalize_title(title.replace("：", ":").split(":", 1)[0]) for title in titles}
    return full, main - {""}


class LocalMatcher:
    def __init__(self, index: dict):
        self.zotero = [self._record(item, filename=False) for item in index["zotero_items"]]
        self.files = [self._record(item, filename=True) for item in index["local_files"]]

    @staticmethod
    def _record(item: dict, *, filename: bool) -> LocalRecord:
        titles = [item["title"]]
        if filename and item.get("local_path"):
            titles.append(Path(item["local_path"]).stem)
        full, main = title_keys(titles)
        return item, arxiv_id(item.get("arxiv_id")), full, main

    @staticmethod
    def _candidates(records: list[LocalRecord], paper: dict) -> Iterator[MatchCandidate]:
        target_arxiv = arxiv_id(paper["arxiv_id"])
        target_full, target_main = title_keys([paper["title"]])
        aliases = {normalize_title(title) for title in ALIASES.get(paper["id"], ())}
        long_main = {title for title in target_main if len(title) >= 18}
        for item, item_arxiv, full, main in records:
            if target_arxiv and item_arxiv:
                if item_arxiv != target_arxiv:
                    continue
                rank = 0
            elif target_full & full:
                rank = 1
            elif aliases & full:
                rank = 2
            elif long_main & main:
                rank = 3
            elif aliases & main:
                rank = 4
            else:
                continue
            yield rank, item

    @staticmethod
    def _match_score(candidate: MatchCandidate) -> tuple[bool, bool, int, bool, str]:
        rank, item = candidate
        in_research_collection = any(
            collection.startswith(RESEARCH_COLLECTION_PREFIXES)
            for collection in item.get("collections", ())
        )
        return (
            rank > 2, not item.get("has_pdf", False), rank, not in_research_collection,
            item.get("zotero_key") or item.get("local_path") or "",
        )

    def match(self, paper: dict) -> dict:
        zotero_candidates = list(self._candidates(self.zotero, paper))
        _, zotero = min(zotero_candidates, key=self._match_score, default=(None, {}))
        has_zotero_pdf = zotero.get("has_pdf", False)
        standalone = {}
        if not has_zotero_pdf:
            _, standalone = min(self._candidates(self.files, paper), key=self._match_score, default=(None, {}))

        # A preprint and its proceedings copy may appear in different collections.
        # Main-title matches can share a prefix while referring to different papers.
        collections = set(zotero.get("collections", ()))
        for rank, item in zotero_candidates:
            if rank <= 2:
                collections.update(item.get("collections", ()))

        if has_zotero_pdf:
            status = "in_zotero_pdf"
        elif standalone:
            # Keep the Zotero link even when the available PDF is elsewhere.
            status = "local_file"
        elif zotero:
            status = "in_zotero_meta"
        else:
            status = "missing"

        path_item = standalone or zotero or {}
        matched = zotero or standalone or {}
        return {
            "status": status,
            "zotero_key": zotero.get("zotero_key"),
            "zotero_url": zotero.get("zotero_url"),
            "zotero_collections": sorted(collections),
            "local_path": path_item.get("local_path"),
            "matched_title": matched.get("title"),
        }


def build_graph(index: dict) -> dict:
    domain_order = {domain["id"]: domain["order"] for domain in DOMAINS}
    catalog = sorted(PAPERS, key=lambda p: (p["year"], domain_order[p["domain"]], p["id"]))
    by_id = {paper["id"]: paper for paper in catalog}
    if len(by_id) != len(catalog):
        raise ValueError("Duplicate paper IDs in catalog")

    edges = []
    for paper in catalog:
        if paper["subtrack"] not in SUBTRACKS[paper["domain"]]:
            raise ValueError(f"Invalid subtrack of {paper['id']}: {paper['subtrack']}")
        if len(set(paper["parents"])) != len(paper["parents"]):
            raise ValueError(f"Duplicate parent of {paper['id']}")
        for parent_id in paper["parents"]:
            parent = by_id.get(parent_id)
            if parent is None or parent["year"] > paper["year"]:
                raise ValueError(f"Invalid parent {parent_id} of {paper['id']}")
            relation = "evolves" if parent["domain"] == paper["domain"] else "cross_domain"
            edges.append({"source": parent_id, "target": paper["id"], "relation": relation})
    tuple(TopologicalSorter({p["id"]: p["parents"] for p in catalog}).static_order())

    matcher = LocalMatcher(index)
    papers = [{**paper, "local": matcher.match(paper)} for paper in catalog]
    counts = Counter(paper["local"]["status"] for paper in papers)
    return {
        "meta": {
            "title": "AI 系统文献演进全景图 (1948–2026)",
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "total_papers": len(papers),
            "total_edges": len(edges),
            "local_stats": {status: counts[status] for status in STATUSES},
        },
        "domains": DOMAINS,
        "eras": ERAS,
        "papers": papers,
        "edges": edges,
    }


def build_markdown(graph: dict) -> str:
    counts = graph["meta"]["local_stats"]
    lines = [
        "# 待补齐的 AI 文献", "",
        f"待补全文献共 {counts['missing'] + counts['in_zotero_meta']} 项，其中 "
        f"{counts['missing']} 项未入库，{counts['in_zotero_meta']} 项已在 Zotero 中建档但缺少 PDF。", "",
    ]
    for domain in graph["domains"]:
        entries = [
            paper for paper in graph["papers"]
            if paper["domain"] == domain["id"] and paper["local"]["status"] in {"missing", "in_zotero_meta"}
        ]
        if not entries:
            continue
        lines.extend([f"## {domain['name_zh']}（{len(entries)} 项）", ""])
        for paper in entries:
            status = "Zotero 缺 PDF" if paper["local"]["status"] == "in_zotero_meta" else "未入库"
            lines.append(f"- **{paper['year']} · {paper['zh_title']}** · {status} · "
                         f"[{paper['title']}]({paper['url']})")
        lines.append("")
    return "\n".join(lines)


TEX_ESCAPE = str.maketrans({
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "&": r"\&",
    "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
})


def bib_entry(paper: dict) -> str:
    venue = paper["venue"]
    author = paper["authors"].translate(TEX_ESCAPE).replace("; ", " and ").removesuffix(" et al.")
    if paper["authors"].endswith(" et al."):
        author += " and others"
    elif author.endswith(" Team") or paper["authors"] in {"Anthropic", "OpenAI", "DeepSeek-AI", "Black Forest Labs"}:
        author = "{" + author + "}"

    if paper["id"] == "sutton_barto":
        entry_type, venue_field = "book", "publisher"
        venue = "MIT Press"
    elif CONFERENCE.match(venue):
        entry_type, venue_field = "inproceedings", "booktitle"
    elif JOURNAL.match(venue):
        entry_type, venue_field = "article", "journal"
    else:
        entry_type, venue_field = "misc", "howpublished"

    fields = {
        "title": "{" + paper["title"].translate(TEX_ESCAPE) + "}",
        "author": author,
        "year": str(paper["year"]),
        venue_field: venue.translate(TEX_ESCAPE),
        "url": paper["url"],
    }
    if paper["id"] == "sutton_barto":
        fields["edition"] = "2"
    if paper["arxiv_id"]:
        fields["eprint"] = paper["arxiv_id"]
        fields["archivePrefix"] = "arXiv"
    lines = [f"@{entry_type}{{{paper['id']},", *(f"  {key} = {{{value}}}," for key, value in fields.items()), "}"]
    return "\n".join(lines)


def build_bibtex(graph: dict) -> str:
    entries = [bib_entry(paper) for paper in graph["papers"] if paper["local"]["status"] == "missing"]
    return "\n\n".join(entries) + "\n" if entries else ""


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Build AI literature graph and acquisition lists.")
    parser.add_argument("--public", action="store_true", help="Build a sanitized public graph without local Zotero/file paths.")
    parser.add_argument("--output-graph", type=Path, default=ROOT / "data" / "merged_graph.json")
    parser.add_argument("--output-md", type=Path, default=ROOT / "dist" / "missing_papers.md")
    parser.add_argument("--output-bib", type=Path, default=ROOT / "dist" / "missing_papers.bib")
    args = parser.parse_args()

    local_index_path = ROOT / "data" / "local_index.json"
    if args.public or not local_index_path.exists():
        index = {"zotero_items": [], "local_files": []}
    else:
        index = json.loads(local_index_path.read_text(encoding="utf-8"))
    graph = build_graph(index)
    outputs = {
        args.output_graph: json.dumps(graph, ensure_ascii=False, indent=2) + "\n",
        args.output_md: build_markdown(graph),
        args.output_bib: build_bibtex(graph),
    }
    for path, content in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    stats = graph["meta"]["local_stats"]
    print(f"Built {len(graph['papers'])} papers and {len(graph['edges'])} edges. Local inventory: {stats}")


if __name__ == "__main__":
    main()
