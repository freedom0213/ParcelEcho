from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.assistant.router import router as assistant_router
from app.auth.router import router as auth_router
from app.core.migrations import initialize_schema
from app.knowledge.router import router as knowledge_router
from app.logistics.amap import router as map_router
from app.logistics.router import router as logistics_router
from app.orders.router import router as orders_router
from app.orders.router import support_router as support_orders_router
from app.prompts.router import router as prompts_router
from app.tickets.router import router as tickets_router
from demo.seed import seed_demo

BACKEND = Path(__file__).resolve().parents[1]
WEB = BACKEND.parent / "frontend" / "dist"


def create_app(db_file: Path = BACKEND / "data" / "parcel.db") -> FastAPI:
    """组装应用；测试可以传入独立 SQLite 路径。"""
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db_file.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
        try:
            initialize_schema(engine)
            app.state.sessions = sessionmaker(engine, expire_on_commit=False)
            with Session(engine) as db:
                seed_demo(db)
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="件有回音", lifespan=lifespan)
    app.include_router(auth_router)
    app.include_router(assistant_router)
    app.include_router(orders_router)
    app.include_router(support_orders_router)
    app.include_router(logistics_router)
    app.include_router(map_router)
    app.include_router(tickets_router)
    app.include_router(knowledge_router)
    app.include_router(prompts_router)

    @app.middleware("http")
    async def private_responses(request: Request, call_next):
        """账号和订单内容不进入浏览器的共享缓存。"""
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    if (WEB / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    @app.get("/login", include_in_schema=False)
    @app.get("/buyer/{page:path}", include_in_schema=False)
    @app.get("/manage/{page:path}", include_in_schema=False)
    def web_entry():
        """将前端页面和深链接交给 Vue Router。"""
        if not (WEB / "index.html").is_file():
            raise HTTPException(503, "请先在 frontend 运行 npm run build")
        return FileResponse(WEB / "index.html")

    return app


app = create_app()
