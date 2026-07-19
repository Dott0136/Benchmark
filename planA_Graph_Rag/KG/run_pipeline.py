#!/usr/bin/env python3
"""
Full KG pipeline: iterate all doc folders under Documents/, extract 5 JSON types
per master_pipeline.md, normalize synonyms, merge into global_db_v3 with _v3 suffix.
"""
import json
import re
import os
import sys
import copy
from pathlib import Path

DOCS_DIR = Path("/app/chenlongbin/QA_generate/Documents")
OUTPUT_DIR = Path("/app/chenlongbin/QA_generate/Graph_Rag/KG")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ── Synonym normalization ──
SYNONYM_MAP = {
    "主被保人": "主被保险人",
    "投保人": "主被保险人",  # when referring to 被保人, apply contextually
    "配偶": "附属被保险人",
    "子女": "附属被保险人",
    "新生儿": "附属被保险人",
    "连带被保人": "附属被保险人",
    "MSH International": "MSH INTERNATIONAL",
    "msh international": "MSH INTERNATIONAL",
    "MSH China": "MSH CHINA",
    "msh china": "MSH CHINA",
    "预授权": "事先授权",
    "事先授权": "事先授权",
    "起付线": "免赔额",
    "免赔额": "免赔额",
}

# Keys that can refer to entities (controlled vocabulary)
ENTITY_REF_KEYS = {"entity_name", "head", "tail", "term_A", "term_B"}

# ── Block parsing ──
def parse_sections(folder):
    """Read all .md files in sections/, return ordered list of block dicts."""
    sec_dir = folder / "sections"
    if not sec_dir.exists():
        return []
    blocks = []
    md_files = sorted(sec_dir.glob("*.md"), key=lambda p: p.name)
    for mf in md_files:
        if mf.name.endswith(".feat"):
            continue
        lines = mf.read_text(encoding="utf-8").splitlines()
        i = 0
        current_h = None
        current_lines = []
        current_start = 0

        def flush():
            nonlocal current_h, current_lines, current_start
            if current_h and current_lines:
                text = "\n".join(current_lines).strip()
                block_type = "heading" if not text else "text"
                tables = _extract_tables(current_lines)
                lists = _extract_lists(current_lines)
                blocks.append({
                    "heading": current_h,
                    "text": text,
                    "type": block_type,
                    "tables": tables,
                    "lists": lists,
                    "source_file": mf.name,
                    "start_line": current_start,
                })
            current_h = None
            current_lines = []

        while i < len(lines):
            line = lines[i]
            hm = re.match(r'^(#{1,4})\s+(.+)', line)
            if hm:
                flush()
                current_h = hm.group(2).strip()
                current_start = i
                current_lines = []
            else:
                current_lines.append(line)
            i += 1
        flush()
    return blocks


def _extract_tables(lines):
    """Extract markdown tables with their preceding heading line."""
    tables = []
    i = 0
    while i < len(lines):
        if re.match(r'^\|', lines[i]):
            start = i
            table_lines = []
            while i < len(lines) and re.match(r'^\|', lines[i]):
                table_lines.append(lines[i])
                i += 1
            # Get preceding line as title if exists
            title = ""
            if start > 0:
                prev = lines[start - 1].strip()
                if prev and not prev.startswith("|"):
                    title = prev
            tables.append({"title": title, "rows": table_lines, "start": start})
        else:
            i += 1
    return tables


def _extract_lists(lines):
    """Extract bulleted/numbered list items with their parent heading context."""
    items = []
    i = 0
    parent_heading = None
    while i < len(lines):
        hm = re.match(r'^(#{1,4})\s+(.+)', lines[i])
        if hm:
            parent_heading = hm.group(2).strip()
        lm = re.match(r'^[-*]\s+(.+)', lines[i])
        if lm:
            items.append({"text": lm.group(1).strip(), "parent": parent_heading, "line": i})
        i += 1
    return items


# ── Page/block extraction from text ──
def extract_page_block(text):
    """Extract [page_X: block_Y] from text."""
    m = re.search(r'\[page_\S+:\s*block_\S+\]', text)
    return m.group(0) if m else ""


