#!/usr/bin/env python3
"""Scan local Zotero SQLite database and local paper folders without modifying Zotero."""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "data" / "local_index.json"
ZOTERO_DIR = Path.home() / "Zotero"
ZOTERO_DB = ZOTERO_DIR / "zotero.sqlite"
ZOTERO_STORAGE = ZOTERO_DIR / "storage"

LOCAL_SCAN_DIRS = [
    Path.home() / "Papers",
    Path.home() / "Documents" / "Papers",
    Path.home() / "Desktop",
]

ARXIV_RE = re.compile(r"(\d{4}\.\d{4,5})(?:v\d+)?")


def normalize_title(text: str) -> str:
    text = text.lower()
    text = re.sub(r"\\pi[_ ]?0", "pi0", text)
    text = re.sub(r"π[_ ]?0", "pi0", text)
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def extract_arxiv_id(*values: str) -> str | None:
    for v in values:
        if not v:
            continue
        m = ARXIV_RE.search(v)
        if m:
            return m.group(1)
    return None


def scan_zotero() -> list[dict]:
    if not ZOTERO_DB.exists():
        return []
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_db = Path(tmpdir) / "zotero_copy.sqlite"
        shutil.copy2(ZOTERO_DB, tmp_db)
        conn = sqlite3.connect(str(tmp_db))
        cur = conn.cursor()

        cur.execute("SELECT collectionID, collectionName, parentCollectionID FROM collections")
        col_map = {r[0]: {"name": r[1], "parent": r[2]} for r in cur.fetchall()}

        cur.execute(
            """
            SELECT i.itemID, i.key, it.typeName
            FROM items i
            JOIN itemTypes it ON i.itemTypeID = it.itemTypeID
            LEFT JOIN deletedItems d ON i.itemID = d.itemID
            WHERE d.itemID IS NULL AND it.typeName NOT IN ('attachment', 'note', 'annotation')
            """
        )
        items: dict[int, dict] = {}
        for item_id, key, type_name in cur.fetchall():
            items[item_id] = {
                "item_id": item_id,
                "zotero_key": key,
                "type": type_name,
                "fields": {},
                "collections": [],
                "attachments": [],
            }

        cur.execute(
            """
            SELECT id.itemID, f.fieldName, iv.value
            FROM itemData id
            JOIN fields f ON id.fieldID = f.fieldID
            JOIN itemDataValues iv ON id.valueID = iv.valueID
            """
        )
        for item_id, fname, val in cur.fetchall():
            if item_id in items:
                items[item_id]["fields"][fname] = val

        cur.execute("SELECT itemID, collectionID FROM collectionItems")
        for item_id, cid in cur.fetchall():
            if item_id in items and cid in col_map:
                cname = col_map[cid]["name"]
                if cname not in items[item_id]["collections"]:
                    items[item_id]["collections"].append(cname)

        cur.execute(
            """
            SELECT ia.parentItemID, i.key, ia.path, ia.contentType
            FROM itemAttachments ia
            JOIN items i ON ia.itemID = i.itemID
            LEFT JOIN deletedItems d ON ia.itemID = d.itemID
            WHERE d.itemID IS NULL AND ia.parentItemID IS NOT NULL
            """
        )
        for pid, akey, apath, ctype in cur.fetchall():
            if pid not in items:
                continue
            resolved = None
            if apath and apath.startswith("storage:"):
                fname = apath.split("storage:", 1)[1]
                cand = ZOTERO_STORAGE / akey / fname
                if cand.exists():
                    resolved = str(cand)
            elif apath and os.path.exists(apath):
                resolved = apath
            is_pdf = (ctype == "application/pdf") or (bool(apath) and apath.lower().endswith(".pdf"))
            items[pid]["attachments"].append(
                {"key": akey, "path": apath, "resolved_path": resolved, "is_pdf": is_pdf}
            )
        conn.close()

    results = []
    for it in items.values():
        fields = it["fields"]
        title = fields.get("title", "").strip()
        if not title:
            continue
        url = fields.get("url", "")
        extra = fields.get("extra", "")
        doi = fields.get("DOI", "")
        pdf_paths = [a["resolved_path"] for a in it["attachments"] if a["is_pdf"] and a["resolved_path"]]
        has_pdf = len(pdf_paths) > 0
        arxiv_id = extract_arxiv_id(url, extra, doi, *(a.get("path") or "" for a in it["attachments"]))
        results.append(
            {
                "source": "zotero",
                "title": title,
                "norm_title": normalize_title(title),
                "year": (fields.get("date", "")[:4] if fields.get("date") else ""),
                "zotero_key": it["zotero_key"],
                "zotero_url": f"zotero://select/library/items/{it['zotero_key']}",
                "collections": it["collections"],
                "has_pdf": has_pdf,
                "local_path": pdf_paths[0] if pdf_paths else None,
                "url": url,
                "arxiv_id": arxiv_id,
            }
        )
    return results


def scan_local_files() -> list[dict]:
    results = []
    seen = set()
    for base in LOCAL_SCAN_DIRS:
        if not base.exists():
            continue
        for root, dirs, files in os.walk(base):
            # Skip noisy or irrelevant folders
            dirs[:] = [
                d
                for d in dirs
                if not d.startswith(".")
                and d not in {"node_modules", "__pycache__", ".venv", "venv"}
            ]
            for fn in files:
                if not fn.lower().endswith(".pdf"):
                    continue
                full = str(Path(root) / fn)
                if full in seen:
                    continue
                seen.add(full)
                stem = Path(fn).stem
                results.append(
                    {
                        "source": "local_file",
                        "title": stem,
                        "norm_title": normalize_title(stem),
                        "local_path": full,
                        "arxiv_id": extract_arxiv_id(fn),
                    }
                )
    return results


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    zotero_items = scan_zotero()
    local_files = scan_local_files()
    payload = {
        "zotero_count": len(zotero_items),
        "zotero_pdf_count": sum(1 for x in zotero_items if x["has_pdf"]),
        "local_file_count": len(local_files),
        "zotero_items": zotero_items,
        "local_files": local_files,
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"Indexed {payload['zotero_count']} Zotero items "
        f"({payload['zotero_pdf_count']} with local PDF) and {payload['local_file_count']} local PDFs -> {OUT_PATH}"
    )


if __name__ == "__main__":
    main()
