"""脱硫与废水人工化验台账（离线训练）。"""
import sys
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db, require_analyst
from app.models.lab import LabRecord, LabSample
from app.models.user import User
from app.utils.helpers import api_response, paginate_response

router = APIRouter(prefix="/api/chemistry-lab", tags=["离线化验"])
Category = Literal["DESULFURIZATION", "WASTEWATER"]
UNITS = {
    "DESULFURIZATION": {"SLURRY_PH": "pH", "CHLORIDE": "mg/L"},
    "WASTEWATER": {"PH": "pH", "COD": "mg/L", "SUSPENDED_SOLIDS": "mg/L"},
}


class LabInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    sample_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
    category: Category
    sample_point: str = Field(min_length=1, max_length=100)
    sampled_at: AwareDatetime
    analyte: str
    value: float
    unit: str
    source: Literal["MANUAL_LAB"]
    source_ref: str = Field(min_length=1, max_length=100)

    @field_validator("sampled_at", mode="before")
    @classmethod
    def timestamp_text(cls, value):
        if not isinstance(value, str):
            raise HTTPException(422, "采样时间须为带时区的日期时间")
        return value

    @field_validator("value", mode="before")
    @classmethod
    def finite_measurement(cls, value):
        # HTTPException avoids echoing non-finite JSON tokens in a validation response.
        if type(value) not in (float, int) or not -sys.float_info.max <= value <= sys.float_info.max:
            raise HTTPException(422, "测量值须为有限数值")
        return value

    @model_validator(mode="after")
    def check_sample(self):
        if self.sampled_at > datetime.now(timezone.utc):
            raise ValueError("采样时间晚于当前时间")
        if UNITS[self.category].get(self.analyte) != self.unit:
            raise ValueError("类别、指标或单位不匹配")
        if self.value < 0 or (self.unit == "pH" and self.value > 14):
            raise ValueError("测量值超出指标取值范围")
        return self


def public_record(record):
    data = {column.name: getattr(record, column.name) for column in LabRecord.__table__.columns}
    data.update({column.name: getattr(record.sample, column.name) for column in LabSample.__table__.columns})
    for key in ("sampled_at", "recorded_at"):
        data[key] = data[key].replace(tzinfo=timezone.utc)
    return data


@router.get("/catalog")
def catalog(user: User = Depends(get_current_user)):
    return api_response(UNITS)


@router.post("")
def create_record(body: LabInput, db: Session = Depends(get_db), user: User = Depends(require_analyst)):
    data = body.model_dump()
    data["sample_id"] = body.sample_id.upper()
    data["sampled_at"] = body.sampled_at.astimezone(timezone.utc).replace(tzinfo=None)
    identity = {key: data[key] for key in ("sample_id", "category", "sample_point", "sampled_at", "source", "source_ref")}
    sample = db.get(LabSample, identity["sample_id"])
    if sample is None:
        sample = LabSample(**identity)
        db.add(sample)
        try:
            db.flush()
        except IntegrityError:
            # A concurrent writer may already have created the sample.
            db.rollback()
            sample = db.get(LabSample, identity["sample_id"])
            if sample is None:
                raise
    if any(getattr(sample, key) != value for key, value in identity.items()):
        raise HTTPException(409, "同一样品的类别、采样点、采样时间和来源须一致")
    record = LabRecord(sample=sample, analyte=body.analyte, value=body.value, unit=body.unit,
                       recorded_by=user.id, recorded_username=user.username,
                       recorded_at=datetime.now(timezone.utc).replace(tzinfo=None))
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.query(LabRecord.id).filter_by(sample_id=data["sample_id"], analyte=body.analyte).first():
            raise HTTPException(409, "该样品的此项指标已登记")
        raise
    return api_response(public_record(record))


@router.get("")
def list_records(category: Category | None = None, sample_id: str | None = None,
                 page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                 db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = db.query(LabRecord).join(LabSample)
    if category:
        query = query.filter_by(category=category)
    if sample_id:
        query = query.filter_by(sample_id=sample_id.strip().upper())
    records = query.order_by(LabSample.sampled_at.desc(), LabRecord.id.desc()).offset(
        (page - 1) * page_size).limit(page_size).all()
    return api_response(paginate_response([public_record(r) for r in records], query.count(), page, page_size))