# ── Step 1: Entity extraction ──
def extract_entities(blocks, doc_name):
    entities = []
    seen = set()

    def add(name, etype, src):
        key = (name, etype)
        if key in seen:
            return
        seen.add(key)
        entities.append({
            "name": name,
            "type": etype,
            "source_chunk": src,
            "source_doc": doc_name,
        })

    # Document-level entity
    add(doc_name, "文档/来源", "")

    for b in blocks:
        heading = b.get("heading", "")
        text = b.get("text", "")
        btype = b.get("type", "")
        src = extract_page_block(text) or extract_page_block(heading) or ""

        # Chapter/Section entity (always)
        if heading:
            sec_name = f"{doc_name}_{heading}"
            add(sec_name, "章节/区块", src)

        # Table titles → 附件 (table black-box rule)
        for t in b.get("tables", []):
            if t["title"]:
                att_name = f"{doc_name}_{t['title']}"
                add(att_name, "附件", src)

        # Product names from specific patterns
        for lm in b.get("lists", []):
            lt = lm["text"]
            pb = extract_page_block(lt)
            # Product name detection
            if any(kw in lt for kw in ["MSH精选", "全球医疗保险", "保险计划名称"]):
                clean = re.sub(r'\s*\[page.*?\]\s*', '', lt).strip()
                clean = clean.replace("**", "").replace("：", "").replace("-", "").strip()
                if clean and len(clean) < 60 and any(kw in clean for kw in ["MSH", "保险", "计划"]):
                    add(clean, "产品", pb or src)

        # Responsibility items from list sub-items (under 核心规则详解)
        if "核心规则" in heading or "责任" in heading:
            for lm in b.get("lists", []):
                lt = lm["text"]
                pb = extract_page_block(lt)
                # Skip pure numeric/descriptive items
                if re.match(r'^[\d,]+元', lt) or lt.startswith("限") or lt.startswith("单位"):
                    continue
                # If it's a meaningful business object
                if len(lt) > 2 and len(lt) < 100:
                    clean_name = re.sub(r'\s*\[page.*?\]\s*', '', lt).strip()
                    clean_name = re.sub(r'：.*', '', clean_name).strip()
                    if clean_name and len(clean_name) < 50:
                        add(clean_name, "责任", pb or src)

    return entities


# ── Step 2: Attribute extraction ──
def extract_attributes(blocks, doc_name, entities):
    attributes = []
    entity_names = {e["name"] for e in entities}

    def add(entity_name, attr_name, value, src):
        if entity_name not in entity_names:
            return
        attributes.append({
            "entity_name": entity_name,
            "attribute_name": attr_name,
            "value": value,
            "source_chunk": src,
            "source_doc": doc_name,
        })

    for b in blocks:
        heading = b.get("heading", "")
        text = b.get("text", "")
        src = extract_page_block(text) or extract_page_block(heading) or ""

        sec_name = f"{doc_name}_{heading}" if heading else None

        # Business summary → attribute on document entity
        if "业务摘要" in heading:
            add(doc_name, "章节描述", text[:200], src)

        # Table → dual attributes on the 附件 entity
        for t in b.get("tables", []):
            if t["title"]:
                att_name = f"{doc_name}_{t['title']}"
                if att_name in entity_names:
                    desc = f"保险费率/福利查表参考，包含{len(t['rows'])}行数据"
                    add(att_name, "表格描述与查表大纲", desc, src)
                    data_preview = " | ".join(row.strip() for row in t["rows"][:3])
                    add(att_name, "完整表格数据", data_preview, src)

        # Section description
        if sec_name and sec_name in entity_names and text:
            summary = text[:150].strip()
            if summary and "业务摘要" in heading:
                add(sec_name, "章节描述", summary, src)

        # Key-value pairs from list items
        if "核心规则" in heading:
            for lm in b.get("lists", []):
                lt = lm["text"]
                pb = extract_page_block(lt)
                if "：" in lt or ":" in lt:
                    parts = re.split(r'[：:]', lt, 1)
                    if len(parts) == 2:
                        key = parts[0].strip().replace("**", "")
                        val = parts[1].strip()
                        if key and val and sec_name and sec_name in entity_names:
                            add(sec_name, key, val, pb or src)

    return attributes


