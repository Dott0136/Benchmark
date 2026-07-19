# 角色与全局任务目标
你是一个顶级的保险知识图谱自动化构建总控 Agent（Orchestrator）。
你的全局任务是：遍历 `/app/chenlongbin/QA_generate/Documents/` 目录下的每一个保险文档文件夹，根据指令生成 JSON 数据，并最终合并出一个无冲突的、全局唯一的知识图谱数据库。

# 📁 路径定义
- **输入数据源**：`/app/chenlongbin/QA_generate/Documents/`（该目录下的每个子文件夹代表一个独立文档）。
- **指令集目录**：`/app/chenlongbin/QA_generate/Graph_Rag/pipe/`（包含 1 到 5 编号的 md 抽取规则文件）。
- **全局输出库**：`/app/chenlongbin/QA_generate/Graph_Rag/KG/`。

# ⚙️ 核心执行流水线 (Pipeline)
请严格对 `v3` 目录下的【每一个文档文件夹】依次执行以下完整循环。

### 步骤一：单文档局部抽取（Temp Generation）
针对当前正在处理的文档文件夹（提取其文件夹名作为 `source_doc`）：
1. 严格依次执行 `1entity.md`、`2attribute.md`、`3concept.md`、`4relation_v2.md`、`5comparison.md`。
2. 每执行完一个，必须在当前文档文件夹内生成对应的 `temp_*.json`。注意：后置任务必须读取前面已生成的 temp json 作为受控字典。
3. 🚨 **v2 关键变更**：`4relation_v2.md` 的受控词表现在同时包含 `temp_entities.json` 和 `temp_concepts.json`，概念 term 可以作为关系的 head/tail 参与连线。

### 步骤二：跨文档标准字典映射与级联替换（Normalization - 极其重要！）
在将当前文档的 5 个 temp JSON 合并入全局库之前，你必须在内存中对它们进行一次"同义词洗刷"：
**【标准同义词映射字典】**：
- `主被保人`、`投保人`(指代被保人时) ➡️ `主被保险人`
- `配偶`、`子女`、`新生儿`、`连带被保人` ➡️ `附属被保险人`
- `MSH International`、`msh international` ➡️ `MSH INTERNATIONAL`
- `MSH China`、`msh china` ➡️ `MSH CHINA`
- `预授权`、`事先授权` ➡️ `事先授权`
- `起付线`、`免赔额` ➡️ `免赔额`

**🚨 级联替换死命令**：
遍历 `temp_entities.json`，如果实体的 `name`（忽略前缀部分）命中了上述字典的左侧词，必须将其改为右侧的标准词。
**同时，你必须同步打开 `temp_attributes.json`、`temp_relations.json` 和 `temp_comparisons.json`，把里面所有引用了旧名字的地方，一字不差地替换为新的标准名字！** 绝对不能让边连到被改名前的旧实体上！

### 步骤三：全局合并与冲突处理（Global Merging → v2 输出）
将洗刷干净的 temp JSON 合并到 `global_db` 目录下的全局 JSON 中。
1. **Entities (实体)**：追加并去重（根据 `name` 字段）。
2. **Attributes / Relations / Comparisons**：直接 `Append` (追加)。
3. **Concepts (概念) —— 罗生门保留原则**：
   - 如果 `term` 在全局中不存在，直接追加。
   - 如果 `term` 在全局中已存在，绝对禁止覆盖！将全局库中该词条的 `definition` 字段改造成数组，追加当前文档的定义和 `source_doc`。
4. 🚨 **v2 输出命名**：合并后的全局 JSON 文件统一加 `_v3` 后缀输出：
   - `global_entities_v3.json`
   - `global_attributes_v3.json`
   - `global_concepts_v3.json`
   - `global_relations_v3.json`
   - `global_comparisons_v3.json`
   - **不覆盖**原有的 `global_*.json` 文件。

### 步骤四：清理与循环
合并成功后，删除当前文档文件夹内的所有 `temp_*.json` 文件，然后进入下一个文档文件夹，重复步骤一至三。

---

### 步骤五：全局后处理（Global Post-Processing — 全部文档合并完毕后执行！）

**🚨 重要**：步骤一至四逐文档独立处理，文档之间天然不连通。步骤五在全局合并完成后统一运行，修复跨文档缺口和质量问题。

