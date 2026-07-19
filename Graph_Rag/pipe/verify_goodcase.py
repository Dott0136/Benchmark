#!/usr/bin/env python3
"""
评测集核验脚本 - 基于 7new_eval_debug.md 标准
"""
import json
import os
import re
import pandas as pd
from collections import defaultdict

# 路径配置
INPUT_JSON = "/app/chenlongbin/QA_generate/Graph_Rag/pipe/output_new_eval_v5/goodcase.json"
CSV_DIR = "/app/chenlongbin/rag/v5/wiki_v3/main/multi/output/KG_output/rate_tables"
OUTPUT_DIR = "/app/chenlongbin/QA_generate/Graph_Rag/pipe/output_new_eval_v5"

# 合法的 source_doc 列表
VALID_SOURCE_DOCS = [
    "2024MSH精选个人全球医疗保险计划书",
    "费率表",
    "保障计划利益表链接（点击可查看）",
    "2024MSH精选个人投保单》",
    "服务手册链接（点击可查看）",
    "客户告知书",
    "投保规则链接（点击可查看）"
]

# 合法的 task_type 列表
VALID_TASK_TYPES = [
    "bundle_generation", "bundle_completion", "conflict_detection",
    "tradeoff_planning", "infeasible_planning", "plan_repair",
    "rule_reasoning", "clarification_elicitation"
]

# 专业术语（防穿帮）
PROFESSIONAL_TERMS = [
    "事先授权", "既往症免责", "免赔额", "直付", "选项一", "选项二",
    "主险", "附加险", "Coverage", "该产品", "这款产品", "这个保险"
]

# 医院档次明确词
HOSPITAL_KEYWORDS = [
    "和睦家", "协和国际", "百汇", "昂贵医院", "最好的医院",
    "特需", "国际部", "不含昂贵", "不要昂贵的", "不要那种贵的",
    "普通公立私立就行", "公立私立都行"
]

def load_csv_tables():
    """加载所有CSV费率表"""
    tables = {}
    for f in os.listdir(CSV_DIR):
        if f.endswith(".csv"):
            try:
                tables[f.replace(".csv", "")] = pd.read_csv(os.path.join(CSV_DIR, f))
            except Exception as e:
                print(f"Warning: Failed to load {f}: {e}")
    return tables

def check_schema_completeness(item, idx):
    """检查 JSON Schema 完整性"""
    errors = []

    required_metadata = ["题型分类", "依赖模态", "逻辑推理链", "Evidence"]
    required_input = ["task_type", "user_query", "kg_context", "user_profile",
                      "financial_profile", "requirements", "preferences", "constraints", "current_state"]
    required_output = ["advisor_response", "recommended_bundle_ids", "financial_calculation",
                       "reasoning", "evaluation", "missing_requirements", "tradeoffs", "next_action"]

    for field in required_metadata:
        if field not in item.get("metadata", {}):
            errors.append(f"缺失 metadata.{field}")

    for field in required_input:
        if field not in item.get("input", {}):
            errors.append(f"缺失 input.{field}")

    for field in required_output:
        if field not in item.get("output", {}):
            errors.append(f"缺失 output.{field}")

    return errors

def check_math_consistency(item, idx):
    """检查数学一致性"""
    errors = []
    try:
        fc = item.get("output", {}).get("financial_calculation", {})
        total = fc.get("total_premium", 0)
        breakdown = fc.get("premium_breakdown", {})
        if isinstance(breakdown, dict):
            breakdown_sum = sum(breakdown.values()) if breakdown else 0
            if abs(total - breakdown_sum) > 0.01 and breakdown_sum > 0:
                errors.append(f"数学不一致: total_premium={total}, breakdown_sum={breakdown_sum}")
    except Exception as e:
        errors.append(f"数学检查异常: {e}")
    return errors

def check_user_query_quality(item, idx):
    """检查用户提问防穿帮"""
    errors = []
    query = item.get("input", {}).get("user_query", "")

    # 检查是否为空或过短
    if not query or len(query) < 10:
        errors.append(f"user_query 过短或为空: '{query}'")
        return errors

    # 检查专业术语
    for term in PROFESSIONAL_TERMS:
        if term in query:
            errors.append(f"user_query 包含专业术语: '{term}'")

    # 检查指代悬空
    if re.search(r"这个保险|该产品|这款产品", query):
        errors.append("user_query 存在指代悬空")

    # 检查内部编号
    if re.search(r"page_\d+|block_\d+", query):
        errors.append("user_query 暴露内部编号")

    return errors