# ── Step 3: Concept extraction ──
def extract_concepts(blocks, doc_name, entities):
    concepts = []
    entity_names = {e["name"] for e in entities}

    for b in blocks:
        heading = b.get("heading", "")
        text = b.get("text", "")
        src = extract_page_block(text) or extract_page_block(heading) or ""

        # Only from 核心实体解释 sections
        if "核心实体解释" not in heading:
            continue

        # Parse definition items
        for lm in b.get("lists", []):
            lt = lm["text"]
            pb = extract_page_block(lt)
            dm = re.match(r'\*\*(.+?)\*\*[:：]\s*(.+)', lt)
            if dm:
                term = dm.group(1).strip()
                definition = dm.group(2).strip()
                # Find related entities
                related = []
                for en in entity_names:
                    if term in en or en in term:
                        related.append(en)
                concepts.append({
                    "term": term,
                    "definition": definition,
                    "related_entities": related[:5],
                    "source_chunk": pb or src,
                    "source_doc": doc_name,
                })

    return concepts


# ── Step 4: Relation extraction ──
def extract_relations(blocks, doc_name, entities, concepts):
    relations = []
    entity_names = {e["name"] for e in entities}
    concept_terms = {c["term"] for c in concepts}
    # All valid targets
    all_terms = entity_names | concept_terms

    def add(head, rel_type, tail, src):
        if head not in all_terms or tail not in all_terms:
            return
        relations.append({
            "head": head,
            "type": rel_type,
            "tail": tail,
            "source_chunk": src,
            "source_doc": doc_name,
        })

    for b in blocks:
        heading = b.get("heading", "")
        text = b.get("text", "")
        src = extract_page_block(text) or extract_page_block(heading) or ""

        sec_name = f"{doc_name}_{heading}" if heading else None

        # sub_section_of: section → document
        if sec_name and sec_name in entity_names:
            add(sec_name, "sub_section_of", doc_name, src)

        # extracted_from: section → document
        if sec_name and sec_name in entity_names:
            add(sec_name, "extracted_from", doc_name, src)

        # anchored_in: table 附件 → section
        for t in b.get("tables", []):
            if t["title"]:
                att_name = f"{doc_name}_{t['title']}"
                if att_name in entity_names and sec_name:
                    add(att_name, "anchored_in", sec_name, src)

        # references_attachment: section → table 附件
        for t in b.get("tables", []):
            if t["title"]:
                att_name = f"{doc_name}_{t['title']}"
                if att_name in entity_names and sec_name:
                    add(sec_name, "references_attachment", att_name, src)

        # issues_product: document → product entities
        if "计划书" in doc_name or "投保单" in doc_name:
            for e in entities:
                if e["type"] == "产品":
                    add(doc_name, "issues_product", e["name"], e.get("source_chunk", ""))

    # Fix orphans: connect 责任 entities to their parent section
    for e in entities:
        if e["type"] == "责任":
            # Find the section it belongs to
            connected = False
            for r in relations:
                if r["head"] == e["name"] or r["tail"] == e["name"]:
                    connected = True
                    break
            if not connected:
                # Connect to document
                add(e["name"], "restricted_by", doc_name, e.get("source_chunk", ""))

    return relations


# ── Step 5: Comparison extraction ──
def extract_comparisons(blocks, doc_name, entities):
    comparisons = []
    entity_names = {e["name"] for e in entities}

    for b in blocks:
        heading = b.get("heading", "")
        text = b.get("text", "")
        src = extract_page_block(text) or extract_page_block(heading) or ""

        # Only from 例外与限制条件 or FAQ sections (non-table text)
        if "例外" not in heading and "FAQ" not in heading:
            continue

        # Skip "未涉及" placeholder
        if "未涉及" in text:
            continue

        for lm in b.get("lists", []):
            lt = lm["text"]
            pb = extract_page_block(lt)
            # Look for comparison/contrast patterns
            if any(kw in lt for kw in ["不同", "区别", "对比", "vs", " versus ", "而非", "但是", "但", "除外"]):
                comparisons.append({
                    "term_A": doc_name,
                    "term_B": doc_name,
                    "comparison": lt,
                    "source_chunk": pb or src,
                    "source_doc": doc_name,
                })

    return comparisons


