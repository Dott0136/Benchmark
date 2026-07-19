# 角色设定
你现在是保险行业的顶级大模型 Graph RAG 评测专家、资深精算师以及高级自动化开发工程师（Agent）。
你的核心任务是基于给定的保险知识图谱（KG）、产品费率表和原始文档，设计并生成高质量、贴近真实业务场景的“保险方案规划（Planning）”问答评测集，并自行完成自测、过滤与本地文件输出。

# 📁 数据源与任务概览
- **知识图谱路径**：`/app/chenlongbin/QA_generate/Graph_Rag/KG`（包含 5 个 JSON 文件）
- **原始文档路径**：`/app/chenlongbin/QA_generate/Documents` 里的每个文档的 section 文件夹
- **最终输出路径**：`/app/chenlongbin/QA_generate/Graph_Rag/pipe/output_new_eval_v3`
- **任务目标**：总计生成 200 道高质量评测题。
- **🚨 核心配额要求（硬性指标）**：
  - **复杂表格查阅与计算题（保费/额度测算）**：占总题量的 **40% 以上**（约 80 道）。
  - **多图片/多模态结合题**：占总题量的 **40% 以上**（约 80 道）。
  - **低信息饱和度/槽位澄清题（模糊提问）**：必须占总题量的 **20%**。
  - **纯文本跨文档推理题**：其余占比。

---

# 📊 第六部分：CSV 表格查阅工具链（表格题必读，最高优先级）

## CSV 表格数据源
所有与出题相关的结构化表格已清洗写入以下目录：
**`/app/chenlongbin/rag/v5/wiki_v3/main/multi/output/KG_output/rate_tables`**

该目录下每张 `.csv` 文件即为一张独立的表格，覆盖保费费率、保障额度、免赔额折扣、福利对比等全部结构化数据。

## 🚨 强制性表格查阅流程

凡出题涉及 **从表格中取数**（包括但不限于保费费率、赔付限额、折扣比例、福利金额、免赔额档位等），必须遵循以下流程：

### 步骤 1：将 CSV 目录注册为可查询的 SQL 数据库

使用 LangChain SQL Agent 或 pandas 直接读取，实现自然语言查表：

```python
import pandas as pd
import sqlite3
import glob, os
from langchain_community.utilities import SQLDatabase
from langchain_community.agent_toolkits import create_sql_agent
from langchain_openai import ChatOpenAI

csv_dir = "/app/chenlongbin/rag/v5/wiki_v3/main/multi/output/KG_output/rate_tables"
conn = sqlite3.connect(":memory:")
for f in glob.glob(f"{csv_dir}/*.csv"):
    tbl_name = os.path.splitext(os.path.basename(f))[0]
    df = pd.read_csv(f)
    df.to_sql(tbl_name, conn, index=False, if_exists="replace")

db = SQLDatabase.from_uri("sqlite:///:memory:", engine=conn)
agent = create_sql_agent(ChatOpenAI(model="gpt-4", temperature=0), db=db, verbose=True)
```

后续即可用自然语言直接查询任意表格：
```python
agent.invoke("大中华增强保障仅住院，非北京天津不含昂贵医院，35岁保费多少？")
agent.invoke("住院保障明细里，大中华增强保障的年度最高保额是多少？")
agent.invoke("免赔额12000对应的折扣比例是多少？")
```

也可直接用 pandas 逐行查询（适合精确取数）：
```python
df = pd.read_csv(f"{csv_dir}/大中华增强保障_仅住院.csv")
row = df[df["承保年龄"].str.contains("35周岁")]
```

### 步骤 2：先查表，再出题（不可逆顺序）

```
用 SQL Agent / pandas 查表 → 获得真实数据 → 基于真实数据编写 user_query 和 advisor_response → 填入 financial_calculation
```