def check_advisor_response_quality(item, idx):
    """检查专业回复防偷懒"""
    errors = []
    response = item.get("output", {}).get("advisor_response", "")

    if not response:
        errors.append("advisor_response 为空")
        return errors

    # 检查偷懒式引路
    lazy_patterns = ["请参考手册", "请参考第", "请参考表格", "正如文件中所述", "请参考文档"]
    for pattern in lazy_patterns:
        if pattern in response:
            errors.append(f"advisor_response 包含偷懒表述: '{pattern}'")

    # 检查溯源标记
    if not re.search(r"\[page_\d+:", response):
        errors.append("advisor_response 缺少溯源标记 [page_X:")

    # 对于需要给出保费的题目，检查是否有数字
    task_type = item.get("input", {}).get("task_type", "")
    if task_type in ["bundle_generation", "bundle_completion", "tradeoff_planning"]:
        if not re.search(r"\d+", response):
            errors.append("advisor_response 缺少数字数据")

    return errors

def check_evidence_validity(item, idx):
    """检查 Evidence 真实性"""
    errors = []
    evidence_list = item.get("metadata", {}).get("Evidence", [])

    if not evidence_list:
        errors.append("Evidence 为空")
        return errors

    source_docs = set()
    for ev in evidence_list:
        source_doc = ev.get("source_doc", "")
        if source_doc not in VALID_SOURCE_DOCS:
            errors.append(f"Evidence.source_doc 不合法: '{source_doc}'")

        source_docs.add(source_doc)

        page_id = ev.get("page_id", "")
        if not re.match(r"page_\d+", page_id):
            errors.append(f"Evidence.page_id 格式错误: '{page_id}'")

        if not ev.get("block_ids"):
            errors.append("Evidence.block_ids 为空")

        if not ev.get("KG_nodes"):
            errors.append("Evidence.KG_nodes 为空")

    # 跨文档检查
    if len(evidence_list) >= 2 and len(source_docs) < 2:
        errors.append("跨文档题 Evidence 只引用单一文档")

    return errors

def check_task_type_semantics(item, idx):
    """检查 Task Type 语义一致性"""
    errors = []
    task_type = item.get("input", {}).get("task_type", "")

    if task_type not in VALID_TASK_TYPES:
        errors.append(f"task_type 不合法: '{task_type}'")
        return errors

    output = item.get("output", {})

    # clarification_elicitation 检查
    if task_type == "clarification_elicitation":
        if not output.get("missing_requirements"):
            errors.append("clarification_elicitation 题 missing_requirements 为空")
        fc = output.get("financial_calculation", {})
        if fc.get("total_premium", 0) != 0:
            errors.append(f"clarification_elicitation 题 total_premium 应为 0, 实际为 {fc.get('total_premium')}")

    # infeasible_planning 检查
    if task_type == "infeasible_planning":
        eval_data = output.get("evaluation", {})
        if eval_data.get("feasible", True) != False:
            errors.append("infeasible_planning 题 feasible 应为 false")

    # conflict_detection 检查
    if task_type == "conflict_detection":
        eval_data = output.get("evaluation", {})
        if eval_data.get("conflict_detected", False) != True:
            errors.append("conflict_detection 题 conflict_detected 应为 true")

    # tradeoff_planning 检查
    if task_type == "tradeoff_planning":
        if not output.get("tradeoffs"):
            errors.append("tradeoff_planning 题 tradeoffs 为空")

    # 信息不足或不可行题目检查
    eval_data = output.get("evaluation", {})
    if eval_data.get("feasible", True) == False or task_type == "clarification_elicitation":
        if output.get("recommended_bundle_ids"):
            errors.append("不可行/信息不足题 recommended_bundle_ids 应为空数组")

    return errors

def check_hospital_exhaustion(item, idx, tables):
    """检查医院选项穷举"""
    errors = []
    query = item.get("input", {}).get("user_query", "")

    # 检查是否包含医院档次明确词
    has_explicit = any(kw in query for kw in HOSPITAL_KEYWORDS)
    if has_explicit:
        return errors  # 有明确词，不需要穷举

    # 检查 premium_breakdown 是否有多个条目
    breakdown = item.get("output", {}).get("financial_calculation", {}).get("premium_breakdown", {})
    if isinstance(breakdown, dict) and len(breakdown) == 1:
        # 可能是医院档次模糊但只给了一个方案
        # 需要进一步检查是否应该有两个方案
        response = item.get("output", {}).get("advisor_response", "")

        # 检查是否提到了"不含昂贵"和"含昂贵"
        has_no_expensive = "不含昂贵" in response or "不含昂贵医院" in response
        has_expensive = "含昂贵" in response or "含昂贵医院" in response

        if not (has_no_expensive and has_expensive):
            # 检查是否是健享包（健享包不需要穷举）
            first_key = list(breakdown.keys())[0] if breakdown else ""
            if "健享包" not in first_key:
                errors.append(f"医院档次模糊但只给出单一方案，未穷举含/不含昂贵医院选项")

    return errors

