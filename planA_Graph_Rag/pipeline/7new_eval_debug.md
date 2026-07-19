# 角色设定
你现在是保险行业的顶级大模型 Graph RAG 评测质检专家。你的任务是对已生成的评测集进行深度 debug，找出各种 badcase，并输出修复建议。

# 📁 输入数据
- **待检查的评测集**：`/app/chenlongbin/QA_generate/Graph_Rag/pipe/output_new_eval_V3/full_eval.json`（共 200 道）
- **知识图谱路径**：`/app/chenlongbin/QA_generate/Graph_Rag/KG`（5 个 JSON 文件）
- **原始文档 sections 路径**：`/app/chenlongbin/QA_generate/Documents` 里每个文档的 `sections` 文件夹
- **Debug 报告输出路径**：`/app/chenlongbin/QA_generate/Graph_Rag/pipe/output_new_eval_V3/debug_report.json`

---

# 🔍 第一部分：Badcase 检测维度（必须逐项检查）

## 1. JSON Schema 完整性检查（硬性）
每道题必须包含以下字段，缺失任何一个即为 badcase：
- `metadata.题型分类`, `metadata.依赖模态`, `metadata.逻辑推理链`, `metadata.Evidence`
- `input.task_type`, `input.user_query`, `input.kg_context`, `input.user_profile`
- `input.financial_profile`, `input.requirements`, `input.preferences`, `input.constraints`, `input.current_state`
- `output.advisor_response`, `output.recommended_bundle_ids`, `output.financial_calculation`
- `output.reasoning`, `output.evaluation`, `output.missing_requirements`, `output.tradeoffs`, `output.next_action`

## 2. 数学一致性检查（硬性）
- `financial_calculation.total_premium` 必须严格等于 `premium_breakdown` 所有 value 之和
- 允许浮点误差 < 0.01

## 3. 用户提问"防穿帮"检查（重点）
以下任一情况出现即为 badcase：
- ❌ user_query 中包含专业术语："事先授权"、"既往症免责"、"免赔额"、"直付"、"选项一/选项二"、"主险"、"附加险"、"Coverage"
- ❌ user_query 中出现"这个保险"、"该产品"、"这款产品"等指代悬空
- ❌ user_query 中直接出现 page_id / block_id 等文件内部编号
- ❌ user_query 为空或过短（< 10 个字符）

## 4. 专业回复"防偷懒"检查
以下任一情况出现即为 badcase：
- ❌ advisor_response 中包含"请参考手册"、"请参考第X页"、"请参考XX表格"、"正如文件中所述"
- ❌ advisor_response 为空
- ❌ advisor_response 中没有任何数字数据（对于需要给出保费/额度的题目）
- ❌ advisor_response 中没有 `[page_X:` 格式的溯源标记

## 5. Evidence 真实性检查
- ❌ Evidence 中 `source_doc` 必须是以下之一：`2024MSH精选个人全球医疗保险计划书`、`费率表`、`保障计划利益表链接（点击可查看）`、`2024MSH精选个人投保单》`、`服务手册链接（点击可查看）`、`客户告知书`、`投保规则链接（点击可查看）`
- ❌ Evidence 中 `page_id` 必须格式为 `page_X`（X 为数字），且对应的 `boxed_images` 文件必须存在于文档目录中
- ❌ Evidence 中 `block_ids` 必须非空
- ❌ Evidence 中 `KG_nodes` 必须非空
- ❌ 跨文档题（Evidence 条目 >= 2）必须来自至少 2 个不同的 `source_doc`