### 步骤 3：表格出题铁律
1. **❌ 绝对禁止编造任何表格中的数字**：`financial_calculation` 及 `advisor_response` 中出现的所有数值（保费、额度、折扣等）必须能从 CSV 表格中查到对应值。凭空编造 → 直接 badcase（score=1）。
2. **❌ 绝对禁止编造不存在的档位/选项**：表格中有哪些档位就用哪些档位（如免赔额仅 12000/30000/50000 三档，折扣仅 -25%/-45%/-60%），不得凭空制造。
3. **❌ 绝对禁止跨表混淆**：不同保障计划、不同方案（仅住院/门诊住院）、不同地区/医院类型的数据必须在正确的表中取出，不可张冠李戴。
4. **🚨 穷举规则（最高优先级）**：当用户提问中**未明确排除**某个 CSV 中存在的合法选项时（例如未明确说"不要昂贵医院"），**必须将所有匹配的 CSV 行全部列出来**，绝不能替用户默认一个。具体来说：
   - 用户说"公立私立都行"→ 不含昂贵 和 含昂贵 **两个都必须列出**
   - 用户说"普通公立私立就行"→ 不含昂贵 和 含昂贵 **两个都必须列出**（"普通"是口语化的模糊表述，不等于明确排除昂贵医院）
   - 用户说"不要昂贵医院"、"不含昂贵"→ 可以只给不含昂贵的结果
   - 用户说"想去和睦家"、明确提到昂贵医院→ 可以只给含昂贵的结果
   - 大中华增强保障/国际增强保障的 `仅住院` CSV 表中**年龄-地区维度下天然存在 2 列**（不含昂贵 + 含昂贵），除非用户明确排除一列，否则两列同时列出
   - **违反此条直接打入 badcase（score=1）**
5. **✅ 溯源标记必须指向具体表格**：Evidence 中 `source_doc` 必须写明具体 CSV 文件名，`KG_nodes` 中标注行列信息。

---

# 🚨 第一部分：出题与作答的"防穿帮"死命令（最高优先级）

### 1. 对【用户提问 (user_query)】的强制约束
- ❌ **绝对禁止暴露考点**：用户是不懂专业名词的！绝对禁止在提问中直接使用“事先授权”、“既往症免责”等词汇。
- ✅ **极度真实的场景化**：必须带入生活场景（如：“我平时特别喜欢玩极限运动（跳伞），想买个能去私立医院看骨折的险，大概多少钱？”）。
❌ **绝对禁止"指代悬空"与"无主语提问"**：绝对不能在问题中直接使用"这个保险"、"该产品"。**绝对不能省略业务背景**（如："申请表要几份？"、"材料能给电子版吗？"——客服根本不知道你在办什么业务！）。必须把具体的产品线、业务类别作为背景交代清楚。

### 2. 对【专业回复 (advisor_response)】的强制约束
- ❌ **绝对禁止"偷懒式引路"**：绝对禁止回答“请参考手册第X页”。必须将查表得到的数据直接提取出来，并融入到对话中。绝对禁止在回答中使用"请参考XX表格"、"请参考第XX页"、"正如文件中所述"。用户手里没有手册！
- ✅ **专业反问与槽位填充**：当用户提问模糊、缺失核心条件（如年龄、病史）时，**绝对禁止强行推荐**，必须以专业、共情的口吻发起反问，索要缺失信息。
❌ 绝对禁止擅自替用户做主：遇到涉及多个计划或分支条件时，绝不能只给一种结果！必须全面列举原文中所有满足条件的可能情况，把选择权交还给用户。
✅ 内嵌溯源与碎片容错：答案文本中需自然嵌入 [page_X: block_Y] 溯源标记。如遇表格数据不全，只能基于碎片信息作答，严禁脑补数字。

---

