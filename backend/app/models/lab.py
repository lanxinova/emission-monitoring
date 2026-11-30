"""离线化验结果及录入审计。"""
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import relationship
from app.database import Base


class LabSample(Base):
    __tablename__ = "chemistry_lab_samples"

    sample_id = Column(String(64), primary_key=True)
    category = Column(String(32), nullable=False)
    sample_point = Column(String(100), nullable=False)
    sampled_at = Column(DateTime, nullable=False, comment="采样时间 UTC")
    source = Column(String(24), nullable=False)
    source_ref = Column(String(100), nullable=False, comment="模拟化验单号")


class LabRecord(Base):
    __tablename__ = "chemistry_lab_records"
    __table_args__ = (UniqueConstraint("sample_id", "analyte", name="uq_lab_sample_analyte"),)

    id = Column(Integer, primary_key=True)
    sample_id = Column(String(64), ForeignKey("chemistry_lab_samples.sample_id"), nullable=False)
    sample = relationship(LabSample, lazy="joined")
    analyte = Column(String(40), nullable=False)
    value = Column(Float, nullable=False)
    unit = Column(String(16), nullable=False)
    recorded_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    recorded_username = Column(String(50), nullable=False)
    recorded_at = Column(DateTime, nullable=False, comment="录入时间 UTC")
