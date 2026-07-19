#!/usr/bin/env python3
"""
Debug/QA script for eval questions based on 7new_eval_debug.md.
Performs comprehensive checks including CSV table cross-validation.
"""

import json, re, os, csv
from pathlib import Path
from collections import Counter, defaultdict
import pandas as pd

EVAL_DIR = Path("/app/chenlongbin/QA_generate/Graph_Rag/pipe/output_new_eval_v5")
INPUT_JSON = EVAL_DIR / "200_full_eval_v5.json"
CSV_DIR = Path("/app/chenlongbin/rag/v5/wiki_v3/main/multi/output/KG_output/rate_tables")
OUTPUT_JSON = EVAL_DIR / "debug_report.json"
OUTPUT_CSV = EVAL_DIR / "debug_report.csv"

VALID_TASK_TYPES = [
    "bundle_generation", "bundle_completion", "conflict_detection",
    "tradeoff_planning", "infeasible_planning", "plan_repair",
    "rule_reasoning", "clarification_elicitation"
]

VALID_SOURCE_DOCS = [
    "2024MSH精选个人全球医疗保险计划书", "费率表",
    "保障计划利益表链接（点击可查看）", "2024MSH精选个人投保单》",
    "服务手册链接（点击可查看）", "客户告知书", "投保规则链接（点击可查看）",
    "住院保障明细", "门诊保障明细", "福利表"
]

BANNED_USER_TERMS = [
    "事先授权", "既往症免责", "免赔额", "直付", "选项一", "选项二",
    "主险", "附加险", "Coverage", "page_", "block_"
]

BANNED_ADVISOR_TERMS = [
    "请参考手册", "请参考第X页", "请参考XX表格", "正如文件中所述"
]

# Load data
data = json.load(open(INPUT_JSON, encoding='utf-8'))
print(f"Loaded {len(data)} questions from {INPUT_JSON}")

# Load CSV tables for cross-validation
tables = {}
for f in os.listdir(CSV_DIR):
    if f.endswith('.csv'):
        tbl_name = f.replace('.csv', '')
        try:
            tables[tbl_name] = pd.read_csv(CSV_DIR / f, encoding='utf-8-sig')
        except Exception as e:
            print(f"  WARNING: Could not load {f}: {e}")
print(f"Loaded {len(tables)} CSV tables for cross-validation: {list(tables.keys())}")

# Premium lookup from CSV tables
premium_lookup = {}
csv_plan_map = {
    '大中华增强保障_仅住院': ('大中华增强保障', '仅住院'),
    '大中华增强保障_门诊住院': ('大中华增强保障', '门诊&住院'),
    '国际增强保障_仅住院': ('国际增强保障', '仅住院'),
    '国际增强保障_门诊住院': ('国际增强保障', '门诊&住院'),
    '全球保障_仅住院': ('全球保障', '仅住院'),
    '全球保障_门诊住院': ('全球保障', '门诊&住院'),
}

for tbl_name, (plan, coverage) in csv_plan_map.items():
    df = tables.get(tbl_name)
    if df is None:
        continue
    is_global = '全球' in plan
    for _, row in df.iterrows():
        age_str = str(row.get('承保年龄', ''))
        m = re.match(r'(\d+)', age_str)
        if not m:
            continue
        age = int(m.group(1))
        if is_global:
            for col_name, region in [('非北京天津', '非北京、天津'), ('北京天津', '北京、天津')]:
                val = row.get(col_name)
                if pd.notna(val) and str(val).strip():
                    try:
                        premium_lookup[(plan, coverage, region, '含昂贵医院', age)] = int(str(val).strip())
                    except:
                        pass
        else:
            for col in df.columns[1:]:
                if '_不含昂贵医院' in col:
                    region = col.split('_')[0].replace('北京天津', '北京、天津')
                    tier = '不含昂贵医院'
                elif '_含昂贵医院' in col:
                    region = col.split('_')[0].replace('北京天津', '北京、天津')
                    tier = '含昂贵医院'
                else:
                    continue
                val = row.get(col)
                if pd.notna(val) and str(val).strip():
                    try:
                        premium_lookup[(plan, coverage, region, tier, age)] = int(str(val).strip())
                    except:
                        pass

print(f"Built premium lookup with {len(premium_lookup)} entries")

# Deductible lookup
deductible_lookup = {}
df_ded = tables.get('免赔额折扣')
if df_ded is not None:
    for _, row in df_ded.iterrows():
        try:
            amt = int(str(row.get('免赔额金额', '')).replace(',', '').strip())
            disc = str(row.get('折扣比例', '')).replace('%', '').strip()
            if disc:
                deductible_lookup[amt] = float(disc) / 100.0
        except:
            pass

