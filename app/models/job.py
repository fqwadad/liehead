from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Job(Base):

    __tablename__ = "jobs"

    # 主键 ID
    id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True,
    )

    # 岗位名称
    title: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    # 岗位 JD
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # 工作地点
    location: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # 薪资范围
    salary_range: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # 工作经验要求
    experience_requirement: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # 学历要求
    education_requirement: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # 关键词
    keywords: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # 岗位状态
    status: Mapped[str] = mapped_column(
        String(30),
        default="active",
        nullable=False,
    )

    # 备注
    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # 创建时间
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.now,
    )

    # 更新时间
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.now,
        onupdate=datetime.now,
    )