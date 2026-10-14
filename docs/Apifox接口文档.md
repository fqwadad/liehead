# LieHead 接口文档（Apifox）

## 文档来源

FastAPI 会根据路由与 Pydantic Schema 自动生成 OpenAPI 文档。因此，接口定义以代码为唯一来源，Apifox 从 OpenAPI 导入或同步，避免手工文档和实际程序不一致。

启动程序后，访问以下地址：

```text
http://127.0.0.1:8000/openapi.json
```

FastAPI 自带的本地调试页面：

```text
http://127.0.0.1:8000/docs
```

## 导入到 Apifox

1. 在项目目录启用虚拟环境并启动程序：`python run.py`。
2. 在 Apifox 新建项目，选择“导入数据”中的 OpenAPI / Swagger。
3. 选择 URL 导入，填写 `http://127.0.0.1:8000/openapi.json`。
4. 导入后，把环境的服务地址设为 `http://127.0.0.1:8000`。
5. 后续每完成一个模块，在 Apifox 用同一地址重新导入或同步。

> 如果 Apifox 不在运行 LieHead 的同一台电脑上，请改用导出后的 OpenAPI JSON 文件导入；不要填写 `127.0.0.1`，因为它只指向 Apifox 所在电脑。

## 当前接口

### 健康检查

```http
GET /api/v1/health
```

成功响应 `200`：

```json
{
  "status": "ok",
  "app": "LieHead"
}
```

### 获取岗位列表

```http
GET /api/v1/jobs
```

成功响应 `200`：按 ID 倒序返回岗位数组。

岗位列表页面改用下方汇总接口；原列表接口不变，仍用于候选人表单选择目标岗位。

### 获取岗位列表汇总

```http
GET /api/v1/jobs/overview?keyword=Python&status=active
```

`keyword` 按岗位名称模糊匹配；`status` 可选 `active`、`paused`、`closed`，省略表示全部。按岗位 ID 倒序返回名称、地点、薪资、描述、招聘状态和 `candidate_count`。人数仅计算未删除的关联候选人；没有候选人的岗位返回 `0`。无匹配结果返回空数组，状态值无效返回 `422`。

```json
[
  {
    "id": 1,
    "title": "Java 高级开发",
    "description": "负责后端服务开发",
    "location": "上海",
    "salary_range": "20K-30K",
    "experience_requirement": "5年以上",
    "education_requirement": "本科",
    "keywords": "Java, Spring Boot, Redis",
    "status": "active",
    "notes": null,
    "created_at": "2026-09-17T23:00:00",
    "updated_at": "2026-09-17T23:00:00"
  }
]
```

### 新增岗位

```http
POST /api/v1/jobs
Content-Type: application/json
```

请求体：

```json
{
  "title": "Java 高级开发",
  "description": "负责后端服务开发",
  "location": "上海",
  "salary_range": "20K-30K",
  "experience_requirement": "5年以上",
  "education_requirement": "本科",
  "keywords": "Java, Spring Boot, Redis",
  "status": "active",
  "notes": "优先互联网行业经验"
}
```

字段 `title` 必填；其他字段可省略或传入 `null`。`status` 可用值为：

| 值 | 含义 |
| --- | --- |
| `active` | 招聘中 |
| `paused` | 暂停招聘 |
| `closed` | 已关闭 |

成功响应 `201`：返回新增后的完整岗位数据（包含 `id`、`created_at`、`updated_at`）。

校验失败响应 `422`：请求体不符合 Schema，例如未填写 `title`。

### 获取岗位详情

```http
GET /api/v1/jobs/{job_id}
```

成功响应 `200`：返回指定岗位。岗位不存在时返回 `404`。

岗位详情页会复用 `GET /api/v1/candidates?job_id={job_id}` 展示关联候选人的姓名、当前阶段和下一步动作，默认显示最近 10 位；“查看全部”会进入已按该岗位筛选的候选人列表。从岗位详情点击“新增候选人”，新增表单会预选该岗位。已软删除候选人不会显示。

### 更新岗位

```http
PUT /api/v1/jobs/{job_id}
Content-Type: application/json
```

请求体只需提交需要修改的字段，例如：

```json
{
  "status": "paused",
  "notes": "本周暂停招聘"
}
```