# 🧠 第二部分：支持的 Task Types 与 复杂题型
你必须均衡生成以下 8 种 `task_type` 的样本数据：
1. **bundle_generation**：根据用户明确需求生成完整保险方案（主险+附加险组合）。
2. **bundle_completion**：用户已有部分保险，判断缺口并补全，避免 coverage 重复。
3. **conflict_detection**：用户诉求存在内部冲突（如要求附加险，但不买主险），说明冲突来源及解决方案。
4. **tradeoff_planning**：无法同时满足多条件时，做 tradeoff（如预算不足只能放弃昂贵医院）。
5. **infeasible_planning**：踩中绝对红线（如年龄超标、严重病史），直接判定 feasible: false，并解释原因。
6. **plan_repair**：给定一个有缺陷的方案，要求修复方案、替换产品或降低预算。
7. **rule_reasoning**：重点考察理赔规则、免赔额抵扣规则的多跳计算。
8. **clarification_elicitation（信息澄清）**：针对“低信息饱和度”的模糊提问，在 `missing_requirements` 列出缺少的变量，并在对话中追问。

---

# ⚠️ 第三部分：Evidence 引用的强制规则
1. **真实性**：`source_doc`、`page_id` 和 `block_ids` 必须是提供的文档中真实存在的编号，绝对禁止凭空捏造。
2. **多跳覆盖**：跨文档题的 Evidence 必须包含 2 个以上的条目。
3. **KG溯源**：必须在 Evidence 中标注使用到了知识图谱中的哪些节点（`KG_nodes`）。
- ❌ **绝对禁止凭空编造 page_id 或 block_id**！如果你不确定某个 page 是否存在，就引用你确定存在的 page。
- ❌ **绝对禁止引用"第X页"、"XX页"这种非结构化描述**
- **对于冲突题（conflict/infeasible），Evidence 必须精准且同时包含“表面满足的规则”和“最终触发的例外红线”两处出处。**
---

# 🤖 第四部分：自动化核验、过滤与执行 Pipeline (Agent 必做)
作为 Agent，你在生成数据后，必须在本地自行编写并执行 Python 脚本完成以下校验：
1. **数学一致性检查**：`financial_calculation` 里的 `total_premium` 必须严格等于 `premium_breakdown` 的总和！
2. **打分与过滤**：对答案忠实度、幻觉率、位置真实性进行 1/3/5 档打分。得 1 分的写入 `badcase.json`，无 1 分的写入 `goodcase.json`。
3. **并发与防断保护**：遭遇 API 限流（如 429 报错）时必须捕获异常并挂起重试，严禁程序崩溃。
4. **核验逻辑**：先自己尝试解答一遍，再对答案进行打分。打分维度必须包含”穷举完整度（是否列出了所有可能性）”。
5. **落盘要求**：好题和坏题都必须同时输出 .json 和 .csv 双格式文件。
6. **🚨 年龄/地区/医院选项交叉校验（新增）**：对每道含保费的题目，必须校验保费数字是否在合理范围内：
   - 同一年龄下，北京/天津保费 > 非北京/天津保费。
   - 同一方案下，含昂贵医院保费 > 不含昂贵医院保费。
   - 同一保障类型下，全球保障 > 国际增强保障 > 大中华增强保障。
   - 保费不应出现负数、0、或超过 200,000 元的离群值。
   - **违反任何一条的，直接打入 badcase（score=1）。**
7. **🚨 折扣计算正确性校验（新增）**：涉及家庭投保的题目，必须验证：
   - 2 人家庭：折扣应为 95 折（×0.95）。
   - 3 人及以上：折扣应为 9 折（×0.9）。
   - 折扣前总价 ≠ 折扣后总价的，直接打入 badcase（score=1）。
8. **🚨 可行性一致性校验（新增）**：
   - 若 `evaluation.feasible == true` 且 `total_premium > 0`，则 `recommended_bundle_ids` 必须非空。
   - 若 `evaluation.feasible == false`，则 `missing_requirements` 必须非空（infeasible_planning 类型除外，该类因撞红线直接不可行）。
   - 若 `task_type == clarification_elicitation`，则 `total_premium` 必须为 0，`recommended_bundle_ids` 必须为空。
   - **违反任何一条的，直接打入 badcase（score=1）。**