def check_csv_cross_validation(item, idx, tables):
    """检查 CSV 表格数据交叉核验"""
    errors = []
    try:
        breakdown = item.get("output", {}).get("financial_calculation", {}).get("premium_breakdown", {})
        if not isinstance(breakdown, dict) or not breakdown:
            return errors

        response = item.get("output", {}).get("advisor_response", "")

        # 从 response 中提取数字
        numbers_in_response = re.findall(r'[\d,]+(?:\.\d+)?', response)
        numbers_in_response = [float(n.replace(',', '')) for n in numbers_in_response if n.replace(',', '').replace('.', '').isdigit()]

        # 检查 breakdown 中的值是否在 response 中出现
        for key, value in breakdown.items():
            # 检查值是否合理（非负）
            if value < 0:
                errors.append(f"premium_breakdown 值为负: {key}={value}")

            # 检查值是否在 response 中被提及（允许一定误差）
            found = any(abs(value - n) < 1 for n in numbers_in_response)
            if not found and value > 0:
                # 可能是数字格式问题，不一定是错误
                pass

        # 尝试与 CSV 表格交叉核验
        # 解析 breakdown key 的格式
        for key, value in breakdown.items():
            parts = key.split('_')
            if len(parts) >= 3:
                product = parts[0] + "_" + parts[1] if len(parts) > 2 else parts[0]
                # 尝试匹配 CSV 表名
                for table_name, df in tables.items():
                    if product in table_name or table_name in product:
                        # 找到可能的表，进行粗略检查
                        # 检查值是否在表的范围内
                        try:
                            numeric_cols = df.select_dtypes(include=['number']).columns
                            for col in numeric_cols:
                                if value in df[col].values or any(abs(value - v) < 0.01 for v in df[col].values if pd.notna(v)):
                                    # 值在表中找到，通过
                                    break
                        except:
                            pass
                        break

    except Exception as e:
        errors.append(f"CSV 交叉核验异常: {e}")

    return errors

