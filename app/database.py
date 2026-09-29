from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


# 项目根目录
PROJECT_DIR = Path(__file__).resolve().parent.parent

# 数据目录
DATA_DIR = PROJECT_DIR / "data"

# 如果 data 文件夹不存在，就自动创建
DATA_DIR.mkdir(parents=True, exist_ok=True)

# SQLite 数据库文件
DB_PATH = DATA_DIR / "liehead.db"

# 数据库连接地址
DATABASE_URL = f"sqlite:///{DB_PATH.as_posix()}"


# 创建数据库引擎
engine = create_engine(
    DATABASE_URL,
    connect_args={
        "check_same_thread": False
    },
)


# 创建数据库会话工厂
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


# 所有数据库 Model 的父类
class Base(DeclarativeBase):
    pass
#打开数据库会话
def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()