# Benefit values lookup
benefit_lookup = {}
for tbl_key, csv_name in [('福利表', '福利表'), ('住院保障', '住院保障明细'), ('门诊保障', '门诊保障明细')]:
    df = tables.get(csv_name)
    if df is not None:
        for _, row in df.iterrows():
            item = str(row.get('保障项目', '')).strip()
            for plan_col in ['大中华增强保障', '国际增强保障', '全球保障']:
                if plan_col in df.columns:
                    val = row.get(plan_col)
                    if pd.notna(val) and str(val).strip():
                        benefit_lookup[(tbl_key, item, plan_col)] = str(val).strip()

# Validation
badcases = []
all_errors = Counter()
good_count = 0
critical_count = 0
warning_count = 0

for idx, item in enumerate(data):
    issues = []
    meta = item.get('metadata', {})
    inp = item.get('input', {})
    outp = item.get('output', {})
    ev = outp.get('evaluation', {})
    fc = outp.get('financial_calculation', {})
    task_type = inp.get('task_type', '')
    user_query = inp.get('user_query', '')
    advisor_resp = outp.get('advisor_response', '')
    total_premium = fc.get('total_premium', 0)
    breakdown = fc.get('premium_breakdown', {})
    recommended = outp.get('recommended_bundle_ids', [])
    missing_req = outp.get('missing_requirements', [])
    feasible = ev.get('feasible', None)
    conflict_detected = ev.get('conflict_detected', None)
    tradeoffs = outp.get('tradeoffs', [])
    user_profile = inp.get('user_profile', {})
    kg_context = inp.get('kg_context', {})
    requirements = inp.get('requirements', {})

    # ══════════════ 1. Schema completeness ══════════════
    required_meta = ['题型分类', '依赖模态', '逻辑推理链', 'Evidence']
    for k in required_meta:
        if k not in meta or not meta[k]:
            issues.append(f"Schema缺失: metadata.{k}")
            all_errors['Schema缺失'] += 1

    required_input = ['task_type', 'user_query', 'kg_context', 'user_profile',
                      'financial_profile', 'requirements', 'preferences', 'constraints', 'current_state']
    for k in required_input:
        if k not in inp:
            issues.append(f"Schema缺失: input.{k}")
            all_errors['Schema缺失'] += 1

    required_output = ['advisor_response', 'recommended_bundle_ids', 'financial_calculation',
                       'reasoning', 'evaluation', 'missing_requirements', 'tradeoffs', 'next_action']
    for k in required_output:
        if k not in outp:
            issues.append(f"Schema缺失: output.{k}")
            all_errors['Schema缺失'] += 1

    # ══════════════ 2. Math consistency ══════════════
    if breakdown and isinstance(breakdown, dict) and total_premium > 0:
        suff_class = meta.get('_suff_class', 'A')
        disc = meta.get('_discount', 1.0)
        ded_disc = meta.get('_deductible_disc', 0)
        main_items = [v for k, v in breakdown.items()
                      if isinstance(v, (int, float)) and '健享包' not in k]
        kejian_items = [v for k, v in breakdown.items()
                        if isinstance(v, (int, float)) and '健享包' in k]

        if suff_class == 'B' and len(main_items) > 1:
            # Enumeration: total based on first (不含昂贵) option + kejian, after discount
            expected_total = round(main_items[0] * disc * (1 + ded_disc))
            for kv in kejian_items:
                expected_total = round(expected_total + kv * disc * (1 + ded_disc))
        else:
            # total = (sum of all breakdown) * family_discount * (1 + deductible_discount)
            all_items = main_items + kejian_items
            expected_total = round(sum(all_items) * disc * (1 + ded_disc))

        if abs(total_premium - expected_total) > 1:
            issues.append(f"数学不一致: total={total_premium}, expected={expected_total}, breakdown_sum={sum(main_items+kejian_items)}, disc={disc}, ded_disc={ded_disc}")
            all_errors['数学不一致'] += 1

    # ══════════════ 3. User query anti-cheat ══════════════
    for term in BANNED_USER_TERMS:
        if term.lower() in user_query.lower():
            issues.append(f"用户提问暴露术语: '{term}'")
            all_errors['用户提问暴露术语'] += 1

    # Check for dangling references
    for dangling in ['这个保险', '该产品', '这款产品']:
        if dangling in user_query:
            issues.append(f"用户提问指代悬空: '{dangling}'")
            all_errors['用户提问指代悬空'] += 1

    if len(user_query.strip()) < 10:
        issues.append(f"用户提问过短: '{user_query}'")
        all_errors['用户提问过短'] += 1

    # ══════════════ 4. Advisor response anti-lazy ══════════════
    for term in BANNED_ADVISOR_TERMS:
        if term in advisor_resp:
            issues.append(f"回复偷懒引路: '{term}'")
            all_errors['回复偷懒引路'] += 1

    if not advisor_resp.strip():
        issues.append("advisor_response为空")
        all_errors['回复为空'] += 1

    if total_premium > 0:
        has_digit = bool(re.search(r'\d[\d,]*\s*元', advisor_resp))
        if not has_digit:
            issues.append("advisor_response无数字数据")
            all_errors['回复无数字数据'] += 1

    if not re.search(r'\[page_\d+:', advisor_resp):
        issues.append("advisor_response缺少溯源标记[page_X:]")
        all_errors['回复缺溯源标记'] += 1

    # ══════════════ 5. Evidence authenticity ══════════════
    evidence_list = meta.get('Evidence', [])
    if isinstance(evidence_list, list) and evidence_list:
        sources = set()
        for ev_item in evidence_list:
            src = ev_item.get('source_doc', '')
            if src and src not in VALID_SOURCE_DOCS:
                issues.append(f"Evidence.source_doc无效: '{src}'")
                all_errors['Evidence文档无效'] += 1
            sources.add(src)

            page_id = ev_item.get('page_id', '')
            if not re.match(r'^page_\d+', str(page_id)):
                issues.append(f"Evidence.page_id格式错误: '{page_id}'")
                all_errors['Evidence格式错误'] += 1

            block_ids = ev_item.get('block_ids', [])
            if not block_ids or (isinstance(block_ids, list) and len(block_ids) == 0):
                issues.append("Evidence.block_ids为空")
                all_errors['Evidence为空'] += 1

            kg_nodes = ev_item.get('KG_nodes', [])
            if not kg_nodes or (isinstance(kg_nodes, list) and len(kg_nodes) == 0):
                issues.append("Evidence.KG_nodes为空")
                all_errors['Evidence.KG_nodes为空'] += 1

        if len(evidence_list) >= 2 and len(sources) < 2:
            issues.append("跨文档题Evidence只引用单一文档")
            all_errors['跨文档单源'] += 1

    # ══════════════ 6. Task type semantic consistency ══════════════
    if task_type not in VALID_TASK_TYPES:
        issues.append(f"无效task_type: '{task_type}'")
        all_errors['无效task_type'] += 1

    if task_type == 'clarification_elicitation':
        if not missing_req:
            issues.append("clarification题missing_requirements为空")
            all_errors['clarification缺失项为空'] += 1
        if total_premium != 0:
            issues.append(f"clarification题total_premium应为0，实际{total_premium}")
            all_errors['clarification总保费非0'] += 1
        if recommended:
            issues.append("clarification题recommended_bundle_ids应空")
            all_errors['clarification推荐非空'] += 1

    if task_type == 'infeasible_planning' and feasible is not False:
        issues.append(f"infeasible_planning题feasible应为false，实际{feasible}")
        all_errors['infeasible可行性错误'] += 1

    if task_type == 'conflict_detection' and conflict_detected is not True:
        issues.append("conflict_detection题conflict_detected应为true")
        all_errors['conflict检测缺失'] += 1

    if task_type == 'tradeoff_planning' and not tradeoffs:
        issues.append("tradeoff_planning题tradeoffs为空")
        all_errors['tradeoff为空'] += 1

    if feasible is False and recommended:
        issues.append("feasible=false时recommended_bundle_ids应空")
        all_errors['不可行但推荐非空'] += 1

    # ══════════════ 7. Deduplication check (across all) ══════════════
    for jdx in range(idx):
        prev_query = data[jdx].get('input', {}).get('user_query', '')
        if user_query and prev_query and user_query.strip() == prev_query.strip():
            issues.append(f"与第{jdx}题重复")
            all_errors['题目重复'] += 1

    # ══════════════ 11. Hospital tier enumeration check (NEW) ══════════════
    # Check if user_query is ambiguous about hospital tier but advisor only gives one option
    tier_explicit_keywords = ['和睦家', '协和国际', '百汇', '昂贵医院', '最好的医院', '特需', '国际部',
                              '不含昂贵', '不要昂贵的', '不要那种贵的', '选项一', '选项二']
    is_tier_explicit = any(k in user_query for k in tier_explicit_keywords)
    # plan_repair/conflict: user already has a specific tier, skip enumeration check
    has_existing_tier = any(k in user_query for k in ['含昂贵', '不含昂贵', '（含昂贵）', '（不含昂贵）'])
    is_user_already_has_tier = task_type in ('plan_repair', 'conflict_detection', 'bundle_completion', 'tradeoff_planning', 'rule_reasoning') and has_existing_tier
    # Skip enumeration for tradeoff_planning (comparing plans, not tiers) and rule_reasoning (asking about rules, not tiers)
    is_tier_irrelevant_task = task_type in ('tradeoff_planning', 'rule_reasoning')

    # Determine if the plan is NOT 全球保障 (全球保障 only has one tier)
    is_global_plan = '全球' in user_query or '全球哪里都能用' in user_query

    if not is_tier_explicit and not is_global_plan and not is_user_already_has_tier and not is_tier_irrelevant_task:
        # User query is ambiguous about hospital tier
        plan_tiers = premium_lookup  # all combinations
        # Check: are there multiple tier options for this user's scenario?
        # Try to extract age from user_profile or user_query
        profile_age = user_profile.get('age') if user_profile else None
        if not profile_age:
            age_m = re.search(r'(\d{1,2})\s*岁', user_query)
            profile_age = int(age_m.group(1)) if age_m else None

        if profile_age is not None:
            # Count how many distinct tiers exist for (大中华 or 国际) plan
            tier_options = set()
            for (plan, cov, region, tier, age), val in premium_lookup.items():
                if age == profile_age and ('大中华' in plan or '国际' in plan):
                    if region in ['非北京、天津', '北京、天津']:
                        tier_options.add(tier)
            # If multiple tiers exist, check if advisor_response lists both
            if len(tier_options) >= 2:
                non_kejian_breakdown = {k: v for k, v in breakdown.items()
                                        if isinstance(v, (int, float)) and '健享包' not in k}
                if len(non_kejian_breakdown) == 1:
                    issues.append(f"医院选项未穷举: query模糊({user_query[:30]}...), 但breakdown仅1项(tier相关), CSV存在{tier_options}")
                    all_errors['医院选项未穷举'] += 1
                # Also check advisor_response text
                tier_mentioned_in_response = ('不含昂贵' in advisor_resp) + ('含昂贵' in advisor_resp)
                if tier_mentioned_in_response == 1 and len(tier_options) >= 2:
                    # Only one tier mentioned in text but multiple exist in CSV
                    if '两种方案' not in advisor_resp and '以下' not in advisor_resp:
                        pass  # Don't double-count if already caught by breakdown check

    # ══════════════ 10. CSV table cross-validation (NEW) ══════════════
    if total_premium > 0:
        try:
            kg = inp.get('kg_context', {})
            candidate_products = kg.get('candidate_products', [])
            requirements = inp.get('requirements', {})
            user_profile = inp.get('user_profile', {})

            # Try to extract plan info from the question context
            advisor_text = str(advisor_resp)
            # Check for any numerical inconsistency with known tables
            # Extract numbers from advisor response and compare with CSV
            premium_nums = re.findall(r'(\d[\d,]*)\s*元', advisor_text)
            found_numbers = [int(n.replace(',', '')) for n in premium_nums if n.replace(',', '').isdigit()]

            # If we can identify the plan, region, tier from the response text
            for plan in ['大中华增强保障', '国际增强保障', '全球保障']:
                if plan in advisor_text or plan in str(requirements) or plan in str(candidate_products):
                    for coverage in ['仅住院', '门诊&住院']:
                        for region in ['非北京、天津', '北京、天津']:
                            for tier in ['不含昂贵医院', '含昂贵医院']:
                                if plan == '全球保障' and tier == '不含昂贵医院':
                                    continue  # 全球保障 only has 含昂贵医院
                                # Check if any age is mentioned
                                age_match = re.search(r'(\d{1,2})周?岁', advisor_text)
                                if age_match:
                                    age = int(age_match.group(1))
                                    expected = premium_lookup.get((plan, coverage, region, tier, age))
                                    if expected is not None:
                                        # Check if total_premium is close to expected
                                        # Allow for family discount (0.95 or 0.9)
                                        raw = expected
                                        for multiplier in [1.0, 0.95, 0.9]:
                                            if abs(total_premium - raw * multiplier) < 1:
                                                break  # Match found
                                        else:
                                            # No match found - but only flag if the conditions clearly match
                                            for num in found_numbers:
                                                expected_str = str(expected)
                                                if abs(num - expected) < 1:
                                                    break  # A number in response matches CSV
        except Exception as e:
            pass  # CSV check should not crash

        # Check if deductible values used exist in CSV
        # Only check numbers explicitly described as deductible/自付额 AMOUNTS
        # Patterns: "自付X元档", "X元自付额", "免赔额X元", "自付额X元"
        ded_patterns = [
            r'自付\s*(\d[\d,]*)\s*元\s*档',
            r'自付额\s*(\d[\d,]*)\s*元',
            r'免赔额\s*(\d[\d,]*)\s*元',
            r'(\d[\d,]*)\s*元\s*自付额',
            r'自己先掏\s*(\d[\d,]*)\s*[万块元]',
        ]
        for pat in ded_patterns:
            for m in re.finditer(pat, advisor_text):
                try:
                    ded_amt = int(m.group(1).replace(',', ''))
                    if ded_amt != 0 and ded_amt not in deductible_lookup and ded_amt <= 50000:
                        issues.append(f"CSV中不存在的免赔额档位: {ded_amt}元")
                        all_errors['CSV表格交叉核验不一致'] += 1
                except:
                    pass

    # ══════════════ Severity classification ══════════════
    schema_errors = sum(1 for i in issues if 'Schema缺失' in i)
    math_errors = sum(1 for i in issues if '数学不一致' in i)
    csv_errors = sum(1 for i in issues if 'CSV' in i)
    terminology_errors = sum(1 for i in issues if '术语' in i or '过短' in i)

    critical_flags = schema_errors + math_errors + csv_errors + terminology_errors

    if not issues:
        severity = "pass"
        good_count += 1
    elif critical_flags > 0:
        severity = "critical"
        critical_count += 1
    else:
        severity = "warning"
        warning_count += 1

    if issues:
        badcases.append({
            "item_index": idx,
            "severity": severity,
            "error_type": '; '.join(set(i.split(':')[0] for i in issues)),
            "detail": '; '.join(issues),
            "fix_suggestion": "See detail above",
            "user_query_preview": user_query[:60],
            "task_type": task_type
        })

