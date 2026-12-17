import io
import pandas as pd
import pytest
import httpx
from httpx import ASGITransport

from backend.app.main import app
from backend.app.core.config import settings
from backend.app.core.day_order import get_day_order_info, ist_today, IST
from backend.app.core.database import AsyncSessionLocal
from backend.app.core.solver import generate_timetable_csp, validate_timetable_invariants
from backend.app.core.security import create_refresh_token, verify_refresh_token, captcha_store


@pytest.mark.asyncio
async def test_health_ready_and_security_headers():
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        h = await client.get("/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"
        assert h.headers.get("x-content-type-options") == "nosniff"
        assert h.headers.get("x-frame-options") == "DENY"

        r = await client.get("/ready")
        assert r.status_code == 200
        assert r.json()["status"] == "ready"


@pytest.mark.asyncio
async def test_debug_db_disabled_in_production(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/debug-db")
        assert res.status_code == 404


def test_day_order_asia_kolkata_and_custom_holidays():
    assert str(IST) == "Asia/Kolkata"
    today = ist_today()
    assert today is not None

    info = get_day_order_info("2026-06-24")
    assert info["day_order"] == "I"
    assert info["timetable_day"] == "Monday"
    assert info["is_class_day"] is True

    hol_info = get_day_order_info("2026-06-24", custom_holidays=["2026-06-24"])
    assert hol_info["is_holiday"] is True
    assert hol_info["is_class_day"] is False


@pytest.mark.asyncio
async def test_refresh_token_rotation():
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        tok = create_refresh_token("admin@college.edu")
        assert verify_refresh_token(tok) is not None

        res = await client.post("/api/v1/auth/refresh", json={"refresh_token": tok})
        assert res.status_code == 200
        data = res.json()
        assert data["access_token"]
        assert data["refresh_token"]
        assert data["refresh_token"] != tok

        # Old refresh token must be revoked after rotation
        res_reuse = await client.post("/api/v1/auth/refresh", json={"refresh_token": tok})
        assert res_reuse.status_code == 401


@pytest.mark.asyncio
async def test_solver_metrics_and_invariant_validation():
    from sqlalchemy.future import select
    from backend.app.models.models import Section, SectionSubject
    async with AsyncSessionLocal() as db:
        sec_id = (
            await db.execute(
                select(Section.id)
                .join(SectionSubject, SectionSubject.section_id == Section.id)
                .where(Section.classroom_id.isnot(None))
                .limit(1)
            )
        ).scalar_one_or_none()
        if not sec_id:
            pytest.skip("No schedulable section with homeroom in current DB")
        res = await generate_timetable_csp(db, "2026-2027", 1, scope="SECTION", section_id=sec_id, random_seed=42)
        assert res["success"] is True
        assert res["status"] in ("OPTIMAL", "FEASIBLE")
        metrics = res["metrics"]
        assert "execution_time_seconds" in metrics
        assert metrics["hard_constraint_violations"] == 0
        assert "room_utilization_pct" in metrics

        inv = await validate_timetable_invariants(db)
        assert inv["valid"] is True
        assert inv["hard_constraint_violations"] == 0


@pytest.mark.asyncio
async def test_excel_dry_run_preview_validation():
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        cap = (await client.get("/api/v1/auth/captcha")).json()
        login_res = await client.post("/api/v1/auth/login", json={
            "email": "admin@college.edu",
            "password": "Admin123!",
            "captcha_id": cap["captcha_id"],
            "captcha_code": cap["captcha_text"]
        })
        assert login_res.status_code == 200
        token = login_res.json()["access_token"]

        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            pd.DataFrame([{"id": 1, "name": "CS"}]).to_excel(writer, sheet_name="Departments", index=False)
        buf.seek(0)

        res = await client.post(
            "/api/v1/admin/import-master/preview",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("test.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
        )
        assert res.status_code == 200
        body = res.json()
        assert body["valid"] is False
        assert any("Missing required sheet" in e for e in body["errors"])


@pytest.mark.asyncio
async def test_ai_assistant_calendar_exam_and_substitution_rbac():
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        cap = (await client.get("/api/v1/auth/captcha")).json()
        login_res = await client.post("/api/v1/auth/login", json={
            "email": "student@test.local",
            "password": "Student123!",
            "captcha_id": cap["captcha_id"],
            "captcha_code": cap["captcha_text"]
        })
        assert login_res.status_code == 200
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        cal_res = await client.post("/api/v1/ai-assistant/chat", json={"message": "Show upcoming academic calendar holidays"}, headers=headers)
        assert cal_res.status_code == 200
        assert cal_res.json()["tool_executed"] == "get_academic_calendar"

        exam_res = await client.post("/api/v1/ai-assistant/chat", json={"message": "What is my exam schedule?"}, headers=headers)
        assert exam_res.status_code == 200
        assert exam_res.json()["tool_executed"] == "get_examination_schedule"

        sub_res = await client.post("/api/v1/ai-assistant/chat", json={"message": "Show today substitutions"}, headers=headers)
        assert sub_res.status_code == 200
        assert sub_res.json()["tool_executed"] == "get_substitutions"
        assert "restricted" in sub_res.json()["content"].lower()