成功响应 `200`：返回更新后的岗位；岗位不存在时返回 `404`。

### 删除岗位

```http
DELETE /api/v1/jobs/{job_id}
```

成功响应 `204`：无响应体；岗位不存在时返回 `404`。
如果岗位仍关联未删除的候选人，返回 `409`，需先处理关联。

## 候选人接口

候选人资料保存在本地 SQLite。当前候选人列表、详情、新增、编辑、删除已实现；删除为软删除，记录不会出现在列表和详情中。招聘进度通过下方专用接口修改，不能通过编辑资料直接改变。

### 获取候选人列表

```http
GET /api/v1/candidates
```

可选查询参数：`keyword`（姓名、电话、公司或职位）、`stage`（招聘进度编码）、`job_id`（目标岗位 ID）、`city`（城市）、`tag`（标签，精确匹配且不区分大小写）。支持同时使用；成功返回 `200` 和候选人数组。列表中的每位候选人还包含 `tags` 数组。

### 导出候选人 CSV

```http
GET /api/v1/candidates/export.csv?stage=communicating&city=上海
```

筛选参数与候选人列表完全相同，排除已删除记录。返回带 UTF-8 BOM 的 CSV 文件，Excel 可直接打开；无匹配记录时仍返回表头。标签在“标签”列以竖线 `|` 分隔。导出包含联系方式、备注等个人信息，请妥善保管。为避免表格公式注入，`=`、`+`、`-`、`@` 开头的用户内容会在导出时加单引号，不修改数据库原值。

### 预览候选人 CSV 导入

```http
POST /api/v1/candidates/import/preview
Content-Type: multipart/form-data

file: candidates.csv
```

仅解析，不写入数据库。支持 UTF-8（含 BOM）或 GB18030 编码，最多 2 MB、500 条非空数据。必须有“姓名”列；其他支持列：性别、电话、微信、邮箱、城市、当前公司、当前职位、工作年限、学历、当前薪资、期望薪资、目标岗位、招聘进度、下一步动作、下次跟进时间、标签、备注。标签之间用竖线 `|` 分隔。可直接使用系统导出的 CSV：`编号`、`创建时间`会被忽略，导入后生成新的编号和创建时间；为防公式执行而加的单引号会在导入时还原。“目标岗位”必须与已有岗位名称唯一匹配；“招聘进度”接受中文名称或阶段编码，空白默认为待沟通。返回文件 `file_hash`、数据行数、可导入行数、错误、重复联系方式提醒和前 20 条预览。若存在错误，不允许确认导入。

### 确认候选人 CSV 导入

```http
POST /api/v1/candidates/import
Content-Type: multipart/form-data

file: 与预览时相同的 candidates.csv
expected_hash: 预览响应中的 file_hash
```

重新解析同一文件，通过校验后一次性新增全部候选人；不会覆盖或合并已有候选人。返回 `201`、`created_count` 和新候选人 ID 列表。文件内容与预览时不同返回 `409`；任一行有错误返回 `422`，整批不写入。相同电话、微信或邮箱只作为提醒，用户确认后仍可导入。

### 候选人标签

```http
GET /api/v1/tags
GET /api/v1/candidates/{candidate_id}/tags
PUT /api/v1/candidates/{candidate_id}/tags
Content-Type: application/json
```

`GET /api/v1/tags` 返回仍在使用的标签名称，用于列表筛选；已删除候选人的标签不计入。候选人专用 `GET` 返回 `{"tags": ["高优先级", "异地可考虑"]}`。`PUT` 使用同样的 JSON 格式提交完整标签列表，空数组会清空；自动去除首尾空格、合并重复标签。每位候选人最多 10 个标签，每个标签 1–30 字，不允许逗号、竖线或控制字符。成功返回 `200`；无效标签返回 `422`，候选人不存在或已删除返回 `404`。

### 新增候选人

```http
POST /api/v1/candidates
Content-Type: application/json
```

最小请求体：

```json
{
  "name": "张三",
  "job_id": 1
}
```

`name` 必填；`job_id` 可省略或为 `null`，非空时必须指向现有岗位。成功返回 `201` 和完整候选人数据。新候选人的 `current_stage` 自动设为 `pending_contact`（待沟通）。

### 新增前检查疑似重复