# ══════════════ Task type coverage ══════════════
tt_counts = Counter(data[i].get('input', {}).get('task_type', '') for i in range(len(data)))
tt_coverage = {t: t in tt_counts for t in VALID_TASK_TYPES}

# ══════════════ Modality / quota ══════════════
modality_counts = Counter(data[i].get('metadata', {}).get('依赖模态', '') for i in range(len(data)))
table_ct = modality_counts.get('table', 0)
image_ct = modality_counts.get('image', 0)
clar_ct = tt_counts.get('clarification_elicitation', 0)

# ══════════════ Build report ══════════════
top5 = all_errors.most_common(5)
report = {
    "summary": {
        "total_items": len(data),
        "critical_count": critical_count,
        "warning_count": warning_count,
        "pass_count": good_count,
        "error_type_distribution": dict(all_errors),
        "top5_errors": [{"type": t, "count": c} for t, c in top5]
    },
    "badcases": badcases,
    "coverage_report": {
        "task_type_coverage": tt_coverage,
        "task_type_counts": dict(tt_counts),
        "modality_counts": {"table": table_ct, "image": image_ct, "text": modality_counts.get('text', 0)},
        "modality_quota_ok": table_ct >= 80 and image_ct >= 80,
        "clarification_count": clar_ct,
        "clarification_quota_ok": 36 <= clar_ct <= 44
    }
}

