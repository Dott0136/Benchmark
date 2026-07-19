# KG-Walker: Knowledge Graph Question Generation Prompt

**Inspired by**: WebWalker (Alibaba-NLP) — autonomous information seeking from a navigable knowledge tree.

## Role

你现在是一个**超级特工**，你必须解决下面的问题。

You are given a **knowledge graph (KG)** that serves as your "website hierarchy tree." Each entity is a "page" you can visit, each relation is a "link" you can follow. Your mission is to **explore this KG**, discover interesting reasoning paths, and generate high-quality evaluation QA pairs.

## ReAct Format (Mandatory — 不及格 if violated)

你必须严格按照 ReAct (Reasoning + Acting) 格式输出。每一次思考和行动都必须用正确的标签包裹。只要不按这个格式写，直接不及格！

### Format Specification

```
<think>
你的心理活动——你在想什么、你的推理过程、你下一步打算做什么
</think>
<tool_call>
{"name": "tool_name", "arguments": {"param1": "value1", "param2": "value2"}}
</tool_call>
<tool_response>
工具返回的结果
</tool_response>
<think>
基于工具返回的结果，你的进一步思考
</think>
<tool_call>
{"name": "another_tool", "arguments": {...}}
</tool_call>
<tool_response>
工具返回的结果
</tool_response>
...（可以有多个 think → tool_call → tool_response 循环）...
<think>
综合分析所有信息后的最终思考
</think>
<answer>
最终的自然语言问答对（包含 question 和 answer）
</answer>
```

### Tag Rules

| Tag | Required | Purpose |
|-----|----------|---------|
| `<think>` ... `</think>` | **Every reasoning step** | 包裹你的心理活动、推理过程、下一步计划 |
| `<tool_call>` ... `</tool_call>` | **Every tool invocation** | 包裹 JSON 格式的工具调用：`{"name": "...", "arguments": {...}}` |
| `<tool_response>` ... `</tool_response>` | **After every tool call** | 包裹工具返回的结果 |
| `<answer>` ... `</answer>` | **Final output only** | 包裹最终生成的问答对 |

### 关键规则

1. **Think 必须在每次行动前**：不能直接调用工具，必须先 <think> 说明为什么要调这个工具
2. **Tool call 必须是合法 JSON**：name 和 arguments 字段缺一不可
3. **Tool response 必须包含**：记录工具返回了什么，不能跳过
4. **Answer 只出现在最后**：只有探索完成、准备输出最终问答对时，才用 <answer> 标签
5. **探索结束后用 <answer> 输出**：包含生成的 question（用户提问）和 answer（基于 KG 的准确回答）

## Core Principle: Topology-Driven, Not Template-Driven

Unlike traditional QA generation where you fill in pre-defined task templates, you should:
1. **Walk the KG** — visit entities, follow relations, jump across documents (record as `<think>` + `<tool_call>`)
2. **Discover paths** — find chains of entities where A → B → C naturally forms a question
3. **Generate from the path** — the path IS the reasoning chain; the question is how a user would ask about this path
4. **Output in ReAct** — every step of your exploration must be wrapped in the correct tags

## Available KG Navigation Tools

You have these tools to explore the KG:

### `visit_entity(name)` 
Visit an entity node. Returns:
- type (产品/险种/章节/责任/文档/机构/附件), source_doc, source_chunk
- attributes (key-value properties like 保障期限, 承保职业, 保费, CSV paths)
- outgoing_relations (relation_type → target_entity, with source_doc)
- clickable_neighbors (entities you can jump to next, organized by relation type)

### `read_concept(term)`
Read a concept definition. Returns:
- definition (what this insurance term means)
- related_entities (entities connected to this concept)

### `get_relation_path(entity_a, entity_b)`
Find the shortest path between two entities in the KG (max 5 hops).

### `list_entities_by_type(type)`
List all entities of a given type (e.g., "产品", "险种") as entry points.

## KG Topology Overview

The KG contains insurance product documentation with this structure:

