import pytest
from sqlalchemy.future import select
from backend.app.core.database import AsyncSessionLocal
from backend.app.models.models import User
from backend.app.services.ai_assistant_service import process_ai_assistant_query

@pytest.mark.asyncio
async def test_ai_assistant_day_order_query():
    """Verify AI Assistant answers Day Order queries using university calendar rules."""
    async with AsyncSessionLocal() as session:
        user_res = await session.execute(select(User).where(User.email == "admin@college.edu"))
        user = user_res.scalars().first()
        assert user is not None

        res = await process_ai_assistant_query(
            db=session,
            user=user,
            conversation_id=None,
            query_text="What is today's Day Order?"
        )
        assert res["conversation_id"] is not None
        assert res["tool_executed"] == "get_day_order"
        assert "Day Order" in res["content"] or "Holiday" in res["content"]

@pytest.mark.asyncio
async def test_ai_assistant_available_classrooms_query():
    """Verify AI Assistant queries vacant and available classrooms."""
    async with AsyncSessionLocal() as session:
        user_res = await session.execute(select(User).where(User.email == "admin@college.edu"))
        user = user_res.scalars().first()

        res = await process_ai_assistant_query(
            db=session,
            user=user,
            conversation_id=None,
            query_text="Which classrooms are available right now?"
        )
        assert res["tool_executed"] == "get_available_classrooms"
        assert "classroom" in res["content"].lower()

@pytest.mark.asyncio
async def test_ai_assistant_free_faculty_query():
    """Verify AI Assistant identifies free faculty with no scheduled lectures."""
    async with AsyncSessionLocal() as session:
        user_res = await session.execute(select(User).where(User.email == "admin@college.edu"))
        user = user_res.scalars().first()

        res = await process_ai_assistant_query(
            db=session,
            user=user,
            conversation_id=None,
            query_text="Which faculty are free now?"
        )
        assert res["tool_executed"] == "get_free_faculty"
        assert "faculty" in res["content"].lower() or "available" in res["content"].lower()

@pytest.mark.asyncio
async def test_ai_assistant_conflict_explanation_query():
    """Verify AI Assistant provides explainable conflict diagnostics to authorized admins."""
    async with AsyncSessionLocal() as session:
        user_res = await session.execute(select(User).where(User.email == "admin@college.edu"))
        user = user_res.scalars().first()

        res = await process_ai_assistant_query(
            db=session,
            user=user,
            conversation_id=None,
            query_text="Why did timetable generation fail? Explain conflicts."
        )
        assert res["tool_executed"] == "explain_conflicts"
        assert len(res["content"]) > 10

@pytest.mark.asyncio
async def test_academic_analytics_endpoints_logic():
    """Verify analytics metrics, faculty workloads, and classroom occupancy calculation."""
    from backend.app.api.analytics import (
        get_dashboard_metrics, get_faculty_workload_analytics, get_classroom_occupancy_analytics
    )
    async with AsyncSessionLocal() as session:
        metrics = await get_dashboard_metrics(db=session, current_user=None)
        assert metrics["faculty_count"] >= 30
        assert metrics["classroom_count"] >= 20
        assert metrics["section_count"] >= 16

        workloads = await get_faculty_workload_analytics(db=session, current_user=None)
        assert len(workloads) >= 30
        assert "weekly_hours" in workloads[0]

        occupancy = await get_classroom_occupancy_analytics(db=session, current_user=None)
        assert len(occupancy) > 0
        assert "total_rooms" in occupancy[0]