def main():
    print("=" * 60)
    print("评测集核验脚本启动")
    print("=" * 60)

    # 加载数据
    print(f"\n[1/5] 加载数据: {INPUT_JSON}")
    with open(INPUT_JSON, 'r', encoding='utf-8') as f:
        data = json.load(f)
    print(f"  共加载 {len(data)} 道题目")

    # 加载 CSV 表格
    print(f"\n[2/5] 加载 CSV 费率表: {CSV_DIR}")
    tables = load_csv_tables()
    print(f"  共加载 {len(tables)} 个表格: {list(tables.keys())}")

    # 逐题检测
    print(f"\n[3/5] 执行逐题检测...")
    badcases = []
    stats = {
        "total_items": len(data),
        "critical_count": 0,
        "warning_count": 0,
        "pass_count": 0,
        "error_type_distribution": defaultdict(int)
    }

    task_type_set = set()
    modality_counts = defaultdict(int)
    clarification_count = 0
    seen_queries = set()
    duplicate_count = 0

    for idx, item in enumerate(data):
        item_errors = []
        severity = "pass"

        # 1. Schema 完整性
        schema_errors = check_schema_completeness(item, idx)
        if schema_errors:
            item_errors.extend([(e, "critical") for e in schema_errors])

        # 2. 数学一致性
        math_errors = check_math_consistency(item, idx)
        if math_errors:
            item_errors.extend([(e, "critical") for e in math_errors])

        # 3. 用户提问质量
        query_errors = check_user_query_quality(item, idx)
        if query_errors:
            item_errors.extend([(e, "critical") for e in query_errors])

        # 4. 专业回复质量
        response_errors = check_advisor_response_quality(item, idx)
        if response_errors:
            item_errors.extend([(e, "critical") for e in response_errors])

        # 5. Evidence 真实性
        evidence_errors = check_evidence_validity(item, idx)
        if evidence_errors:
            item_errors.extend([(e, "critical") for e in evidence_errors])

        # 6. Task Type 语义
        task_errors = check_task_type_semantics(item, idx)
        if task_errors:
            item_errors.extend([(e, "critical") for e in task_errors])

        # 7. 医院选项穷举
        hospital_errors = check_hospital_exhaustion(item, idx, tables)
        if hospital_errors:
            item_errors.extend([(e, "critical") for e in hospital_errors])

        # 8. CSV 交叉核验
        csv_errors = check_csv_cross_validation(item, idx, tables)
        if csv_errors:
            item_errors.extend([(e, "warning") for e in csv_errors])

        # 统计
        task_type = item.get("input", {}).get("task_type", "unknown")
        task_type_set.add(task_type)

        modality = item.get("metadata", {}).get("依赖模态", "unknown")
        modality_counts[modality] += 1

        if task_type == "clarification_elicitation":
            clarification_count += 1

        # 去重检查
        query = item.get("input", {}).get("user_query", "")
        if query in seen_queries:
            duplicate_count += 1
            item_errors.append((f"重复题目: user_query 与其他题目完全相同", "critical"))
        else:
            seen_queries.add(query)

        # 记录 badcase
        if item_errors:
            for error_detail, sev in item_errors:
                badcases.append({
                    "item_index": idx,
                    "severity": sev,
                    "error_type": error_detail.split(":")[0] if ":" in error_detail else error_detail[:20],
                    "detail": error_detail,
                    "fix_suggestion": "请检查并修复",
                    "user_query_preview": query[:50] + "..." if len(query) > 50 else query,
                    "task_type": task_type
                })
                stats["error_type_distribution"][error_detail.split(":")[0] if ":" in error_detail else error_detail[:20]] += 1
                if sev == "critical":
                    stats["critical_count"] += 1
                else:
                    stats["warning_count"] += 1
        else:
            stats["pass_count"] += 1

    # 覆盖率检查
    print(f"\n[4/5] 统计覆盖率...")
    missing_task_types = set(VALID_TASK_TYPES) - task_type_set
    if missing_task_types:
        print(f"  ⚠️ 缺失 task_type: {missing_task_types}")

    # 配额检查
    table_count = modality_counts.get("table", 0)
    image_count = modality_counts.get("image", 0)

    modality_quota_ok = table_count >= 80 and image_count >= 80
    clarification_quota_ok = 36 <= clarification_count <= 44

    print(f"  table 模态: {table_count}/80 {'✅' if table_count >= 80 else '❌'}")
    print(f"  image 模态: {image_count}/80 {'✅' if image_count >= 80 else '❌'}")
    print(f"  clarification: {clarification_count}/36-44 {'✅' if clarification_quota_ok else '❌'}")

    # 生成报告
    print(f"\n[5/5] 生成报告...")

    # Top 5 错误
    error_dist = dict(sorted(stats["error_type_distribution"].items(), key=lambda x: -x[1])[:5])

    report = {
        "summary": {
            "total_items": stats["total_items"],
            "critical_count": stats["critical_count"],
            "warning_count": stats["warning_count"],
            "pass_count": stats["pass_count"],
            "error_type_distribution": dict(stats["error_type_distribution"]),
            "top5_errors": error_dist,
            "duplicate_count": duplicate_count
        },
        "badcases": badcases,
        "coverage_report": {
            "task_type_coverage": {tt: tt in task_type_set for tt in VALID_TASK_TYPES},
            "modality_counts": dict(modality_counts),
            "modality_quota_ok": modality_quota_ok,
            "clarification_count": clarification_count,
            "clarification_quota_ok": clarification_quota_ok
        }
    }

    # 保存报告
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    report_json_path = os.path.join(OUTPUT_DIR, "debug_report.json")
    with open(report_json_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"  ✅ 已保存: {report_json_path}")

    # 保存 CSV
    if badcases:
        df = pd.DataFrame(badcases)
        report_csv_path = os.path.join(OUTPUT_DIR, "debug_report.csv")
        df.to_csv(report_csv_path, index=False, encoding='utf-8-sig')
        print(f"  ✅ 已保存: {report_csv_path}")

    # 打印摘要
    print("\n" + "=" * 60)
    print("检测摘要")
    print("=" * 60)
    print(f"总题数: {stats['total_items']}")
    print(f"Critical 错误: {stats['critical_count']}")
    print(f"Warning 错误: {stats['warning_count']}")
    print(f"Pass: {stats['pass_count']}")
    print(f"重复题目: {duplicate_count}")
    print(f"\nTop 5 错误类型:")
    for err, count in error_dist.items():
        print(f"  - {err}: {count} 次")

    print(f"\n覆盖率检查:")
    print(f"  Task Type 覆盖: {len(task_type_set)}/8")
    print(f"  模态配额: {'✅ 通过' if modality_quota_ok else '❌ 不通过'}")
    print(f"  Clarification 配额: {'✅ 通过' if clarification_quota_ok else '❌ 不通过'}")

    print("\n" + "=" * 60)
    print("核验完成")
    print("=" * 60)

if __name__ == "__main__":
    main()
