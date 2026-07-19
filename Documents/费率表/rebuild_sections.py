#!/usr/bin/env python3
"""
从 buckets 原始数据重建费率表 sections。
跨页表格按页拆分为上下半部分，各自标注对应的 page:block。
"""

import os, re

BUCKET_DIR = "/app/chenlongbin/QA_generate/Documents/费率表/buckets"
OUTPUT_DIR = "/app/chenlongbin/QA_generate/Documents/费率表/sections"
os.makedirs(OUTPUT_DIR, exist_ok=True)


def parse_bucket(path):
    """Parse bucket file into list of (page, block_id, text, extras)."""
    with open(path) as f:
        content = f.read()
    blocks = []
    current_page = None
    current_bid = None
    current_text = ""
    current_extras = []

    def flush():
        nonlocal current_text, current_extras
        if current_page is not None and current_bid is not None:
            blocks.append((current_page, current_bid, current_text, list(current_extras)))
        current_text = ""
        current_extras = []

    for line in content.split('\n'):
        m = re.match(r'## 📄 \[Source: page-(\d+)\.md\]', line)
        if m:
            flush()
            current_page = int(m.group(1))
            current_bid = None
            continue
        m2 = re.match(r'\[block_(\d+)\]\s?(.*)', line)
        if m2:
            flush()
            current_bid = int(m2.group(1))
            current_text = m2.group(2).strip()
            continue
        if current_page is not None and current_bid is not None:
            current_extras.append(line)
    flush()
    return blocks


def get_block_table_lines(blocks, start_idx, end_idx=None):
    """Extract (page, block_id, table_lines) per block from blocks[start:end]."""
    result = []
    end = end_idx if end_idx is not None else len(blocks)
    for i in range(start_idx, end):
        p, b, t, extras = blocks[i]
        all_lines = ([t] if t else []) + extras
        table_lines = []
        for line in all_lines:
            ls = line.strip()
            if '---' in ls:
                continue
            if ls.startswith('|') or (' | ' in ls and any(k in ls.split(' | ')[0] for k in ['计划名称', '保障期限', '承保职业', '投保地区', '医院类型', '计划类型'])):
                if not ls.startswith('|'):
                    ls = '| ' + ls
                table_lines.append(ls)
        if table_lines:
            result.append((p, b, table_lines))
    return result


def _semantic_type(values):
    """Detect what a row of values semantically represents."""
    non_empty = [v for v in values if v.strip()]
    if not non_empty:
        return "unknown"
    sample = " ".join(non_empty)
    if "选项" in sample or "公立" in sample or "私立" in sample:
        return "hospital"
    if "北京" in sample or "天津" in sample:
        return "region"
    return "unknown"


def _parse_raw_cells(raw_rows):
    """Convert raw row strings to cell lists."""
    parsed = []
    for row in raw_rows:
        clean = row.replace('\\n', '').replace('\n', '')
        cells = [c.strip() for c in clean.strip('|').split('|')]
        parsed.append(cells)
    return parsed