```http
POST /api/v1/candidates/duplicate-check
Content-Type: application/json

{"phone": "138 0000 0000", "wechat": null, "email": null}
```

三个字段均可选；未提供有效联系方式时返回空数组。电话忽略空格、连字符和括号；微信、邮箱忽略首尾空格和英文大小写。仅匹配未删除的候选人，最多返回 20 条，每条包含候选人 ID、姓名、公司、职位和命中的字段 `matched_fields`。此接口只用于提醒，`POST /api/v1/candidates` 仍允许保存同联系方式的记录。新增候选人页面会先检查并展示已有资料链接；确认后可以继续保存。

### 获取候选人详情

```http
GET /api/v1/candidates/{candidate_id}
```

成功返回 `200`；不存在或已删除返回 `404`。

### 更新候选人资料

```http
PUT /api/v1/candidates/{candidate_id}
Content-Type: application/json
```

只需提交要修改的字段。例如：

```json
{
  "current_company": "示例公司",
  "next_action": "确认求职意向"
}
```

成功返回 `200`。不能通过此接口直接修改 `current_stage`；请使用招聘进度专用接口并保存历史。

### 删除候选人

```http
DELETE /api/v1/candidates/{candidate_id}
```

成功返回 `204`，无响应体；不存在或已删除返回 `404`。

### 修改招聘进度

```http
POST /api/v1/candidates/{candidate_id}/stage
Content-Type: application/json
```

请求示例：

```json
{
  "stage": "communicating",
  "next_action": "确认求职意向",
  "followup_at": "2026-10-01T10:00:00",
  "note": "已完成初步沟通"
}
```

`stage` 必填，且必须与当前阶段不同。`next_action`、`followup_at` 未传时保留原值，传 `null` 时清空。成功返回 `200` 和更新后的候选人；相同阶段返回 `409`。阶段更新和历史写入在同一次数据库事务中完成。

### 获取招聘进度历史

```http
GET /api/v1/candidates/{candidate_id}/stages
```

成功返回 `200` 和按变更时间倒序排列的历史记录。每条记录包括原阶段 `from_stage`、新阶段 `to_stage`、说明 `note` 和变更时间 `created_at`。新建候选人时默认进入“待沟通”，不产生一条变更历史。

## 沟通记录接口

沟通记录只保存在本地数据库，与招聘进度历史和已完成跟进记录分开。时间使用本机时间，不带时区。

### 新增沟通记录

```http
POST /api/v1/candidates/{candidate_id}/communications
Content-Type: application/json
```

请求示例：

```json
{
  "communication_type": "wechat",
  "occurred_at": "2026-10-02T10:30:00",
  "content": "已确认求职意向，下周可安排面试。"
}
```

`communication_type` 可选 `boss`、`wechat`、`phone`、`other`；`content` 必填，去除首尾空白后最多 5000 字。成功返回 `201` 和记录信息；字段无效返回 `422`，候选人不存在或已删除返回 `404`。

### 获取沟通记录

```http
GET /api/v1/candidates/{candidate_id}/communications
```

成功返回 `200`，按沟通时间倒序排列；候选人不存在或已删除返回 `404`。

### 修改沟通记录

```http
PUT /api/v1/candidates/{candidate_id}/communications/{communication_id}
Content-Type: application/json
```

请求体与新增接口相同，需要提交完整的渠道、沟通时间和内容。成功返回 `200` 与更新后的记录，原 `created_at` 不变；字段无效返回 `422`，候选人或记录不存在、记录属于其他候选人时返回 `404`。

### 删除沟通记录

```http
DELETE /api/v1/candidates/{candidate_id}/communications/{communication_id}
```

成功返回 `204`。只能删除该候选人的记录；记录不存在或属于其他候选人返回 `404`。删除前请在界面确认，此操作不可撤销。

## 候选人附件接口

简历保存在本地 `data/candidates/{candidate_id}/resumes/`，沟通截图保存在 `data/candidates/{candidate_id}/screenshots/`。数据库仅保存文件元数据和相对路径。`data/` 已加入 `.gitignore`，不会随代码提交到 GitHub；本地备份会包含这两类附件。

### 上传简历

```http
POST /api/v1/candidates/{candidate_id}/attachments
Content-Type: multipart/form-data
```