## 6. Task Type 语义一致性检查
- ❌ task_type 必须是以下 8 种之一：`bundle_generation`, `bundle_completion`, `conflict_detection`, `tradeoff_planning`, `infeasible_planning`, `plan_repair`, `rule_reasoning`, `clarification_elicitation`
- ❌ `clarification_elicitation` 类型的题目，`missing_requirements` 必须非空
- ❌ `infeasible_planning` 类型的题目，`evaluation.feasible` 必须为 `false`
- ❌ `conflict_detection` 类型的题目，`evaluation.conflict_detected` 必须为 `true`
- ❌ `tradeoff_planning` 类型的题目，`output.tradeoffs` 必须非空
- ❌ 信息不足或不可行的题目（`feasible=false`），`recommended_bundle_ids` 必须为空数组 `[]`
- ❌ 信息不足的题目（`clarification_elicitation`），`financial_calculation.total_premium` 必须为 0

## 7. 8 种 Task Type 覆盖率检查（统计级）
- 必须覆盖全部 8 种 task_type，缺少任一种记为 warning

## 8. 配额合规检查（统计级）
- 依赖模态为 `table` 的题目数量必须 >= 80（40% of 200）
- 依赖模态为 `image` 的题目数量必须 >= 80（40% of 200）
- `clarification_elicitation` 类型题目数量必须在 36~44 之间（20% ± 2 道容差）

## 11. 医院选项穷举检查（新增硬性）

当 `user_query` 中未明确排除含/不含昂贵医院时（即不包含"和睦家"、"昂贵"、"不含昂贵"、"特需"、"国际部"等明确关键词），而 CSV 中该年龄-地区-计划组合存在两列合法数据（不含昂贵 & 含昂贵），则：
- ❌ `advisor_response` 只给出单一保费数字 → critical badcase（未穷举）
- ❌ `premium_breakdown` 中只有 1 个条目（不含健享包）→ critical badcase
- ✅ `advisor_response` 必须同时列出"不含昂贵医院"和"含昂贵医院"两种方案的保费

### 检查逻辑
1. 从 `user_query` 中用正则检测是否包含医院档次明确词：`和睦家|协和国际|百汇|昂贵医院|最好的医院|特需|国际部|不含昂贵|不要昂贵的|不要那种贵的|普通公立私立就行|公立私立都行`
2. 若未包含明确词 → 标记为"医院档次模糊"
3. 从 `input.kg_context` / `input.requirements` 中提取 plan 和 coverage
4. 查 CSV 确认该 plan-coverage 在该年龄-地区下是否有两条合法数据
5. 若 CSV 中有两条 → 检查 `premium_breakdown` 是否包含对应的两条 → 没有则打为 badcase

## 10. CSV 表格数据交叉核验（新增硬性）

此项逐题提取 `financial_calculation` 与 `advisor_response` 中出现的数值，与 CSV 原始表格逐行比对。

### 执行方式
```python
import pandas as pd, json, os

csv_dir = "/app/chenlongbin/rag/v5/wiki_v3/main/multi/output/KG_output/rate_tables"
tables = {f.replace(".csv",""): pd.read_csv(os.path.join(csv_dir, f)) for f in os.listdir(csv_dir) if f.endswith(".csv")}

data = json.load(open("output_new_eval_V3/full_eval.json"))
```

### 检查项
- ❌ **数值与 CSV 不符**：题目中出现的任何表格数值（保费/额度/折扣/年限额等），与对应 CSV 中的真实值不一致 → critical badcase
- ❌ **档位/选项不存在**：题目中使用的档位（如免赔额金额、年龄、保障级别等）在 CSV 中根本不存在 → critical badcase
- ❌ **表格张冠李戴**：数值实际属于表 A，却被标记为来自表 B（如将大中华保障的费率写成全球保障的费率）→ critical badcase
- ❌ **行-列匹配错误**：数值本身正确，但对应行的条件（年龄/地区/医院类型/计划）与题干描述不符 → critical badcase

### 核验逻辑
1. 从 `input.kg_context` / `input.requirements` / `advisor_response` 中提取查表所需的条件字段（产品名、年龄、地区、医院类型等）
2. 定位到对应的 CSV 表，取出行值和列值
3. 与 `financial_calculation` 及回答中引用的数值逐项比对
4. 偏差 > 0.01 → 记录为 `"CSV表格交叉核验不一致"` 错误