def _extract_header(parsed_rows):
    """Extract column headers from a set of parsed rows (dim + data).
    Returns (headers, data_rows) where data_rows is a list of dicts.
    """
    if not parsed_rows:
        return [], []

    # Sort: dimension headers first, then data rows
    dimension_labels = {'计划名称', '保障期限', '承保职业', '投保地区', '医院类型', '计划类型'}
    header_rows = []
    data_rows = []
    for cells in parsed_rows:
        if not cells or not any(c.strip() for c in cells):
            continue
        first = cells[0].strip()
        has_age = any('周岁' in c for c in cells)
        has_num = any(re.match(r'^-?\d+$', x.strip()) for x in cells if x.strip())
        if has_age and has_num:
            data_rows.append(cells)
        elif first in dimension_labels:
            header_rows.append(cells)
        elif first:
            header_rows.append(cells)
        else:
            data_rows.append(cells)

    if not header_rows or not data_rows:
        return [], []

    # Detect data_start position
    data_start = -1
    for i, cells in enumerate(header_rows + data_rows):
        has_age = any('周岁' in c for c in cells)
        if has_age:
            has_num = any(re.match(r'^-?\d+$', x.strip()) for x in cells if x.strip())
            if has_num:
                data_start = i
                break

    if data_start < 0:
        return [], []

    # Special 0周岁 handling
    all_rows = header_rows + data_rows
    if data_start > 0:
        prev = all_rows[data_start - 1]
        curr = all_rows[data_start]
        is_1zhou = (len(curr) > 1 and "1周岁" in curr[1]) or (curr and "1周岁" in curr[0])
        if prev and prev[0] == "承保年龄" and is_1zhou:
            has_num = any(re.match(r'^-?\d+$', x.strip()) for x in prev[1:] if x.strip())
            if has_num:
                age0_cells = ["0周岁"] + prev[1:]
                all_rows.insert(data_start, age0_cells)
                data_start += 1

    # Collect dimension rows
    raw_dim_rows = {}
    table_meta = {}
    metadata_keys = {"计划名称", "保障期限", "承保职业"}
    dimension_keys = {"投保地区", "医院类型", "计划类型"}

    for i in range(data_start):
        cells = all_rows[i]
        if len(cells) < 2:
            continue
        label = cells[0]
        if not label:
            continue
        if label in metadata_keys:
            table_meta[label] = cells[1] if len(cells) > 1 else ""
        elif label in dimension_keys:
            raw_dim_rows[label] = cells

    # Detect and correct swapped labels
    if "医院类型" in raw_dim_rows and "投保地区" in raw_dim_rows:
        h_type = _semantic_type(raw_dim_rows["医院类型"][1:])
        r_type = _semantic_type(raw_dim_rows["投保地区"][1:])
        if h_type == "region" and r_type == "hospital":
            raw_dim_rows["医院类型"], raw_dim_rows["投保地区"] = (
                raw_dim_rows["投保地区"],
                raw_dim_rows["医院类型"],
            )

    if "医院类型" in raw_dim_rows and "投保地区" in raw_dim_rows:
        h_vals = [v for v in raw_dim_rows["医院类型"][1:] if v.strip()]
        r_type = _semantic_type(raw_dim_rows["投保地区"][1:])
        if len(h_vals) <= 1 and r_type == "hospital":
            raw_dim_rows["医院类型"] = raw_dim_rows.pop("投保地区")

    if "医院类型" not in raw_dim_rows and "投保地区" in raw_dim_rows:
        r_type = _semantic_type(raw_dim_rows["投保地区"][1:])
        if r_type == "hospital":
            raw_dim_rows["医院类型"] = raw_dim_rows.pop("投保地区")

    col_meta = {}
    for label, cells in raw_dim_rows.items():
        for j in range(1, len(cells)):
            if j not in col_meta:
                col_meta[j] = {}
            if cells[j]:
                col_meta[j][label] = cells[j]

    if not col_meta:
        return [], []

    max_col = max(j for j in col_meta if col_meta[j])

    # Expand sparse values using span ratio
    dim_col_counts = {}
    for dim_key in ["投保地区", "医院类型", "计划类型"]:
        positions = [j for j in range(1, max_col + 1) if j in col_meta and dim_key in col_meta[j]]
        if positions:
            dim_col_counts[dim_key] = positions

    # Filter uniform dimensions
    filtered_dims = {}
    for dim_key, positions in dim_col_counts.items():
        values = [col_meta[j][dim_key] for j in positions]
        if len(set(values)) <= 1:
            continue
        filtered_dims[dim_key] = positions

    n_data_cols = max(filtered_dims.values(), key=len).__len__() if filtered_dims else 0

    expanded_meta = {}
    for dim_key in ["投保地区", "医院类型", "计划类型"]:
        if dim_key not in filtered_dims:
            continue
        positions = filtered_dims[dim_key]
        values = [col_meta[j][dim_key] for j in positions]
        span = n_data_cols // len(values)
        for vi, val in enumerate(values):
            for ci in range(vi * span + 1, (vi + 1) * span + 1):
                if ci not in expanded_meta:
                    expanded_meta[ci] = {}
                expanded_meta[ci][dim_key] = val

    # Build headers
    headers = ["承保年龄"]
    for j in range(1, max_col + 1):
        parts = []
        for key in ["投保地区", "医院类型", "计划类型"]:
            if j in expanded_meta and key in expanded_meta[j]:
                parts.append(expanded_meta[j][key])
        if parts:
            headers.append(" ".join(parts))
        else:
            headers.append(f"col_{j}")

    n_headers = len(headers)

    # Build data rows from data_start onward
    rows = []
    for i in range(data_start, len(all_rows)):
        cells = all_rows[i]
        if any('---' in c for c in cells):
            continue
        if not any(c.strip() for c in cells):
            continue

        age_val = ""
        data_cells = []
        if cells[0] and '周岁' in cells[0]:
            age_val = cells[0]
            data_cells = cells[1:]
        elif len(cells) > 1 and '周岁' in cells[1]:
            age_val = cells[1]
            data_cells = cells[2:]
        else:
            continue

        if not age_val:
            continue

        row_dict = {"承保年龄": age_val}
        for j in range(1, n_headers):
            idx = j - 1
            if idx < len(data_cells):
                val = data_cells[idx]
            else:
                val = ""
            val = val.strip().replace(',', '').replace('¥', '')
            if re.match(r'^\d+$', val):
                row_dict[headers[j]] = int(val)
            elif re.match(r'^\d+\.\d+$', val):
                row_dict[headers[j]] = float(val)
            else:
                row_dict[headers[j]] = val
        rows.append(row_dict)

    return headers, rows