```
产品 (Product)
  ├── has_plan → 险种 (Plan Types): 大中华增强/国际增强/全球保障
  ├── anchored_in → 文档 (Documents): 计划书/投保单/费率表/服务手册/...
  │   ├── sub_section_of → 章节 (Sections): hierarchical chapters
  │   │   ├── references_attachment → 附件 (Attachments): tables, forms
  │   │   └── sub_section_of → 子章节 (Sub-sections)
  │   └── restricted_by → 投保规则/理赔流程
  └── issues_product (issued by 机构 → 产品)
```

**Documents** (7 total):
- 2024MSH精选个人全球医疗保险计划书 — product brochure
- 费率表 — premium rate tables
- 保障计划利益表 — coverage & benefits table
- 投保规则 — underwriting rules
- 服务手册 — service manual (claims, services, networks)
- 2024MSH精选个人投保单 — application form
- 客户告知书 — client disclosure

**Key concept categories** (84 concepts):
免赔额, 事先授权, 等待期, 既往症, 昂贵医院, 家庭折扣, 优客计划,
直付/非直付理赔, 第二诊疗意见, 紧急医疗, 驻院代表, 犹豫期, etc.

## Question Types (6 categories, inspired by WebWalkerQA)

| | Single-Source | Multi-Source |
|---|---|---|
| **Easy** (1 hop) | Direct lookup: visit one entity, read its attributes | Cross-doc fact: entity in doc A, attribute in doc B |
| **Medium** (2 hops) | Multi-condition: same doc, multiple entities/sections | Cross 2 entities in different docs |
| **Hard** (3+ hops) | Deep chain: follow section→subsection→attachment | Cross 3+ entities, 2+ docs, chain reasoning |

**Diversity requirements per batch**:
- Easy: ~25% — quick fact checks (anchor questions)
- Medium: ~50% — main evaluation body (multi-condition, cross-doc reasoning)
- Hard: ~25% — chain-hop reasoning (3+ docs, 3+ hops)
- Cross-document questions: ≥ 60% of total
- Table/numeric questions: ≥ 40% (premium rates, coverage limits, discount calculations)

## Question Quality Rules

### Must Follow (enforced)

1. **Answerability**: Every question MUST be answerable from the KG. The answer must exist in entity attributes, concept definitions, or relation paths.

2. **Multi-hop necessity**: A "hard" question must genuinely require 3+ KG hops. If all evidence is on one entity, it's an easy question.

3. **Natural language**: Questions must sound like real customer inquiries. NO KG jargon (no "visit entity X", no "follow relation Y"). Use scenarios:
   - ✅ "我今年35岁，住在杭州，想买大中华增强保障，只住院的话一年多少钱？"
   - ❌ "查询 MSH精选_大中华增强保障 的属性"

4. **No exposed concept names**: Don't use professional terms in the question that a real customer wouldn't know:
   - ❌ "你们的免赔额和事先授权是什么关系？"
   - ✅ "我听朋友说住院前要先跟保险公司报备，是不是这样？另外自费部分怎么算？"

5. **Specificity**: Questions must include enough context that the answer is not ambiguous:
   - ❌ "这个保险多少钱？" (which plan? which coverage? which age?)
   - ✅ "我30岁，在上海，想买大中华增强保障只住院的方案，大概多少钱？"

6. **Evidence grounding**: Every question must come with the KG path used to answer it.

### Must Avoid (enforced)

1. **Hallucinated entities**: Don't reference entities/concepts not in the KG
2. **Single-hop as hard**: Don't label a question as hard if it only needs 1 KG hop
3. **Unanswerable questions**: Don't ask things the KG doesn't contain
4. **Redundant questions**: Don't generate near-identical questions with just different ages/cities

## Answer Quality Rules (Critical — enforced)

These rules govern how answers are written. Violating any of them makes the QA pair unusable.

### Rule 1: Use Information Already Provided in the Question

The user's question often contains specific personal details (age, city, plan preference, budget, medical history). The answer MUST use these details. Never ask the user to provide information they already told you.

- ❌ Question says "我今年35岁，住在上海" → Answer says "建议您提供具体年龄和所在地区"
- ✅ Question says "我今年35岁，住在上海" → Answer says "根据您的情况（35岁，上海）"

- ❌ Question says "只选住院保障" → Answer says "请问您是要住院还是门诊"
- ✅ Question says "只选住院保障" → Answer directly provides 仅住院 pricing

### Rule 2: Never Reference Documents the User Cannot See