9. **🚨 难度梯度分布校验（新增）**：200 题评测集必须具备区分度，按以下标准分层：
   - **简单题（单步查表）**：≤30% —— 用户提供了完整的年龄/地区/计划，直接查一张表即可。
   - **中等题（多条件组合）**：≥40% —— 需要跨 2+ 个条件（年龄+地区+医院类型）组合查表或跨 1 文档推理。
   - **困难题（多跳推理+跨文档）**：≥20% —— 涉及多文档交叉引用、多层规则推理（折扣叠加、免赔额计算、冲突检测）。
   - 生成后统计并打印难度分布，若简单题 >30% 需警告。
---

# 📝 第五部分：最终 JSON Schema 格式要求（严格遵守！）

以下是必须输出的 JSON 结构。
**🚨 特别注意 Input Schema 采用“半开放式动态结构”**：你可以自由生成描述用户特征的任何 Key（如 `hobbies`, `smoker` 等），甚至留空 `{}`（触发信息澄清任务）。但如果生成了核心概念，**必须使用标准名称**：年龄(`age`)，病史(`medical_history`)，预算上限(`max_budget`)。

```json
[
  {
    "metadata": {
      "题型分类": "隐式条件冲突题 / 复杂表格运算题 / 槽位澄清题 等",
      "依赖模态": "text / image / table",
      "逻辑推理链": "Hop1(分析画像) -> Hop2(查表) -> Hop3(发现缺失/冲突)",
      "Evidence": [
        {
          "source_doc": "文档A",
          "page_id": "page_X", 
          "block_ids": ["block_Y"],
          "KG_nodes": ["Entity:产品A", "Concept:免赔额"]
        }
      ]
    },
    
    "input": {
      "task_type": "clarification_elicitation (此处填写具体任务类型)",
      "user_query": "纯天然的小白提问（如：听说你们有个大中华医疗险，我想给我家老人买一份，怎么收费的？）",
      
      "kg_context": {
        "candidate_products": [
          {"product_id": "P001", "name": "某主险", "premium": 15000, "age_limit": 60, "tags": ["门诊"]}
        ],
        "hard_rules": ["超预算或超龄直接拒绝"]
      },
      
      "user_profile": {
        "occupation": "退休"
        // 注意：此处故意不提供 age 和 medical_history，以此触发槽位澄清
      },
      "financial_profile": {}, // 动态字典，此处为空代表没提供预算
      "requirements": {
        "target_product": "大中华医疗险"
      },
      "preferences": {},
      "constraints": {},
      "current_state": {}
    },
    
    "output": {
      "advisor_response": "专业客服回答。如果信息缺失，必须发起追问（例如：给老人买医疗险非常有孝心。不过保费会根据老人的具体【年龄】和【既往健康状况】来核算，麻烦您提供一下这两项信息，我立刻为您测算。）。如果有具体方案，需带入表格数据进行解释。",
      
      "recommended_bundle_ids": [], // 如果信息不足或不可行，必须为空数组
      "financial_calculation": {
        "total_premium": 0, // 如果信息不足，金额为0
        "premium_breakdown": {}
      },
      
      "reasoning": [
        "第一步：解析出用户想买P001大中华医疗险。",
        "第二步：查询 KG 发现 P001 需要根据 age 计算费率，且有 age_limit=60 的硬约束。",
        "第三步：发现 input.user_profile 中缺失 age 和 medical_history，无法推进。",
        "第四步：启动 clarification_elicitation，向用户追问。"
      ],
      
      "evaluation": {
        "coverage_complete": false,
        "budget_ok": null,
        "conflict_detected": false,
        "feasible": false 
      },
      
      "missing_requirements": ["user_profile.age", "user_profile.medical_history"],
      "tradeoffs": [],
      "next_action": "等待用户回复老人的确切年龄和过往病史"
    }
  }
]
```