def _parse_simple_header(rows_list):
    """Parse a simple header table (e.g., 健享包)."""
    if not rows_list:
        return [], []
    parsed = []
    for row in rows_list:
        clean = row.replace('\\n', '').replace('\n', '')
        cells = [c.strip() for c in clean.strip('|').split('|')]
        parsed.append(cells)
    if len(parsed) < 2:
        return [], []
    headers = parsed[0]
    rows = []
    for cells in parsed[1:]:
        if any('---' in c for c in cells):
            continue
        if len(cells) != len(headers):
            continue
        row_dict = {}
        for h, c in zip(headers, cells):
            val = c.strip().replace(',', '').replace('¥', '')
            if re.match(r'^\d+$', val):
                row_dict[h] = int(val)
            elif re.match(r'^\d+\.\d+$', val):
                row_dict[h] = float(val)
            else:
                row_dict[h] = val
        rows.append(row_dict)
    return headers, rows


def _is_multi_header_table(raw_lines):
    """Detect if a set of raw lines uses multi-row header format."""
    for line in raw_lines:
        clean = line.replace('\\n', '').replace('\n', '')
        cells = [c.strip() for c in clean.strip('|').split('|')]
        if cells and cells[0] in ['计划名称', '保障期限', '承保职业', '投保地区', '医院类型']:
            return True
    return False