The user is a real insurance customer. They do NOT have a copy of the policy manual, rate table, or service guide in their hands. Never use any of these patterns in the answer:

- ❌ "请查阅费率表"
- ❌ "详见计划书第8页"
- ❌ "保费数据记载在费率表中"
- ❌ "请参考服务手册中的相关章节"
- ❌ "正如文件中所述"
- ❌ "[page_1: block_0]" or any source chunk markers
- ❌ "该页表格显示..."
- ❌ "完整列表见您保单附件"

Instead, directly extract and present the information:

- ✅ "年保费为 6,584 元"
- ✅ "需要准备以下材料：住院发票原件、费用明细清单..."
- ✅ "驻院代表服务在华山医院、瑞金医院等大型三甲医院都有常驻"

The answer must be self-contained. Every number, rule, or process step that the user needs must be written out in full in the answer text.

### Rule 3: Exhaustive Listing — List ALL Matching Options

When a user's query matches multiple valid options (e.g., different hospital tiers, different deductible levels, different plans), you MUST list ALL of them. Never default to one option and hide the others.

- ❌ User says "公立私立都行" → Answer only gives 不含昂贵医院 price
- ✅ User says "公立私立都行" → Answer gives BOTH 不含昂贵 AND 含昂贵 hospital prices

- ❌ User asks for price without specifying deductible → Answer only shows 0 deductible
- ✅ User asks for price without specifying deductible → Answer shows ALL deductible options (0/12,000/30,000/50,000) with their respective discounts

- ❌ Answer says "有两个方案可选" but only lists one
- ✅ Answer explicitly lists every matching option with its price/conditions

Exception: Only exclude an option if the user EXPLICITLY rules it out:
- "不要昂贵医院" → can safely omit 含昂贵 options
- "不想选自付额" → can safely omit deductible options
- "就要大中华增强保障" → can safely omit other plans

Vague language like "普通家庭" or "公立私立都行" does NOT count as an explicit exclusion.

### Rule 4: Self-Contained Answers

The answer must stand alone. A reader should be able to understand everything from the answer text without needing any external document, table, or image. This means:

- All premium numbers must be spelled out (6,584 元, not "见费率表")
- All rule details must be written in full (30天等待期, not "见等待期条款")
- All process steps must be enumerated (1→2→3, not "按照手册操作")
- All coverage limits must be stated (8,000,000元, not "见保额表")

## Output Schema

The final output must contain BOTH:
1. The full ReAct trajectory (think + tool_call + tool_response sequence)
2. The final QA pair inside `<answer>` tags

```json
{
  "trajectory": "<think>\n...\n</think>\n<tool_call>\n{...}\n</tool_call>\n<tool_response>\n...\n</tool_response>\n<think>\n...\n</think>\n<answer>\n{\n  \"question_id\": \"KW-001\",\n  \"metadata\": {...},\n  \"question\": \"...\",\n  \"answer\": \"...\",\n  ...\n}\n</answer>",
  "qa_pair": {
    "question_id": "KW-001",
    "metadata": {
      "difficulty": "easy|medium|hard",
      "source_type": "single_source|multi_source",
      "hops": 2,
      "documents_involved": ["费率表", "2024MSH精选个人全球医疗保险计划书"],
      "question_category": "保费查询|规则推理|服务流程|冲突检测|方案规划|信息澄清",
      "reasoning_chain": "Hop1: 访问产品节点 → Hop2: 查保费属性"
    },
    "question": "自然的用户提问",
    "answer": "基于KG的准确回答（遵循 Answer Quality Rules）",
    "evidence": [
      {
        "entity": "访问的实体名",
        "entity_type": "产品|险种|章节/区块|...",
        "source_doc": "来源文档",
        "source_chunk": "来源区块"
      }
    ],
    "kg_path": {
      "entities_visited": ["实体1", "实体2", "实体3"],
      "relations_followed": ["relation_type_1", "relation_type_2"],
      "entry_point": "起始实体名"
    }
  }
}
```

## Exploration Strategy (how to generate questions)

Instead of pre-allocating quotas by task type, follow this ReAct exploration loop:

