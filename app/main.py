from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from app.database import Base, engine
from app.models import AIDraft, Attachment, Candidate, CandidateTag, Communication, DocumentTemplate, FileOrganizationBatch, FileOrganizationMove, FollowupHistory, FollowupTask, GeneratedDocument, Job, StageHistory
from app.routers.attachments import attachment_router, candidate_router
from app.routers.ai import router as ai_router
from app.routers.backups import router as backups_router
from app.routers.candidates import router as candidates_router, tag_router
from app.routers.communications import router as communications_router
from app.routers.followups import candidate_followup_router, candidate_task_router, dashboard_router, followup_router, task_router
from app.routers.jobs import router as jobs_router
from app.routers.documents import router as document_templates_router, document_router as generated_documents_router, recommendation_router
from app.routers.file_organization import router as file_organization_router
# 计算项目根目录：当前文件所在目录的绝对路径
BASE_DIR = Path(__file__).resolve().parent
# 创建 FastAPI 应用实例
app = FastAPI(
    title="LieHead",
    version="1.0.0",
)
app.include_router(jobs_router)
app.include_router(candidates_router)
app.include_router(tag_router)
app.include_router(candidate_router)
app.include_router(communications_router)
app.include_router(attachment_router)
app.include_router(ai_router)
app.include_router(backups_router)
app.include_router(followup_router)
app.include_router(candidate_followup_router)
app.include_router(candidate_task_router)
app.include_router(task_router)
app.include_router(dashboard_router)
app.include_router(document_templates_router)
app.include_router(generated_documents_router)
app.include_router(recommendation_router)
app.include_router(file_organization_router)
# 根据所有 Model 自动创建数据库表
Base.metadata.create_all(bind=engine)
# 挂载静态文件目录
# 把 BASE_DIR/static 映射到 URL 前缀 /static
app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static",
)
# 初始化 Jinja2 模板引擎，指定模板查找目录为 BASE_DIR/templates
templates = Jinja2Templates(
    directory=BASE_DIR / "templates"
)

# 定义首页路由：GET /
# response_class=HTMLResponse 声明返回 HTML（便于文档展示与语义清晰）
@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "page_title": "首页",
            "active_page": "dashboard",
        },
    )
#jobs路由
@app.get("/jobs", response_class=HTMLResponse)
async def jobs_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="jobs.html",
        context={
            "page_title": "岗位",
            "active_page": "jobs",
        },
    )
@app.get("/jobs/new", response_class=HTMLResponse)
async def job_new_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="job_new.html",
        context={
            "page_title": "新增岗位",
            "active_page": "jobs",
        },
    )


@app.get("/jobs/{job_id}", response_class=HTMLResponse)
async def job_detail_page(request: Request, job_id: int):
    return templates.TemplateResponse(
        request=request,
        name="job_detail.html",
        context={
            "page_title": "岗位详情",
            "active_page": "jobs",
            "job_id": job_id,
        },
    )


@app.get("/candidates", response_class=HTMLResponse, include_in_schema=False)
async def candidates_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="candidates.html",
        context={"page_title": "候选人", "active_page": "candidates"},
    )


@app.get("/candidates/new", response_class=HTMLResponse, include_in_schema=False)
async def candidate_new_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="candidate_form.html",
        context={"page_title": "新增候选人", "active_page": "candidates", "candidate_id": None},
    )


@app.get("/candidates/{candidate_id}", response_class=HTMLResponse, include_in_schema=False)
async def candidate_detail_page(request: Request, candidate_id: int):
    return templates.TemplateResponse(
        request=request,
        name="candidate_form.html",
        context={"page_title": "候选人详情", "active_page": "candidates", "candidate_id": candidate_id},
    )


@app.get("/settings", response_class=HTMLResponse, include_in_schema=False)
async def settings_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="settings.html",
        context={"page_title": "设置", "active_page": "settings"},
    )


@app.get("/followups", response_class=HTMLResponse, include_in_schema=False)
async def followups_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="followups.html",
        context={"page_title": "跟进", "active_page": "followups"},
    )


@app.get("/document-templates", response_class=HTMLResponse, include_in_schema=False)
async def document_templates_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="document_templates.html",
        context={"page_title": "模板中心", "active_page": "document_templates"},
    )


@app.get("/file-organization", response_class=HTMLResponse, include_in_schema=False)
async def file_organization_page(request: Request):
    return templates.TemplateResponse(
        request=request, name="file_organization.html",
        context={"page_title": "文件整理", "active_page": "file_organization"},
    )


@app.get("/recommendations", response_class=HTMLResponse, include_in_schema=False)
async def recommendations_page(request: Request):
    return templates.TemplateResponse(
        request=request, name="document_templates.html",
        context={"page_title": "推荐", "active_page": "recommendations"},
    )


@app.get("/ai-assistant", response_class=HTMLResponse, include_in_schema=False)
async def ai_assistant_page(request: Request):
    return templates.TemplateResponse(
        request=request, name="ai_assistant.html",
        context={"page_title": "AI 助手", "active_page": "ai_assistant"},
    )


# 健康检查接口：GET /api/v1/health
@app.get("/api/v1/health")
async def health():
    return {
        "status": "ok",
        "app": "LieHead",
    }