def extract_table_per_page(block_table_lines, is_simple=False):
    """Extract table data per page-span.
    block_table_lines: list of (page, block_id, table_lines)
    Returns: list of (page, block_start, block_end, headers, data_rows)
    """
    if not block_table_lines:
        return []

    if is_simple:
        # Simple table: merge all blocks, one output
        all_lines = []
        first_page = block_table_lines[0][0]
        last_page = block_table_lines[-1][0]
        first_block = block_table_lines[0][1]
        last_block = block_table_lines[-1][1]
        for p, b, lines in block_table_lines:
            all_lines.extend(lines)
        h, r = _parse_simple_header(all_lines)
        return [(first_page, first_block, last_page, last_block, h, r)]

    # Multi-header table: detect page boundaries and split
    # Group consecutive rows by page
    pages = []  # list of (page, block, raw_lines)
    for p, b, lines in block_table_lines:
        pages.append((p, b, lines))

    if not pages:
        return []

    # Check if table spans multiple pages
    unique_pages = sorted(set(p for p, b, _ in pages))

    # Collect all lines for header extraction (first page has headers)
    all_lines = []
    for p, b, lines in pages:
        all_lines.extend(lines)

    # Get headers from full data
    parsed_all = _parse_raw_cells(all_lines)
    headers, _ = _extract_header(parsed_all)

    if not headers:
        return []

    # Now split data by page
    # For each page, collect only the data rows (not header rows)
    result = []
    for page_idx, page in enumerate(unique_pages):
        page_blocks = [(p, b) for p, b, _ in pages if p == page]
        page_lines = []
        for p, b, lines in pages:
            if p == page:
                page_lines.extend(lines)

        if not page_lines:
            continue

        # Check if this is the first page (has headers) or a continuation page
        is_first = (page_idx == 0)

        if is_first:
            # First page: extract full (headers + data)
            parsed = _parse_raw_cells(page_lines)
            h, r = _extract_header(parsed)
            if h and r:
                first_b = page_blocks[0][1]
                last_b = page_blocks[-1][1]
                result.append((page, first_b, page, last_b, h, r))
        else:
            # Continuation page: only data rows, use headers from first page
            parsed = _parse_raw_cells(page_lines)
            n_cols = len(headers)
            rows = []
            for cells in parsed:
                if not any(c.strip() for c in cells):
                    continue
                # Find age
                age_val = ""
                data_start = 0
                if cells[0] and '周岁' in cells[0]:
                    age_val = cells[0]
                    data_start = 1
                elif len(cells) > 1 and '周岁' in cells[1]:
                    age_val = cells[1]
                    data_start = 2
                else:
                    continue

                if not age_val:
                    continue

                row_dict = {"承保年龄": age_val}
                col_idx = 0
                for j in range(1, n_cols):
                    idx = data_start + col_idx
                    if idx < len(cells):
                        val = cells[idx].strip().replace(',', '').replace('¥', '')
                        if re.match(r'^\d+$', val):
                            row_dict[headers[j]] = int(val)
                        elif re.match(r'^\d+\.\d+$', val):
                            row_dict[headers[j]] = float(val)
                        else:
                            row_dict[headers[j]] = val
                    col_idx += 1
                rows.append(row_dict)

            if rows:
                first_b = page_blocks[0][1]
                last_b = page_blocks[-1][1]
                result.append((page, first_b, page, last_b, headers, rows))

    return result


def rows_to_markdown(headers, rows):
    """Convert to markdown table lines."""
    if not headers:
        return []
    lines = []
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
    for row in rows:
        cells = []
        for h in headers:
            v = row.get(h, "")
            if isinstance(v, int):
                v = f"{v:,}"
            elif isinstance(v, float):
                v = f"{v:,.0f}"
            cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def build_section_multi(title, description, tables):
    """Build a section with multiple tables.
    tables: list of {
        "title": str,
        "pages": list of (page, block_start, page_end, block_end, headers, rows),
    }
    """
    lines = []
    lines.append(f"# {title}")
    lines.append("")
    lines.append("## 1. 业务摘要")
    lines.append(description)
    lines.append("")
    lines.append("## 2. 核心规则详解（含数据重建）")
    lines.append("")

    for ti, table in enumerate(tables, 1):
        t_title = table["title"]
        t_pages = table["pages"]

        if not t_pages:
            continue

        section_num = f"2.{ti}" if len(tables) > 1 else "2"
        lines.append(f"### {section_num} {t_title}")
        lines.append("")

        if len(t_pages) == 1:
            # Single page: just one table
            page, bs, pe, be, headers, rows = t_pages[0]
            lines.append(f"完整费率表 **[page_{page}: block_{bs}; ...; page_{pe}: block_{be}]**：")
            lines.append("")
            lines.extend(rows_to_markdown(headers, rows))
            lines.append("")
        else:
            # Cross-page: split into halves
            for pi, (page, bs, pe, be, headers, rows) in enumerate(t_pages):
                if pi == 0:
                    lines.append(f"**(上半部分，来源: page_{page}: block_{bs})**")
                else:
                    lines.append(f"**(接上页，来源: page_{page}: block_{bs})**")
                lines.append("")
                lines.extend(rows_to_markdown(headers, rows))
                lines.append("")

    return "\n".join(lines)