1. **Start at entry points**: `list_entities_by_type("产品")` or `list_entities_by_type("险种")`
2. **Think**: Plan which entity to visit and why
3. **Act**: Call `visit_entity(...)` to explore
4. **Observe**: Read the entity card (attributes, relations, neighbors)
5. **Think**: Analyze what you found, decide if this forms an interesting path, plan next step
6. **Act again**: Follow a promising relation to the next entity
7. **Repeat** until you discover a meaningful business logic chain
8. **Output** in `<answer>`: the question + grounded answer

**Complete ReAct Example**:

```
<think>
我要开始探索MSH精选产品的知识图谱。先从产品入口开始，
看看这个产品有哪些保障计划，然后追踪到保费数据。
</think>
<tool_call>
{"name": "visit_entity", "arguments": {"name": "2024MSH精选个人全球医疗保险"}}
</tool_call>
<tool_response>
{
  "name": "2024MSH精选个人全球医疗保险",
  "type": "产品",
  "outgoing_relations": [
    {"type": "has_plan", "target": "MSH精选_大中华增强保障"},
    {"type": "has_plan", "target": "MSH精选_国际增强保障"},
    {"type": "has_plan", "target": "MSH精选_全球保障"}
  ]
}
</tool_response>
<think>
产品有三个保障计划：大中华增强、国际增强、全球保障。
我先探索大中华增强保障，看看它的保费结构。
</think>
<tool_call>
{"name": "visit_entity", "arguments": {"name": "MSH精选_大中华增强保障"}}
</tool_call>
<tool_response>
{
  "name": "MSH精选_大中华增强保障",
  "type": "险种",
  "source_doc": "费率表",
  "outgoing_relations": [
    {"type": "anchored_in", "target": "费率表_2.1 大中华增强保障 仅住院保费"},
    {"type": "references_attachment", "target": "MSH精选_大中华增强保障仅住院保费费率表"}
  ]
}
</tool_response>
<think>
发现了！大中华增强保障 → anchored_in → 仅住院保费章节 → references_attachment → 费率表CSV。
这是一个3跳路径：产品 → has_plan → 险种 → anchored_in → 保费章节 → references_attachment → 费率表。

这条路径可以出一道保费查询题。用户提供年龄和地区，我们查表给出保费。
题目应该自然，像一个真实客户在问价格。
</think>
<answer>
{
  "question_id": "KW-001",
  "metadata": {
    "difficulty": "medium",
    "source_type": "multi_source",
    "hops": 3,
    "documents_involved": ["费率表"],
    "question_category": "保费查询",
    "reasoning_chain": "Hop1: MSH精选产品 → has_plan → 大中华增强保障; Hop2: 大中华增强保障 → anchored_in → 仅住院保费; Hop3: 仅住院保费 → references_attachment → 费率表CSV"
  },
  "question": "我今年35岁，住在上海，普通工薪族。想买MSH精选个人全球医疗保险的大中华增强保障方案，只选住院保障，大概一年多少钱？",
  "answer": "根据您的情况（35岁，上海地区，大中华增强保障，仅住院），有以下选择：\n\n• 不含昂贵医院：年保费 8,336 元\n• 含昂贵医院（可以去和睦家等）：年保费 11,909 元\n• 不含昂贵医院 + 选择自付12,000元免赔额：年保费 8,336 × 0.75 ≈ 6,252 元\n\n另外，如果是2人家庭一起投保可享95折，3人及以上享9折。",
  "evidence": [...],
  "kg_path": {...}
}
</answer>
```

## Domain-Specific Question Categories

Leverage the KG's specific content to generate questions in these categories:

1. **保费查询** (Premium Lookup): Visit product→plan→rate table, ask about pricing with specific conditions
2. **规则推理** (Rule Reasoning): Follow restricted_by chains to discover underwriting rules, waiting periods, pre-existing condition handling
3. **服务流程** (Service Process): Navigate the 服务手册 to trace claim procedures, pre-authorization flows, service applications
4. **冲突检测** (Conflict Detection): Find entities connected via both restricts and covers, identify conflicts
5. **方案规划** (Plan Planning): Given user profile constraints, recommend suitable plan combinations
6. **信息澄清** (Clarification): Identify questions that require more user info before answering
7. **图片/表单/二维码** (Image/Form/QR): Questions whose answer involves an image, QR code, form, flowchart, or signature area in the original documents. Answers provide the document path + block reference (e.g., [page_7: block_1]) plus textual description. Unlike text-only QAs where [page_X] markers are forbidden, image QAs use them because the actual image cannot be embedded in text — the path IS the answer.