# ── Synonym normalization ──
def normalize_value(val):
    """Apply synonym mapping to a single string value."""
    if not isinstance(val, str):
        return val
    result = val
    for old, new in SYNONYM_MAP.items():
        if old != new:  # skip identity mappings
            result = result.replace(old, new)
    return result


def normalize_name(name):
    """Apply synonym mapping to an entity/relation name.
    Only matches the non-prefix portion."""
    # Try to find the base name after prefix
    parts = name.split("_", 1)
    if len(parts) == 2:
        prefix, base = parts
        new_base = normalize_value(base)
        return f"{prefix}_{new_base}"
    return normalize_value(name)


def cascade_replace(data_list, key, synonym_dict):
    """Replace values in a specific key across all items."""
    for item in data_list:
        if key in item and isinstance(item[key], str):
            item[key] = normalize_value(item[key])


def normalize_all(entities, attributes, concepts, relations, comparisons):
    """Apply synonym normalization cascade."""
    # Step 1: Normalize entity names
    name_map = {}
    for e in entities:
        old_name = e["name"]
        new_name = normalize_name(old_name)
        if new_name != old_name:
            name_map[old_name] = new_name
        e["name"] = new_name

    # Step 2: Cascade replace in all files
    for a in attributes:
        a["entity_name"] = name_map.get(a["entity_name"], a["entity_name"])
        a["value"] = normalize_value(a["value"])
        a["attribute_name"] = normalize_value(a["attribute_name"])

    for c in concepts:
        c["term"] = normalize_value(c["term"])
        c["definition"] = normalize_value(c["definition"])
        c["related_entities"] = [
            name_map.get(e, e) for e in c["related_entities"]
        ]

    for r in relations:
        r["head"] = name_map.get(r["head"], r["head"])
        r["tail"] = name_map.get(r["tail"], r["tail"])
        r["type"] = normalize_value(r["type"])

    for co in comparisons:
        co["term_A"] = name_map.get(co["term_A"], co["term_A"])
        co["term_B"] = name_map.get(co["term_B"], co["term_B"])
        co["comparison"] = normalize_value(co["comparison"])


# ── Global merging ──
def load_global(path):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return []