# ============================================================================
# Main
# ============================================================================
print("=== Parsing bucket files ===")
b01 = parse_bucket(os.path.join(BUCKET_DIR, "01-04_文档起始模块.md"))
b04 = parse_bucket(os.path.join(BUCKET_DIR, "04-07_2024MSH精选个人全球医疗保险.md"))
b07 = parse_bucket(os.path.join(BUCKET_DIR, "07-10_2024MSH精选个人全球医疗保险保费.md"))

print(f"  b01: {len(b01)} blocks")
print(f"  b04: {len(b04)} blocks")
print(f"  b07: {len(b07)} blocks")


# ============================================================================
# Section 01-04: 仅住院保费 (pages 1-4) — 3 tables
# ============================================================================
print("\n=== Section 01-04: 仅住院保费 ===")

tables_s1 = []

# 大中华增强保障 仅住院: b01 idx 2-3 (p1-b2 → p2-b0)
btl = get_block_table_lines(b01, 2, 4)
pages = extract_table_per_page(btl)
print(f"  大中华增强保障 仅住院: {len(btl)} blocks -> {len(pages)} pages, rows={sum(len(p[5]) for p in pages)}")
tables_s1.append({"title": "大中华增强保障 仅住院保费", "pages": pages})

# 国际增强保障 仅住院: b01 idx 6-8 (p2-b3 → p3-b0 → p4-b0)
btl = get_block_table_lines(b01, 6, 9)
pages = extract_table_per_page(btl)
print(f"  国际增强保障 仅住院: {len(btl)} blocks -> {len(pages)} pages, rows={sum(len(p[5]) for p in pages)}")
tables_s1.append({"title": "国际增强保障 仅住院保费", "pages": pages})

# 全球保障 仅住院: b01 idx 9 (p4-b1)
btl = get_block_table_lines(b01, 9, 10)
pages = extract_table_per_page(btl)
print(f"  全球保障 仅住院: {len(btl)} blocks -> {len(pages)} pages, rows={sum(len(p[5]) for p in pages)}")
tables_s1.append({"title": "全球保障 仅住院保费", "pages": pages})

content = build_section_multi(
    title="2024MSH精选个人全球医疗保险仅住院保费",
    description="本章节包含【2024MSH精选个人全球医疗保险】的仅住院保费费率表，单位：元。涵盖三个保障计划：大中华增强保障、国际增强保障、全球保障。保障期限1年，承保职业1-2类。",
    tables=tables_s1,
)
with open(os.path.join(OUTPUT_DIR, "Section_01-04_仅住院保费.md"), 'w') as f:
    f.write(content)


# ============================================================================
# Section 04-05: 全球保障门诊&住院 (pages 4-5) — 1 table
# ============================================================================
print("\n=== Section 04-05: 全球保障门诊&住院 ===")

tables_s2 = []

# 全球保障 门诊&住院: b04 idx 1-2 (p4-b1 → p5-b0)
btl = get_block_table_lines(b04, 1, 3)
pages = extract_table_per_page(btl)
print(f"  全球保障 门诊&住院: {len(btl)} blocks -> {len(pages)} pages, rows={sum(len(p[5]) for p in pages)}")
tables_s2.append({"title": "全球保障 门诊&住院保费", "pages": pages})

content = build_section_multi(
    title="2024MSH精选个人全球医疗保险",
    description="本章节包含【全球保障】的住院(0免赔额)+门诊保费费率表，单位：元。保障期限1年，承保职业1-2类。",
    tables=tables_s2,
)
with open(os.path.join(OUTPUT_DIR, "Section_04-05_全球保障门诊住院.md"), 'w') as f:
    f.write(content)