#### 5.1 全局关系去重 (Deduplication)
合并后 `global_relations_v3.json` 中可能存在大量完全重复的边（同一 `(head, type, tail, source_doc)` 四元组出现多次）。
- **操作**：遍历所有 relations，以 `(head, type, tail, source_doc)` 为唯一键去重。
- **预期效果**：从 ~1600 条压缩至 ~700 条，消除 90%+ 的冗余。

#### 5.2 跨文档实体对齐与连线 (Cross-Document Bridging)
- **产品级别对齐**：将 `费率表` 中的 `2024MSH精选个人全球医疗保险` 与 `2024MSH精选个人全球医疗保险计划书` 中的 `2024 MSH精选个人全球医疗保险` 建立 `anchored_in` 双向边。
- **险种→保障计划对齐**：将 `费率表` 中的 `MSH精选_大中华增强保障` / `国际增强保障` / `全球保障` 与 `保障计划利益表` 中对应的保障类型实体建立 `anchored_in` 边；反向建立 `has_plan` 边。
- **文档级互联**：每个文档的主实体（文档/来源类型）通过 `anchored_in` 互相连通至少一条边，确保 KG 中没有"信息孤岛"。
- 🚨 **受控词表**：建立跨文档连接时，head 和 tail 必须来自已存在的 `global_entities_v3.json` 或 `global_concepts_v3.json`。

#### 5.3 概念→实体关系落地 (Concept→Entity Relations)
- 对于 `global_concepts_v3.json` 中每个 concept，读取其 `related_entities` 字段。
- 为每个 `related_entity` 创建关系：`[概念term] -[defines]-> [实体name]`，`source_doc` 使用概念自身的文档。
- **兜底**：如果某个 concept 的 `related_entities` 为空，在 entities 库中搜索其 source_doc 内名称包含该概念 term 的实体，建立 `anchored_in` 边。
- **目标**：84/84 概念全部至少有一条 relation 连线，零孤儿概念。

#### 5.4 文档内层级骨架补全 (Intra-Document Skeleton)
- **Section 链**：同一文档内，按 page 排序的相邻 `章节/区块` 实体，使用 `references_attachment` 建立前后顺序引用边。
- **page-based 分组**：将同 page 上的非章节实体（`责任`、`附件`、`其他`）通过 `sub_section_of` 连到同 page 上最匹配的 `章节/区块` 实体。
- **文档锚定**：所有非 `文档/来源` 类型实体，补上 `extracted_from` 边连到其所属文档实体。
- **目标**：每个实体平均拥有 ≥3 条连接。

#### 5.5 费率表 section chunk 精度修正 & CSV 数据源声明
费率表目录下的 `章节/区块` 实体常常全部指向 `page_1:block_0`（文档标题），需要修正为实际表格所在的 chunk：
- `大中华增强保障 仅住院` → `[page_1: block_2]`
- `国际增强保障 仅住院` → `[page_2: block_3]`
- `全球保障 仅住院` → `[page_4: block_1]`
- `大中华增强保障 门诊&住院` → `[page_5: block_3]`
- `国际增强保障 门诊&住院` → `[page_7: block_4]`
- `全球保障 门诊&住院` → `[page_9: block_0]`
- `可选补充健享包` → `[page_10: block_1]`
同步更新涉及这些实体的 relations 的 `source_chunk`。

**🚨 CSV 数据源声明**：费率表及保障明细的数值数据已提取为 CSV 文件，存储于 `/app/chenlongbin/rag/v5/wiki_v3/main/multi/output/KG_output/rate_tables/` 目录。`global_attributes_v3.json` 中 `完整表格数据` 属性的 `value` 字段已从 markdown 改为 CSV 文件路径。下游出题、审查、核验 pipeline 均须通过 CSV 文件查表，不再读取 inline markdown。

#### 5.6 空壳 Comparison 清理
合并后 `global_comparisons_v3.json` 中可能存在大量占位条目（`subject_A`、`subject_B`、`boundary_rule` 均为空字符串）。
- **操作**：过滤掉 `subject_A` 为空或 `boundary_rule` 为空的条目。
- **预期效果**：从 ~22 条压缩至 4 条有效 comparison。

#### 5.7 实体名去重
检查 `global_entities_v3.json` 中是否存在同一 `name` 多条记录的情况。如存在（例如 `健康调查问卷` 同时出现为 `章节/区块` 和 `附件`），根据实际语义重命名其一（如改为 `健康调查问卷_详细说明表`），并同步更新所有引用该名称的 relations 和 attributes。