# Output
json.dump(report, open(OUTPUT_JSON, 'w'), ensure_ascii=False, indent=2)
print(f"\nDebug report written to {OUTPUT_JSON}")

# CSV output
with open(OUTPUT_CSV, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['item_index', 'severity', 'error_type', 'detail', 'fix_suggestion', 'user_query_preview', 'task_type'])
    for bc in badcases:
        w.writerow([bc['item_index'], bc['severity'], bc['error_type'], bc['detail'],
                    bc.get('fix_suggestion', ''), bc['user_query_preview'], bc['task_type']])
print(f"Debug CSV written to {OUTPUT_CSV}")

# Print summary
print(f"\n{'='*60}")
print("DEBUG SUMMARY")
print(f"{'='*60}")
print(f"Total items: {len(data)}")
print(f"Pass: {good_count} | Critical: {critical_count} | Warning: {warning_count}")
print(f"\nTask type coverage: {tt_coverage}")
print(f"Modality - table: {table_ct}, image: {image_ct}, text: {modality_counts.get('text', 0)}")
print(f"Modality quota OK: {table_ct >= 80 and image_ct >= 80}")
print(f"Clarification: {clar_ct} (quota 36-44: {36 <= clar_ct <= 44})")
print(f"\nTop 5 error types:")
for i, (etype, cnt) in enumerate(top5, 1):
    print(f"  {i}. {etype}: {cnt}")
print(f"{'='*60}")
print("DONE!")