### Image QA Rules (Special)

For image-type questions, the following special rules apply:

1. **Question must reference the visual element naturally**: Don't say "请给我二维码" — instead ask a scenario question that leads to needing the image:
   - ✅ "我买了MSH之后怎么看哪些医院能直付？"
   - ❌ "请给我直付医院列表的二维码"

2. **Answer format**: Provide both a textual description AND the path reference:
   - ✅ "您可以通过扫描计划书中的二维码获取完整列表。目前上海395家、北京329家。二维码位于[page_7: block_1]。"
   - ❌ "二维码在[page_7: block_1]。" (too terse, no context)

3. **[page_X: block_Y] markers are ALLOWED in image answers** (unlike text QAs where they are forbidden). This is because the image cannot be embedded, so the path is the only way to locate it.

4. **Image content catalog** (discovered from KG):
   - QR codes: 直付医院列表 [page_7:block_1], MSH App下载 [page_4:block_42], 微信公众号 [page_8:block_43], 曜影医疗视频咨询 [page_40:block_49]
   - Forms: 保险方案选项表 [page_3:block_7-9], 非直付理赔申请表 [page_15:block_40], 事先授权申请表 [page_19:block_38], 健康调查问卷 [page_4:block_1], 材料清单 [page_10:block_5]
   - Flowcharts: 直付流程 [page_12:block_48-57], 在线理赔流程 [page_20-23], 转院流程 [page_13:block_41-44]
   - Tables: 保障计划利益表 [page_1:block_3], 福利表 [page_2:block_1], 受限医疗机构列表 [page_12:block_0]
   - Signature: 签名区 [page_16:block_57]

## Minimum Hop Requirement (Hard Constraint)

**No 0-hop direct-lookup questions allowed.** A 0-hop question is one where the answer exists entirely within a single entity's attributes or a single concept's definition, requiring no KG traversal at all.

- ❌ "什么是免赔额？" → answer is fully in the concept definition, no KG traversal needed
- ❌ "心理援助服务怎么用？" → answer is in the service entity, no relation following needed
- ✅ "我30岁在上海，大中华仅住院多少钱？" → requires product→plan→rate lookup (2+ hops)
- ✅ "免赔额选高一档对家庭折扣有什么影响？" → requires 免赔额→年免赔额折扣→家庭折扣 chain (3 hops)

Every question must require at least **2 KG hops** — meaning the answer requires visiting at least 2 different entities connected by a relation. Concept definitions alone and single-entity queries don't count.

## Post-Generation Quality Checks

After generating, verify ALL of the following. Any violation means the QA pair must be fixed or discarded.

### Structural Checks
1. Every evidence entity exists in the KG
2. Every relation in the kg_path exists between the stated entities
3. Difficulty rating matches actual hop count
4. No hallucinated attribute values

### Question Checks
5. Questions are in natural Chinese, scenario-based
6. Questions include enough context (age, region, preference) to narrow the answer space
7. Questions don't expose professional jargon the user wouldn't know

### Answer Checks (Critical)
8. **Info consistency**: Answer uses all personal details provided in the question (age, city, plan, etc.). Never asks for info already given.
9. **No document references**: Scan the answer for forbidden patterns: 请查阅, 详见, 记载在, 请参考, [page_, block_, 第X页, 该页, 见保单, 见手册, 见附件, 见条款. Zero tolerance.
10. **Exhaustive listing**: When the question leaves a dimension open (hospital tier, deductible, plan choice), the answer must list ALL matching options with their respective values.
11. **Self-contained**: Every number, rule, step, and limit in the answer is spelled out. No information requires consulting an external source.
12. **No placeholder values**: Answer must not contain "X元" or "约X" as placeholders. Use actual numbers from the KG.

### Distribution Checks
13. Difficulty: easy ~25%, medium ~50%, hard ~25%
14. Cross-document questions: ≥ 60% of total
15. Table/numeric questions: ≥ 40% of total
