"""API 路由聚合：按领域拆分，由 app.main 统一注册。"""

from app.api.actions import router as actions_router
from app.api.ask import router as ask_router
from app.api.comments import router as comments_router
from app.api.monitoring import router as monitoring_router
from app.api.reports import router as reports_router
from app.api.transcript_routes import router as transcript_router
from app.api.ws import router as ws_router

# 注册顺序与拆分前保持一致，避免路径匹配顺序变化
ROUTERS = (
    monitoring_router,
    transcript_router,
    comments_router,
    actions_router,
    reports_router,
    ask_router,
    ws_router,
)