请求字段为 `file`，支持 PDF、DOCX、TXT，单个文件最大 20 MB。成功返回 `201` 和附件信息。空文件、扩展名或内容无效返回 `422`；超出大小限制返回 `413`。上传时计算 SHA-256；若与未删除候选人的已有简历内容完全相同，首次返回 `409`，不会保存这次上传。响应的 `detail` 包含 `message` 和最多 10 条 `matches`（附件 ID、候选人 ID、姓名和原文件名）。核对后仍需保存副本，可用同一文件重新上传，并在表单中附加 `allow_duplicate=true`；成功返回 `201`。仅文件内容相同才提醒，文件名相同不算重复；同一候选人确认后仍可保存多份简历。

### 上传沟通截图

```http
POST /api/v1/candidates/{candidate_id}/attachments/screenshots
Content-Type: multipart/form-data
```

请求字段为 `file`，仅支持 PNG、JPG/JPEG，单张最大 10 MB。成功返回 `201`，附件的 `type` 为 `screenshot`。空文件、扩展名或内容无效返回 `422`，超出大小限制返回 `413`；SVG 不支持上传。

### 获取附件列表

```http
GET /api/v1/candidates/{candidate_id}/attachments
```

成功返回 `200`，按上传顺序倒序列出附件；可根据 `type` 区分 `resume` 与 `screenshot`。

### 下载附件

```http
GET /api/v1/attachments/{attachment_id}/download
```

成功返回文件下载；附件或本地文件不存在时返回 `404`。

### 预览沟通截图

```http
GET /api/v1/attachments/{attachment_id}/view
```

仅截图可在浏览器内预览，成功返回 `200` 和 PNG/JPEG 文件；简历附件返回 `422`，截图或本地文件不存在返回 `404`。

### 提取简历文字

```http
GET /api/v1/attachments/{attachment_id}/text
```

成功返回 `200`，包含 `attachment_id`、`text`、`char_count`、`truncated`、`page_count`（仅 PDF）。最多返回 30000 字；提取仅在本地进行，不调用 AI 服务，也不将文字另存到数据库。加密或损坏的文档、扫描版 PDF 等无可提取文字的文件返回 `422`；附件或本地文件不存在返回 `404`。当前不支持 OCR。

### 删除附件

```http
DELETE /api/v1/attachments/{attachment_id}
```

成功返回 `204`，同时从本地数据目录删除文件。候选人详情页会先要求二次确认。

## AI 配置与连接测试

可在设置页保存 API 基础地址、模型名和 API Key。配置使用 Windows 当前用户加密，写入已被 Git 忽略的 `data/ai-config.bin`；密钥不存数据库，也不出现在接口响应中。仍支持服务端环境变量 `LIEHEAD_AI_BASE_URL`、`LIEHEAD_AI_MODEL`、`LIEHEAD_AI_API_KEY`，但网页保存的配置优先。当前使用 Chat Completions 风格接口；未配置 AI 时，其他业务照常工作。

### 查看配置状态

```http
GET /api/v1/ai/config
PUT /api/v1/ai/config
DELETE /api/v1/ai/config
POST /api/v1/ai/draft
GET /api/v1/ai/drafts?candidate_id={candidate_id}
POST /api/v1/ai/drafts
PUT /api/v1/ai/drafts/{draft_id}
DELETE /api/v1/ai/drafts/{draft_id}
```

查看返回 `configured`、`base_url`、`model`、`key_configured`、`source`，不返回 API Key。保存请求体包含 `base_url`、`model`、`api_key`；已有密钥时 `api_key` 可留空以保留旧值。清除网页配置后恢复环境变量配置。

草稿接口请求体：`task` 为 `summary`、`match` 或 `recommendation`，另传 `candidate_text`、可选 `job_text` 和 `consent: true`。必须带 `X-LieHead-Request: ai-draft`，否则拒绝。除摘要外均需岗位要求。用户在 AI 助手页确认后才调用；返回文字草稿，不自动保存或更改候选人进度。

AI 助手页可从本地候选人和最新简历文字、岗位详情载入可编辑输入框；这一载入过程不调用模型。核对后的推荐理由可经同一浏览器标签页临时带入推荐资料表单，读取后立即从 `sessionStorage` 清除，不会自动生成文件、发送或更新进度。