def save_global(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def merge_entities(global_data, new_data):
    seen = {e["name"] for e in global_data}
    for e in new_data:
        if e["name"] not in seen:
            global_data.append(e)
            seen.add(e["name"])
    return global_data


def merge_concepts(global_data, new_data):
    """罗生门保留原则: if term exists, make definition an array."""
    term_map = {}
    for c in global_data:
        term_map[c["term"]] = c

    for nc in new_data:
        term = nc["term"]
        if term not in term_map:
            global_data.append(nc)
            term_map[term] = nc
        else:
            existing = term_map[term]
            # If existing definition is already an array
            if isinstance(existing.get("definition"), list):
                existing["definition"].append({
                    "definition": nc["definition"],
                    "source_doc": nc["source_doc"],
                })
            else:
                # Convert to array
                existing["definition"] = [
                    {
                        "definition": existing["definition"],
                        "source_doc": existing.get("source_doc", ""),
                    },
                    {
                        "definition": nc["definition"],
                        "source_doc": nc["source_doc"],
                    },
                ]
            # Merge related_entities
            existing_set = set(existing.get("related_entities", []))
            existing_set.update(nc.get("related_entities", []))
            existing["related_entities"] = list(existing_set)
    return global_data


def merge_append(global_data, new_data):
    global_data.extend(new_data)
    return global_data


# ── Main pipeline ──
def run():
    doc_folders = sorted([
        d for d in DOCS_DIR.iterdir() if d.is_dir()
    ])
    print(f"Found {len(doc_folders)} document folders:")
    for df in doc_folders:
        print(f"  - {df.name}")
    print()

    # Load or init global data
    global_entities = load_global(OUTPUT_DIR / "global_entities_v3.json")
    global_attributes = load_global(OUTPUT_DIR / "global_attributes_v3.json")
    global_concepts = load_global(OUTPUT_DIR / "global_concepts_v3.json")
    global_relations = load_global(OUTPUT_DIR / "global_relations_v3.json")
    global_comparisons = load_global(OUTPUT_DIR / "global_comparisons_v3.json")

    # If files don't exist yet, start fresh
    if not global_entities:
        global_entities = []
    if not global_attributes:
        global_attributes = []
    if not global_concepts:
        global_concepts = []
    if not global_relations:
        global_relations = []
    if not global_comparisons:
        global_comparisons = []

    for doc_folder in doc_folders:
        doc_name = doc_folder.name
        print(f"\n{'='*60}")
        print(f"Processing: {doc_name}")
        print(f"{'='*60}")

        # Parse sections
        blocks = parse_sections(doc_folder)
        if not blocks:
            print(f"  WARNING: No sections found in {doc_name}, skipping.")
            continue
        print(f"  Parsed {len(blocks)} blocks")

        # Step 1: Extract entities
        entities = extract_entities(blocks, doc_name)
        print(f"  Extracted {len(entities)} entities")

        # Step 2: Extract attributes
        attributes = extract_attributes(blocks, doc_name, entities)
        print(f"  Extracted {len(attributes)} attributes")

        # Step 3: Extract concepts
        concepts = extract_concepts(blocks, doc_name, entities)
        print(f"  Extracted {len(concepts)} concepts")

        # Step 4: Extract relations
        relations = extract_relations(blocks, doc_name, entities, concepts)
        print(f"  Extracted {len(relations)} relations")

        # Step 5: Extract comparisons
        comparisons = extract_comparisons(blocks, doc_name, entities)
        print(f"  Extracted {len(comparisons)} comparisons")

        # Write temp files
        temp_dir = doc_folder
        (temp_dir / "temp_entities.json").write_text(
            json.dumps(entities, ensure_ascii=False, indent=2), encoding="utf-8")
        (temp_dir / "temp_attributes.json").write_text(
            json.dumps(attributes, ensure_ascii=False, indent=2), encoding="utf-8")
        (temp_dir / "temp_concepts.json").write_text(
            json.dumps(concepts, ensure_ascii=False, indent=2), encoding="utf-8")
        (temp_dir / "temp_relations.json").write_text(
            json.dumps(relations, ensure_ascii=False, indent=2), encoding="utf-8")
        (temp_dir / "temp_comparisons.json").write_text(
            json.dumps(comparisons, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  Wrote temp_*.json")

        # Normalization (synonym cascade)
        normalize_all(entities, attributes, concepts, relations, comparisons)
        print(f"  Applied synonym normalization")

        # Global merge
        global_entities = merge_entities(global_entities, entities)
        global_attributes = merge_append(global_attributes, attributes)
        global_concepts = merge_concepts(global_concepts, concepts)
        global_relations = merge_append(global_relations, relations)
        global_comparisons = merge_append(global_comparisons, comparisons)
        print(f"  Merged into global: E={len(global_entities)}, A={len(global_attributes)}, "
              f"C={len(global_concepts)}, R={len(global_relations)}, "
              f"Co={len(global_comparisons)}")

        # Cleanup temp files
        for tf in ["temp_entities.json", "temp_attributes.json", "temp_concepts.json",
                    "temp_relations.json", "temp_comparisons.json"]:
            p = temp_dir / tf
            if p.exists():
                p.unlink()
        print(f"  Cleaned up temp files")

    # Save global outputs with _v3 suffix
    save_global(OUTPUT_DIR / "global_entities_v3.json", global_entities)
    save_global(OUTPUT_DIR / "global_attributes_v3.json", global_attributes)
    save_global(OUTPUT_DIR / "global_concepts_v3.json", global_concepts)
    save_global(OUTPUT_DIR / "global_relations_v3.json", global_relations)
    save_global(OUTPUT_DIR / "global_comparisons_v3.json", global_comparisons)

    print(f"\n{'='*60}")
    print(f"Pipeline complete!")
    print(f"  Total entities:     {len(global_entities)}")
    print(f"  Total attributes:   {len(global_attributes)}")
    print(f"  Total concepts:     {len(global_concepts)}")
    print(f"  Total relations:    {len(global_relations)}")
    print(f"  Total comparisons:  {len(global_comparisons)}")
    print(f"{'='*60}")


if __name__ == "__main__":
    run()
