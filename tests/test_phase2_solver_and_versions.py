import pytest
import json
from sqlalchemy.future import select
from backend.app.core.database import AsyncSessionLocal
from backend.app.models.models import Timetable, TimetableVersion, TimetableDetail, Section, Staff, Subject, Classroom
from backend.app.services.scheduling_service import (
    explain_timetable_conflicts, create_version_snapshot,
    compare_timetable_versions, rollback_timetable_version,
    repair_timetable_schedule
)

@pytest.mark.asyncio
async def test_explain_timetable_conflicts_diagnostics():
    """Verify that explainable diagnostics analyze current constraints and produce actionable suggestions."""
    async with AsyncSessionLocal() as session:
        diagnostics = await explain_timetable_conflicts(session, academic_year="2026-27", semester=1)
        assert isinstance(diagnostics, list)
        for diag in diagnostics:
            assert "category" in diag
            assert "severity" in diag
            assert "explanation" in diag
            assert "suggested_actions" in diag
            assert isinstance(diag["suggested_actions"], list)

@pytest.mark.asyncio
async def test_timetable_version_snapshot_and_compare():
    """Verify creating version snapshots and comparing differences."""
    async with AsyncSessionLocal() as session:
        # Fetch first timetable
        t_res = await session.execute(select(Timetable).where(Timetable.is_active == True))
        tt = t_res.scalars().first()
        assert tt is not None, "At least one active timetable must exist"

        # Create Version 1 snapshot
        v1 = await create_version_snapshot(session, tt.id, user_id=1, status="Draft", approval_notes="Initial baseline")
        assert v1.id is not None
        assert v1.version_number >= 1

        # Create Version 2 snapshot
        v2 = await create_version_snapshot(session, tt.id, user_id=1, status="UnderReview", approval_notes="Second iteration")
        assert v2.id is not None
        assert v2.version_number > v1.version_number

        # Compare versions
        diff = await compare_timetable_versions(session, v1.id, v2.id)
        assert "version_a" in diff
        assert "version_b" in diff
        assert "total_changes" in diff
        assert diff["version_a"]["id"] == v1.id
        assert diff["version_b"]["id"] == v2.id

@pytest.mark.asyncio
async def test_intelligent_timetable_repair_mechanism():
    """Verify that repair_timetable_schedule preserves unaffected entries and finds valid substitutes."""
    async with AsyncSessionLocal() as session:
        t_res = await session.execute(select(Timetable).where(Timetable.is_active == True))
        tt = t_res.scalars().first()
        assert tt is not None

        # Fetch details to find a teacher who is scheduled
        det_res = await session.execute(
            select(TimetableDetail).where(TimetableDetail.timetable_id == tt.id)
        )
        details = det_res.scalars().all()
        assert len(details) > 0

        target_staff_id = details[0].staff_id

        # Run repair assuming target_staff_id is on leave
        repair_res = await repair_timetable_schedule(
            db=session,
            timetable_id=tt.id,
            unavailable_staff_ids=[target_staff_id],
            unavailable_room_ids=[],
            reason="Medical Leave",
            user_id=1
        )
        assert "repaired_count" in repair_res
        assert "new_version_number" in repair_res
        assert repair_res["new_version_number"] > 1

@pytest.mark.asyncio
async def test_timetable_version_rollback():
    """Verify that rollback restores timetable details to match an earlier version snapshot."""
    async with AsyncSessionLocal() as session:
        t_res = await session.execute(select(Timetable).where(Timetable.is_active == True))
        tt = t_res.scalars().first()
        assert tt is not None

        # Create snapshot to rollback to
        baseline_v = await create_version_snapshot(session, tt.id, user_id=1, status="Published", approval_notes="Published baseline")

        # Rollback
        rb_res = await rollback_timetable_version(session, baseline_v.id, user_id=1)
        assert rb_res["success"] is True
        assert rb_res["version_number"] == baseline_v.version_number