# ============================================================================
# Section 05-10: 门诊&住院保费 (pages 5-10) — 3 tables
# ============================================================================
print("\n=== Section 05-10: 门诊&住院保费 ===")

tables_s3 = []

# 大中华增强保障 门诊&住院: b04 idx 5-7 (p5-b3 → p6-b0 → p7-b0)
btl = get_block_table_lines(b04, 5, 8)
pages = extract_table_per_page(btl)
print(f"  大中华增强保障 门诊&住院: {len(btl)} blocks -> {len(pages)} pages, rows={sum(len(p[5]) for p in pages)}")
tables_s3.append({"title": "大中华增强保障 门诊&住院保费", "pages": pages})

# 国际增强保障 门诊&住院 0-64: b07 idx 4-5 + b04 idx 11
# The table spans p7-b4 (idx 4 in b07) → p8-b0 (idx 5 in b07)
btl = get_block_table_lines(b07, 4, 6)
pages = extract_table_per_page(btl)
print(f"  国际增强保障 0-64: {len(btl)} blocks -> {len(pages)} pages, rows={sum(len(p[5]) for p in pages)}")
tables_s3.append({"title": "国际增强保障 门诊&住院保费（0-64周岁完整）", "pages": pages})

# 全球保障 门诊&住院 0-64: b07 idx 11-13 (p8-b6 → p9-b0 → p10-b0)
btl = get_block_table_lines(b07, 11, 14)
pages = extract_table_per_page(btl)
print(f"  全球保障 0-64: {len(btl)} blocks -> {len(pages)} pages, rows={sum(len(p[5]) for p in pages)}")
tables_s3.append({"title": "全球保障 门诊&住院保费（0-64周岁完整）", "pages": pages})

content = build_section_multi(
    title="2024MSH精选个人全球医疗保险门诊&住院保费",
    description="本章节包含【2024MSH精选个人全球医疗保险】的住院(0免赔额)+门诊保费费率表，单位：元。涵盖三个保障计划：大中华增强保障、国际增强保障、全球保障。保障期限1年，承保职业1-2类。",
    tables=tables_s3,
)
with open(os.path.join(OUTPUT_DIR, "Section_05-10_门诊住院保费.md"), 'w') as f:
    f.write(content)


# ============================================================================
# Section 10: 可选补充健享包 (page 10) — 1 table
# ============================================================================
print("\n=== Section 10: 可选补充健享包 ===")

tables_s4 = []

# 健享包: b07 idx 14 (p10-b1)
btl = get_block_table_lines(b07, 14, 15)
pages = extract_table_per_page(btl, is_simple=True)
print(f"  健享包: {len(btl)} blocks -> {len(pages)} pages, rows={sum(len(p[5]) for p in pages)}")
tables_s4.append({"title": "可选补充健享包保费", "pages": pages})

content = build_section_multi(
    title="2024MSH精选个人全球医疗保险可选补充健享包保费",
    description="本章节包含【可选补充健享包】的保费费率表，单位：元。仅适用于门诊+住院计划，所有家庭成员需选择同一额度。",
    tables=tables_s4,
)
with open(os.path.join(OUTPUT_DIR, "Section_10_可选补充健享包.md"), 'w') as f:
    f.write(content)


# ============================================================================
# Summary
# ============================================================================
print("\n=== Summary ===")
files = sorted([f for f in os.listdir(OUTPUT_DIR) if f.startswith("Section_") and f.endswith(".md")])
for fname in files:
    fpath = os.path.join(OUTPUT_DIR, fname)
    with open(fpath) as fh:
        content = fh.read()
    table_count = content.count('### ')
    page_count = content.count('**(上半部分') + content.count('**(接上页') + content.count('**[page_')
    table_rows = sum(1 for line in content.split('\n')
                     if line.strip().startswith('|') and '---' not in line.strip() and '承保年龄' not in line and '年度最高保额' not in line)
    print(f"  {fname}: {table_count} tables, {table_rows} total data rows")
print(f"\nTotal: {len(files)} section files")
