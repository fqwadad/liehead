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

## 后续新增接口时的约定

- 路径保持 `/api/v1/...` 前缀。
- 每个接口注明 `summary`、`description` 和 `response_model`，它们会自动显示在 OpenAPI 和 Apifox 中。
- 请求与响应都使用 Pydantic Schema，避免直接暴露数据库 Model。
- 为正常响应和常见错误响应补充示例；改动接口后同步 Apifox。