本地草稿接口不调用模型。保存请求体包含可选的 `candidate_id`、`job_id`，`task`（`summary`/`match`/`recommendation`）和人工核对后的 `content`；只保存草稿内容与关联 ID，不保存发送给模型的原始简历或 JD 输入。列表最多返回最近 100 条，可按候选人筛选；移除采用软删除。

### 测试模型连接

```http
POST /api/v1/ai/test
```

只发送一条不含简历和候选人资料的短消息。成功返回 `200`、`ok` 和 `reply`；配置缺失返回 `503`，服务商连接或响应异常返回 `502`。实际调用可能产生费用。

## 本地数据备份

备份 ZIP 包含 SQLite 一致性快照 `data/liehead.db`、候选人附件、Word 模板和生成文件及 `manifest.json`，但**不包含 AI API Key 或 `data/ai-config.bin`**。备份保存在本机 `data/backups/`，该目录已加入 `.gitignore`。备份可能含个人信息，下载后请妥善保存。当前不提供恢复或删除接口。

### 查看备份列表

```http
GET /api/v1/backups
```

返回按时间倒序排列的 `filename`、`size_bytes`、`created_at`。

### 创建备份

```http
POST /api/v1/backups
```

成功返回 `201` 和备份元数据；数据库或简历文件不完整时返回 `500`，不会留下不完整的正式备份。

### 下载备份

```http
GET /api/v1/backups/{filename}/download
```

成功返回 ZIP 文件；文件不存在或文件名无效返回 `404`。

## 跟进与首页待办

待办同时读取候选人的原有提醒（`next_followup_at`、`next_action`）和新的独立跟进事项，不搬迁或清空已有数据。原有提醒完成后写入 `followup_histories`；独立事项在自己的记录中更新状态。已软删除的候选人不参与统计。时间按运行 LieHead 的电脑本地日期计算；“本周”为今天至本周日。

### 跟进列表

```http
GET /api/v1/followups?period=today
```

`period` 可选 `today`、`week`、`overdue`、`all`，默认 `today`；返回候选人、岗位、下一步动作和跟进时间。`task_id` 为 `null` 表示原有提醒；不为 `null` 表示独立跟进事项。同一候选人可以出现多条待办。

### 新增与查看独立跟进事项

```http
POST /api/v1/candidates/{candidate_id}/followup-tasks
Content-Type: application/json

{"title": "询问甲方反馈", "due_at": "2026-10-12T15:00:00", "description": "确认一面结果"}
```

`title` 必填，最多 200 字；`due_at` 为不带时区的本地时间；`description` 可选，最多 1000 字。成功返回 `201`，不修改候选人原有提醒。字段无效返回 `422`，候选人不存在或已删除返回 `404`。

```http
GET /api/v1/candidates/{candidate_id}/followup-tasks
```

返回该候选人的全部独立事项，含 `pending`、`completed`、`cancelled` 状态，按创建顺序倒序排列。

### 完成或取消独立跟进事项

```http
POST /api/v1/followup-tasks/{task_id}/complete
Content-Type: application/json

{"note": "已联系甲方"}
```

完成备注 `note` 可不传，最多 1000 字。成功返回 `200`，设置 `status=completed`、`completed_at` 和 `completion_note`。

```http
POST /api/v1/followup-tasks/{task_id}/cancel
```

取消后保留记录，设置 `status=cancelled`。两种操作都只能处理 `pending` 事项；已处理事项返回 `409`，事项或候选人不存在返回 `404`。

### 完成当前跟进

```http
POST /api/v1/followups/{candidate_id}/complete
Content-Type: application/json

{"note": "已电话沟通，约下周继续联系"}
```

请求体可不传；`note` 可选、最多 1000 字。成功返回 `200` 与完成记录（包含原定时间 `due_at`、动作 `action`、完成时间 `completed_at` 和备注 `note`）。同时清除该候选人的当前提醒与下一步动作，因此待办列表不再显示。候选人不存在返回 `404`，当前没有待跟进提醒返回 `409`。如需安排下一次跟进，请在候选人详情重新设置时间。

### 候选人已完成跟进记录

```http
GET /api/v1/candidates/{candidate_id}/followups
```

