"""运行方式（backend 目录）：python -m migrations.001_chemistry_lab"""
from app.database import engine
from app.models.user import User  # noqa: F401 注册用户表外键
from app.models.lab import LabRecord, LabSample


def upgrade(bind):
    LabSample.__table__.create(bind, checkfirst=True)
    LabRecord.__table__.create(bind, checkfirst=True)


if __name__ == "__main__":
    upgrade(engine)
