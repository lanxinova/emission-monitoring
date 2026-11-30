from importlib import import_module

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import create_access_token, get_db
from app.database import Base
from app.main import app
from app.models.alert import EmissionAlert
from app.models.reading import EmissionReading
from app.models.user import User, UserRole


SAMPLE = dict(category="DESULFURIZATION", sample_id="DEMO-01",
              sample_point="虚构浆液样点", sampled_at="2025-01-02T12:34:00+08:00",
              analyte="SLURRY_PH", value=6.1, unit="pH",
              source="MANUAL_LAB", source_ref="模拟单-1")


@pytest.fixture
def lab():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    session = sessionmaker(bind=engine)
    Base.metadata.create_all(engine)
    with session.begin() as db:
        for role in UserRole:
            db.add(User(username=role.value, role=role, hashed_password="unused"))

    def database():
        with session() as db:
            yield db

    app.dependency_overrides[get_db] = database
    try:
        yield TestClient(app), session
    finally:
        app.dependency_overrides.pop(get_db)
        engine.dispose()


def headers(role):
    return {"Authorization": "Bearer " + create_access_token(role)}


def test_traceable_result_and_duplicate(lab):
    client, session = lab
    def post(payload):
        return client.post("/api/chemistry-lab", json=payload, headers=headers("ANALYST"))

    response = post(SAMPLE)
    assert response.status_code == 200
    row = response.json()["data"]
    assert row["sampled_at"].startswith("2025-01-02T04:34:00")
    assert row["recorded_username"] == "ANALYST" and row["recorded_by"] and row["recorded_at"]
    assert post(dict(SAMPLE, sample_id="demo-01")).status_code == 409
    assert post(dict(SAMPLE, sample_id="DEMO-02", category="WASTEWATER", analyte="COD", unit="mg/L")).status_code == 200
    for change in ({"sample_point": "另一点"}, {"source_ref": "另一化验单"},
                   {"sampled_at": "2025-01-03T00:00:00Z"}):
        assert post(dict(SAMPLE, analyte="CHLORIDE", unit="mg/L", **change)).status_code == 409
    assert post(dict(SAMPLE, category="WASTEWATER", analyte="COD", unit="mg/L")).status_code == 409
    assert post(dict(SAMPLE, analyte="CHLORIDE", unit="mg/L")).status_code == 200
    response = client.get("/api/chemistry-lab?sample_id=demo-01&category=DESULFURIZATION&page_size=1", headers=headers("VIEWER"))
    assert response.json()["data"]["total"] == 2
    assert len(response.json()["data"]["items"]) == 1
    with session() as db:
        assert db.query(EmissionReading).count() == db.query(EmissionAlert).count() == 0


@pytest.mark.parametrize("changes", [
    {"category": "GAS"}, {"analyte": "COD", "unit": "mg/L"}, {"unit": "mg/Nm3"},
    {"source": "CEMS"}, {"sample_id": " "}, {"sample_point": " "}, {"source_ref": ""},
    {"sampled_at": 123456}, {"value": 10**320}, {"sampled_at": "not-a-time"}, {"sampled_at": "2025-01-01T00:00:00"},
    {"sampled_at": "2100-01-01T00:00:00Z"}, {"value": True}, {"value": 15},
    {"value": -1}, {"value": "NaN"}, {"recorded_by": 99},
])
def test_invalid_samples(lab, changes):
    client, _ = lab
    assert client.post("/api/chemistry-lab", json=dict(SAMPLE, **changes), headers=headers("ADMIN")).status_code == 422


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity"])
def test_nonfinite_numbers(lab, token):
    import json
    client, _ = lab
    response = client.post("/api/chemistry-lab", content=json.dumps(SAMPLE).replace("6.1", token),
                           headers={**headers("ANALYST"), "Content-Type": "application/json"})
    assert response.status_code == 422


def test_access(lab):
    client, _ = lab
    assert client.get("/api/chemistry-lab").status_code == 401
    for role in ("VIEWER", "OPERATOR"):
        assert client.post("/api/chemistry-lab", json=SAMPLE, headers=headers(role)).status_code == 403
    for role in ("ADMIN", "SUPERVISOR"):
        assert client.post("/api/chemistry-lab", json=dict(SAMPLE, sample_id=role), headers=headers(role)).status_code == 200
    assert client.get("/api/chemistry-lab/catalog", headers=headers("VIEWER")).json()["data"]["WASTEWATER"]["COD"] == "mg/L"


def test_migration_preserves_old_rows():
    engine = create_engine("sqlite://")
    User.__table__.create(engine)
    with sessionmaker(bind=engine).begin() as db:
        db.add(User(username="existing", role=UserRole.VIEWER, hashed_password="unused"))
    upgrade = import_module("migrations.001_chemistry_lab").upgrade
    upgrade(engine)
    upgrade(engine)
    assert "chemistry_lab_records" in inspect(engine).get_table_names()
    with sessionmaker(bind=engine)() as db:
        assert db.query(User).one().username == "existing"