按最新完成记录优先返回；候选人不存在返回 `404`。

### 首页统计

```http
GET /api/v1/dashboard/summary
```

返回今日待跟进、逾期待办、待推荐、面试中人数。待办数量为原有提醒与独立事项之和；同一候选人的多条事项分别计数。

### 各招聘阶段人数

```http
GET /api/v1/dashboard/stages
```

按固定招聘阶段顺序返回阶段编码 `stage`、中文名称 `label` 和人数 `count`，包括人数为零的阶段；已删除的候选人不计入。首页点击任一阶段会进入候选人列表并自动筛选；“今日待跟进”和“逾期待办”卡片则进入对应跟进列表。

### 首页待办

```http
GET /api/v1/dashboard/todos
```

返回逾期和今日待跟进事项，按跟进时间升序排列，最多 20 条。

## Word 模板与生成文件

模板中心页面位于 `/document-templates`。所有 DOCX 都保存在本机；生成动作不会调用 AI、发送文件或自动更新招聘阶段。只有人工确认已通过外部渠道发送后，才可新增推荐记录并可选更新进度。

```http
GET    /api/v1/document-templates
POST   /api/v1/document-templates
GET    /api/v1/document-templates/{template_id}/fields
GET    /api/v1/document-templates/{template_id}/download
PATCH  /api/v1/document-templates/{template_id}
DELETE /api/v1/document-templates/{template_id}
POST   /api/v1/generated-documents/preview
POST   /api/v1/generated-documents
GET    /api/v1/generated-documents?candidate_id={candidate_id}
GET    /api/v1/generated-documents/{document_id}/download
GET    /api/v1/recommendations?candidate_id={candidate_id}
POST   /api/v1/recommendations
```

导入模板使用 `multipart/form-data` 的 `name` 和 `file` 字段，接受最大 5 MB 的 `.docx`。内置模板不可删除；自定义模板删除后不再显示，已生成的文件仍可下载。`PATCH` 可修改 `name` 或 `is_active`。

预览与生成的 JSON 请求体包含 `template_id`、`candidate_id`、`job_id`、可选的 `recommendation_reason` 和 `ai_summary_draft_id`；生成时还可传 `allow_blank_fields`。内置模板和包含 `{{AI候选人摘要}}` 的自定义模板支持摘要字段；只有明确选择当前候选人已保存的摘要草稿，才会填入内容。其他候选人、非摘要或已移除的草稿返回 `422`。预览返回模板字段和缺失字段。若有缺失字段而未明确允许留空，生成接口返回 `422`。生成成功返回文件记录，再通过下载接口获取 DOCX。备份 ZIP 同时包含已上传模板和已生成文件。

确认发送请求体：`document_id`、`channel`（实际发送方式）、可选 `note`、`update_stage`（默认 `false`）。仅登记实际已发生的发送行为，接口不代发。若选择更新进度，只有候选人仍处于待沟通、沟通中、待推荐或已推荐时才可自动联动；后续/结束阶段需单独调整。重复登记同一文件返回 `409`。

## 文件整理

文件整理页位于 `/file-organization`。输入本机绝对目录，仅扫描顶层普通文件。单次最多 200 个文件，超过 100 MB 的文件跳过；不读取网络共享、项目目录或其上级目录。预览不移动文件，`plan_id` 10 分钟有效。

```http
POST /api/v1/file-organization/preview
POST /api/v1/file-organization/execute
GET  /api/v1/file-organization/history
POST /api/v1/file-organization/{batch_id}/undo
```

预览请求体：`{"directory":"D:\\待整理"}`，返回 `plan_id` 和逐文件分类、目标路径、SHA-256、重复标记。执行请求体：`{"plan_id":"..."}`。源文件若在预览后发生变化或目标路径被占用，拒绝移动。撤销前再次核验 SHA-256 与原路径是否空闲，整批通过才恢复。不自动删除重复文件。

## 后续新增接口时的约定

- 路径保持 `/api/v1/...` 前缀。
- 每个接口注明 `summary`、`description` 和 `response_model`，它们会自动显示在 OpenAPI 和 Apifox 中。
- 请求与响应都使用 Pydantic Schema，避免直接暴露数据库 Model。
- 为正常响应和常见错误响应补充示例；改动接口后同步 Apifox。
