#!/usr/bin/env python3
"""Download missing open-access/arXiv PDFs and sync all 164 AI Atlas papers into Zotero safely."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GRAPH_PATH = ROOT / "data" / "merged_graph.json"
PDF_CACHE = ROOT / "data" / "pdf_cache"
ZOTERO_DIR = Path.home() / "Zotero"
ZOTERO_DB = ZOTERO_DIR / "zotero.sqlite"
ZOTERO_STORAGE = ZOTERO_DIR / "storage"

ZOTERO_ALPHABET = "23456789ABCDEFGHIJKLMNPQRSTUVWXYZ"
ROOT_COLLECTION_NAME = "AI 系统文献演进全景（1948–2026）"

DIRECT_OPEN_PDFS = {
    "mdl_neural_nets": "https://www.cs.toronto.edu/~hinton/absps/colt93.pdf",
    "machine_super_intelligence": "https://www.vetta.org/documents/Machine_Super_Intelligence.pdf",
    "autonomous_machine_intelligence": "https://openreview.net/pdf?id=BZ5a1r-kVsf",
}

DOMAIN_SUBCOLLECTIONS = {
    "foundations": "01 基础理论与架构",
    "cv": "02 计算机视觉与多模态",
    "pretraining": "03 NLP、预训练与基座模型",
    "posttraining": "04 后训练、对齐与推理",
    "rl": "05 强化学习基石",
    "agents": "06 智能体与 Agentic RL",
    "world_models": "07 世界模型",
    "embodied": "08 具身智能与 VLA",
}
ILYA_COLLECTION_NAME = "⭐ Ilya Sutskever Top 30"
LANDMARK_COLLECTION_NAME = "🏆 核心里程碑（Landmark）"
BEST_PAPER_COLLECTION_NAME = "🏅 顶会获奖精选（Best Paper）"


def safe_filename(paper: dict) -> str:
    raw = f"{paper['year']}_{paper['short_title']}_{paper['id']}"
    cleaned = re.sub(r"[^A-Za-z0-9._\-\u4e00-\u9fff]+", "_", raw).strip("_")
    return f"{cleaned[:90]}.pdf"


def candidate_pdf_url(paper: dict) -> str | None:
    if paper["id"] in DIRECT_OPEN_PDFS:
        return DIRECT_OPEN_PDFS[paper["id"]]
    if paper.get("arxiv_id"):
        return f"https://arxiv.org/pdf/{paper['arxiv_id']}.pdf"
    url = paper.get("url") or ""
    if url.lower().endswith(".pdf"):
        return url
    return None


def is_valid_pdf(path: Path) -> bool:
    if not path.exists() or path.stat().st_size < 4096:
        return False
    try:
        with path.open("rb") as f:
            head = f.read(1024)
        return b"%PDF-" in head
    except OSError:
        return False


def download_one(paper: dict) -> tuple[str, str, str]:
    """Return (paper_id, status, detail)."""
    url = candidate_pdf_url(paper)
    if not url:
        return paper["id"], "skipped_no_open_pdf", ""
    PDF_CACHE.mkdir(parents=True, exist_ok=True)
    dest = PDF_CACHE / safe_filename(paper)
    if is_valid_pdf(dest):
        return paper["id"], "cached", str(dest)

    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AI-Literature-Atlas/1.0",
            "Accept": "application/pdf,*/*;q=0.8",
        },
    )
    last_err = ""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=35) as resp:
                data = resp.read()
            if len(data) < 4096 or b"%PDF-" not in data[:1024]:
                last_err = f"not a valid PDF ({len(data)} bytes)"
            else:
                tmp = dest.with_suffix(".pdf.part")
                tmp.write_bytes(data)
                tmp.replace(dest)
                return paper["id"], "downloaded", str(dest)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = str(exc)
        time.sleep(1.2 * (attempt + 1))
    return paper["id"], "failed", f"{url} -> {last_err}"


def run_downloads(papers: list[dict], max_workers: int = 5) -> dict[str, str]:
    targets = [p for p in papers if p["local"]["status"] in ("missing", "in_zotero_meta")]
    to_fetch = [p for p in targets if candidate_pdf_url(p)]
    print(f"Downloading missing PDFs: {len(to_fetch)} open/arXiv candidates (out of {len(targets)} needing PDF)...")
    results: dict[str, str] = {}
    stats = {"downloaded": 0, "cached": 0, "failed": 0, "skipped_no_open_pdf": 0}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = [pool.submit(download_one, p) for p in to_fetch]
        for fut in concurrent.futures.as_completed(futs):
            pid, st, detail = fut.result()
            stats[st] = stats.get(st, 0) + 1
            if st in ("downloaded", "cached"):
                results[pid] = detail
            elif st == "failed":
                print(f"  [WARN] {pid}: {detail}")
    print(f"PDF download summary: {stats}")
    return results


def zotero_is_running() -> bool:
    proc = subprocess.run(["pgrep", "-x", "zotero"], capture_output=True, text=True)
    return proc.returncode == 0


def gen_key(existing: set[str]) -> str:
    while True:
        key = "".join(random.choice(ZOTERO_ALPHABET) for _ in range(8))
        if key not in existing:
            existing.add(key)
            return key


def parse_authors(authors_str: str) -> list[tuple[str, str, int]]:
    """Return list of (firstName, lastName, fieldMode) tuples."""
    cleaned = re.sub(r"\s*\([^)]*\)\s*", "", authors_str).strip()
    cleaned = re.sub(r",?\s*et al\.?", "", cleaned, flags=re.I).strip()
    if not cleaned:
        return [("", "Unknown", 1)]
    parts = [p.strip() for p in re.split(r"\s*&\s*|,\s*and\s+|\s+and\s+|,\s*", cleaned) if p.strip()]
    out = []
    for part in parts[:6]:
        tokens = part.split()
        if len(tokens) == 1:
            out.append(("", part, 1))
        else:
            out.append((" ".join(tokens[:-1]), tokens[-1], 0))
    return out or [("", cleaned, 1)]


def choose_item_type(paper: dict) -> int:
    venue = (paper.get("venue") or "").lower()
    url = (paper.get("url") or "").lower()
    if paper.get("arxiv_id"):
        return 31  # preprint
    if any(k in venue for k in ("blog", "essay", "technical post", "announcement", "spec", "protocol", "annotated")):
        return 40  # webpage
    if any(k in url for k in ("blog", "openai.com/index", "anthropic.com", "colah.github.io", "karpathy.github.io", "blackforestlabs.ai", "nlp.seas.harvard.edu")):
        return 40  # webpage
    if any(k in venue for k in ("mit press", "book", "textbook", "thesis")):
        return 7  # book
    if any(k in venue for k in ("neurips", "nips", "icml", "iclr", "cvpr", "iccv", "eccv", "acl", "emnlp", "corl", "rss", "icra", "iros", "aaai", "colt")):
        return 11  # conferencePaper
    return 22  # journalArticle


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sync_to_zotero(papers: list[dict], pdf_map: dict[str, str], dry_run: bool = False) -> None:
    if zotero_is_running():
        raise RuntimeError("Zotero is currently running! Please quit Zotero before syncing zotero.sqlite.")
    if not ZOTERO_DB.exists():
        raise FileNotFoundError(f"Zotero DB not found at {ZOTERO_DB}")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = ZOTERO_DIR / f"zotero.sqlite.bak.ai_atlas_{ts}"
    if not dry_run:
        shutil.copy2(ZOTERO_DB, backup)
        print(f"Backed up Zotero DB -> {backup}")

    conn = sqlite3.connect(str(ZOTERO_DB))
    conn.execute("PRAGMA foreign_keys = ON")
    cur = conn.cursor()

    library_id = 1
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    # Existing keys
    cur.execute("SELECT key FROM items WHERE libraryID = ?", (library_id,))
    item_keys = {r[0] for r in cur.fetchall()}
    cur.execute("SELECT key FROM collections WHERE libraryID = ?", (library_id,))
    col_keys = {r[0] for r in cur.fetchall()}

    # Existing items by key -> itemID
    cur.execute("SELECT key, itemID FROM items WHERE libraryID = ?", (library_id,))
    key_to_itemid = {r[0]: r[1] for r in cur.fetchall()}

    # Existing PDF attachments per parentItemID
    cur.execute(
        """
        SELECT ia.parentItemID, i.key, ia.path
        FROM itemAttachments ia
        JOIN items i ON ia.itemID = i.itemID
        LEFT JOIN deletedItems d ON ia.itemID = d.itemID
        WHERE d.itemID IS NULL AND ia.parentItemID IS NOT NULL
        """
    )
    existing_pdf_parents: set[int] = set()
    for pid, akey, apath in cur.fetchall():
        if apath and apath.startswith("storage:"):
            fname = apath.split("storage:", 1)[1]
            if (ZOTERO_STORAGE / akey / fname).exists():
                existing_pdf_parents.add(pid)

    # Field name -> fieldID and valid fields per itemTypeID
    cur.execute("SELECT fieldName, fieldID FROM fields")
    field_ids = dict(cur.fetchall())
    valid_fields: dict[int, set[str]] = {}
    cur.execute(
        "SELECT itf.itemTypeID, f.fieldName FROM itemTypeFields itf JOIN fields f ON itf.fieldID = f.fieldID"
    )
    for tid, fname in cur.fetchall():
        valid_fields.setdefault(tid, set()).add(fname)

    # Helpers
    def get_or_create_collection(name: str, parent_id: int | None) -> int:
        if parent_id is None:
            cur.execute(
                "SELECT collectionID FROM collections WHERE libraryID=? AND collectionName=? AND parentCollectionID IS NULL",
                (library_id, name),
            )
        else:
            cur.execute(
                "SELECT collectionID FROM collections WHERE libraryID=? AND collectionName=? AND parentCollectionID=?",
                (library_id, name, parent_id),
            )
        row = cur.fetchone()
        if row:
            return row[0]
        ckey = gen_key(col_keys)
        cur.execute(
            """
            INSERT INTO collections (collectionName, parentCollectionID, clientDateModified, libraryID, key, version, synced, clientVersion)
            VALUES (?, ?, ?, ?, ?, 0, 0, 0)
            """,
            (name, parent_id, now_str, library_id, ckey),
        )
        return cur.lastrowid

    def get_or_create_value(val: str) -> int:
        cur.execute("SELECT valueID FROM itemDataValues WHERE value = ?", (val,))
        row = cur.fetchone()
        if row:
            return row[0]
        cur.execute("INSERT INTO itemDataValues (value) VALUES (?)", (val,))
        return cur.lastrowid

    def set_item_field(item_id: int, item_type_id: int, fname: str, val: str | None) -> None:
        if not val or fname not in valid_fields.get(item_type_id, set()):
            return
        fid = field_ids.get(fname)
        if not fid:
            return
        vid = get_or_create_value(str(val))
        cur.execute("INSERT OR REPLACE INTO itemData (itemID, fieldID, valueID) VALUES (?, ?, ?)", (item_id, fid, vid))

    def get_or_create_creator(first: str, last: str, mode: int) -> int:
        cur.execute(
            "SELECT creatorID FROM creators WHERE firstName = ? AND lastName = ? AND fieldMode = ?",
            (first, last, mode),
        )
        row = cur.fetchone()
        if row:
            return row[0]
        cur.execute(
            "INSERT INTO creators (firstName, lastName, fieldMode) VALUES (?, ?, ?)",
            (first, last, mode),
        )
        return cur.lastrowid

    def add_tag(item_id: int, tag_name: str) -> None:
        cur.execute("SELECT tagID FROM tags WHERE name = ?", (tag_name,))
        row = cur.fetchone()
        if row:
            tag_id = row[0]
        else:
            cur.execute("INSERT INTO tags (name) VALUES (?)", (tag_name,))
            tag_id = cur.lastrowid
        cur.execute("INSERT OR IGNORE INTO itemTags (itemID, tagID, type) VALUES (?, ?, 0)", (item_id, tag_id))

    def link_collection(col_id: int, item_id: int) -> None:
        cur.execute("SELECT 1 FROM collectionItems WHERE collectionID=? AND itemID=?", (col_id, item_id))
        if cur.fetchone():
            return
        cur.execute("SELECT COALESCE(MAX(orderIndex), -1) + 1 FROM collectionItems WHERE collectionID=?", (col_id,))
        next_idx = cur.fetchone()[0]
        cur.execute(
            "INSERT INTO collectionItems (collectionID, itemID, orderIndex) VALUES (?, ?, ?)",
            (col_id, item_id, next_idx),
        )

    def attach_pdf(parent_item_id: int, pdf_src: Path, title_label: str) -> bool:
        if parent_item_id in existing_pdf_parents or not is_valid_pdf(pdf_src):
            return False
        akey = gen_key(item_keys)
        dest_dir = ZOTERO_STORAGE / akey
        dest_name = pdf_src.name
        if not dry_run:
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_file = dest_dir / dest_name
            shutil.copy2(pdf_src, dest_file)
            mtime_ms = int(dest_file.stat().st_mtime * 1000)
            fhash = md5_file(dest_file)
        else:
            mtime_ms = int(time.time() * 1000)
            fhash = "dryrun"

        cur.execute(
            """
            INSERT INTO items (itemTypeID, dateAdded, dateModified, clientDateModified, libraryID, key, version, synced, clientVersion)
            VALUES (3, ?, ?, ?, ?, ?, 0, 0, 0)
            """,
            (now_str, now_str, now_str, library_id, akey),
        )
        att_id = cur.lastrowid
        cur.execute(
            """
            INSERT INTO itemAttachments (itemID, parentItemID, linkMode, contentType, charsetID, path, syncState, storageModTime, storageHash)
            VALUES (?, ?, 0, 'application/pdf', NULL, ?, 0, ?, ?)
            """,
            (att_id, parent_item_id, f"storage:{dest_name}", mtime_ms, fhash),
        )
        set_item_field(att_id, 3, "title", f"{title_label} (PDF)")
        existing_pdf_parents.add(parent_item_id)
        return True

    # Create collection tree
    root_col = get_or_create_collection(ROOT_COLLECTION_NAME, None)
    domain_cols = {
        did: get_or_create_collection(cname, root_col)
        for did, cname in DOMAIN_SUBCOLLECTIONS.items()
    }
    ilya_col = get_or_create_collection(ILYA_COLLECTION_NAME, root_col)
    landmark_col = get_or_create_collection(LANDMARK_COLLECTION_NAME, root_col)
    best_paper_col = get_or_create_collection(BEST_PAPER_COLLECTION_NAME, root_col)

    counters = {
        "reused_existing_zotero": 0,
        "created_new_items": 0,
        "attached_downloaded_pdf": 0,
        "attached_local_pdf": 0,
        "still_no_pdf": 0,
    }

    for p in papers:
        local = p["local"]
        zkey = local.get("zotero_key")
        item_id = key_to_itemid.get(zkey) if zkey else None

        if item_id is not None:
            counters["reused_existing_zotero"] += 1
        else:
            tid = choose_item_type(p)
            new_key = gen_key(item_keys)
            cur.execute(
                """
                INSERT INTO items (itemTypeID, dateAdded, dateModified, clientDateModified, libraryID, key, version, synced, clientVersion)
                VALUES (?, ?, ?, ?, ?, ?, 0, 0, 0)
                """,
                (tid, now_str, now_str, now_str, library_id, new_key),
            )
            item_id = cur.lastrowid
            key_to_itemid[new_key] = item_id
            counters["created_new_items"] += 1

            abstract = f"【{p['zh_title']}】\n{p['summary_zh']}\n\n核心贡献：{p['key_contribution']}"
            set_item_field(item_id, tid, "title", p["title"])
            set_item_field(item_id, tid, "shortTitle", p["short_title"])
            set_item_field(item_id, tid, "date", str(p["year"]))
            set_item_field(item_id, tid, "url", p.get("url"))
            set_item_field(item_id, tid, "abstractNote", abstract)
            if p.get("arxiv_id"):
                set_item_field(item_id, tid, "repository", "arXiv")
                set_item_field(item_id, tid, "archiveID", f"arXiv:{p['arxiv_id']}")
                set_item_field(item_id, tid, "extra", f"arXiv:{p['arxiv_id']} | Venue: {p['venue']}")
            else:
                set_item_field(item_id, tid, "extra", f"Venue: {p['venue']}")
            if tid == 22:
                set_item_field(item_id, tid, "publicationTitle", p["venue"])
            elif tid == 11:
                set_item_field(item_id, tid, "proceedingsTitle", p["venue"])
            elif tid == 40:
                set_item_field(item_id, tid, "websiteTitle", p["venue"])

            for order_idx, (fn, ln, mode) in enumerate(parse_authors(p["authors"])):
                cid = get_or_create_creator(fn, ln, mode)
                cur.execute(
                    "INSERT OR IGNORE INTO itemCreators (itemID, creatorID, creatorTypeID, orderIndex) VALUES (?, ?, 10, ?)",
                    (item_id, cid, order_idx),
                )

        # Attach PDF if not already attached
        if item_id not in existing_pdf_parents:
            if local.get("status") == "local_file" and local.get("local_path"):
                if attach_pdf(item_id, Path(local["local_path"]), p["short_title"]):
                    counters["attached_local_pdf"] += 1
            elif p["id"] in pdf_map:
                if attach_pdf(item_id, Path(pdf_map[p["id"]]), p["short_title"]):
                    counters["attached_downloaded_pdf"] += 1
            else:
                counters["still_no_pdf"] += 1

        # Link to collections & tags
        link_collection(domain_cols[p["domain"]], item_id)
        if "Ilya 30" in p.get("lists", []):
            link_collection(ilya_col, item_id)
            add_tag(item_id, "Ilya-30")
        if p.get("tier") == "landmark":
            link_collection(landmark_col, item_id)
            add_tag(item_id, "AI-Milestone")
        if any(re.search(r"best paper|outstanding|test-of-time", x, re.I) for x in p.get("lists", [])):
            link_collection(best_paper_col, item_id)
            add_tag(item_id, "Best-Paper")
        if p.get("subtrack"):
            add_tag(item_id, p["subtrack"])
        add_tag(item_id, "AI-Atlas")

    if dry_run:
        conn.rollback()
        print("Dry-run rolled back cleanly:", counters)
    else:
        conn.commit()
        cur.execute("PRAGMA integrity_check")
        ic = cur.fetchall()
        cur.execute("PRAGMA foreign_key_check")
        fk = cur.fetchall()
        conn.close()
        if ic != [("ok",)] or fk:
            shutil.copy2(backup, ZOTERO_DB)
            raise RuntimeError(f"Integrity check failed ({ic}, {fk}); restored backup {backup}")
        print("Zotero sync COMMITTED and passed integrity_check + foreign_key_check!")
        print("Sync counters:", counters)


def main() -> None:
    parser = argparse.ArgumentParser(description="Download missing open/arXiv PDFs and sync AI Atlas to Zotero.")
    parser.add_argument("--download-only", action="store_true", help="Only download missing PDFs to cache.")
    parser.add_argument("--skip-download", action="store_true", help="Skip downloading and only use cached PDFs.")
    parser.add_argument("--dry-run", action="store_true", help="Test Zotero sync without committing.")
    args = parser.parse_args()

    graph = json.loads(GRAPH_PATH.read_text(encoding="utf-8"))
    papers = graph["papers"]

    pdf_map: dict[str, str] = {}
    if not args.skip_download:
        pdf_map = run_downloads(papers)
    else:
        for p in papers:
            cand = PDF_CACHE / safe_filename(p)
            if is_valid_pdf(cand):
                pdf_map[p["id"]] = str(cand)

    if args.download_only:
        return

    sync_to_zotero(papers, pdf_map, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