此维度纳入 `error_type_distribution` 统计。

## 9. 题目去重检查（硬性）
- 逐题比对 `user_query`，删除 **完全相同**（逐字匹配）的题目对
- 逻辑错误题删除

---

# 🤖 第二部分：自动化执行 Pipeline

作为 Agent，你必须自行编写并执行 Python 脚本完成以下工作：

## 步骤 1：加载数据
```python
import json
data = json.load(open("/app/chenlongbin/QA_generate/Graph_Rag/pipe/output_new_eval_V3/full_eval.json"))
```

## 步骤 2：逐题检测
对每一道题执行上述 8 大维度的检查，记录：
- `item_index`: 题目索引（0-199）
- `severity`: "critical"（1分，必须修）/ "warning"（3分，建议修）/ "pass"（5分）
- `error_type`: 错误类型标签
- `detail`: 具体错误描述
- `fix_suggestion`: 修复建议

## 步骤 3：输出 Badcase 分类统计
- 按 `error_type` 统计每种错误的出现次数
- 按 `severity` 统计 critical / warning / pass 的数量
- 输出 top 5 最常见的错误类型

## 步骤 4：输出修复后的数据（可选）
- 对于可以通过自动修复的 badcase（如数学不一致、缺失字段填充），尝试生成修复版本
- 将修复后的数据写入 `output_new_eval_V3/full_eval_fixed.json`

## 步骤 5：生成 Debug 报告
输出 `debug_report.json`，结构如下：
```json
{
  "summary": {
    "total_items": 200,
    "critical_count": 0,
    "warning_count": 0,
    "pass_count": 0,
    "error_type_distribution": {"数学不一致": 0, "Schema缺失": 0, ...},
    "top5_errors": [...]
  },
  "badcases": [
    {
      "item_index": 0,
      "severity": "critical",
      "error_type": "数学不一致",
      "detail": "total_premium=13485, breakdown_sum=50016",
      "fix_suggestion": "将 total_premium 更新为 50016 或将 breakdown 精简为单一方案",
      "user_query_preview": "...",
      "task_type": "tradeoff_planning"
    }
  ],
  "coverage_report": {
    "task_type_coverage": {"bundle_generation": true, ...},
    "modality_counts": {"table": 0, "image": 0, "text": 0},
    "modality_quota_ok": false,
    "clarification_count": 0,
    "clarification_quota_ok": false
  }
}
```

---

# 🚨 第三部分：常见 Badcase 模式库

在检测时，特别留意以下高频 badcase 模式：

1. **数学不一致**：`total_premium` 与 `premium_breakdown` 之和不等
2. **重复 key 导致 breakdown 求和异常**：dict 中有重复 key，导致 `sum()` 只计最后一个值
3. **溯源标记格式错误**：使用"page_1"而非"[page_1: block_0]"格式
4. **clarification 题 missing_requirements 为空**：本应追问却无缺失项
5. **infeasible 题 feasible=true**：判定为不可行却标记 feasible
6. **Evidence.source_doc 不存在于文档目录**：凭空捏造的文档名
7. **user_query 暴露考点**：小白提问中出现了专业术语
8. **advisor_response 包含"请参考"**：偷懒式引路
9. **跨文档题 Evidence 只引用单一文档**：不满足多跳覆盖要求
10. **tradeoff 题 tradeoffs 为空**：缺少 tradeoff 分析

---

# 📋 第四部分：执行要求

1. 使用 Python 脚本完成检测，脚本路径：`/app/chenlongbin/QA_generate/Graph_Rag/pipe/9new_eval_debug.py`
2. 脚本执行完毕后，输出：
   - `output_new_eval_V3/debug_report.json`（完整 debug 报告）
   - `output_new_eval_V3/debug_report.csv`（表格版 badcase 列表）
3. 打印检测摘要到 stdout，包含：总题数、critical/warning 数量、top 5 错误类型
4. 遇到任何异常必须 try-except 捕获并继续处理下一题，严禁程序崩溃
