import io
import os
import time
import openpyxl
import pytest
import httpx
from httpx import ASGITransport

from backend.app.main import app
from backend.app.services.college_excel_service import parse_college_workload_excel


def test_dynamic_reordered_columns_multi_sheet_and_uncached_formulas():
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Workload_Sheet"
    # Reordered columns: Course Title, Subject Code, Staff Name, Class, Practical, Theory
    ws1.cell(1, 1, "WORKLOAD ALLOCATION 2026-27 [Even Semester] - CS")
    ws1.cell(2, 1, "Course Title")
    ws1.cell(2, 2, "Subject Code")
    ws1.cell(2, 3, "Staff Name")
    ws1.cell(2, 4, "Class")
    ws1.cell(2, 5, "Practical")
    ws1.cell(2, 6, "Theory")

    ws1.cell(3, 1, "Algorithms")
    ws1.cell(3, 2, "CS101")
    ws1.cell(3, 3, "Dr. Alpha")
    ws1.cell(3, 4, "I MCA A")
    ws1.cell(3, 5, 0)  # Explicit zero
    ws1.cell(3, 6, 4)

    # Second sheet for rooms with spelling variant "ROOM NUMBER", "ROOM CAPACITY", "FORENOON", "FLOOR NUMBER"
    ws2 = wb.create_sheet("Rooms_Sheet")
    ws2.cell(1, 1, "ROOM NUMBER")
    ws2.cell(1, 2, "ROOM CAPACITY")
    ws2.cell(1, 3, "FLOOR NUMBER")
    ws2.cell(1, 4, "FORENOON")
    ws2.cell(1, 5, "DEPARTMENT")

    ws2.cell(2, 1, "FSH II - 017")
    ws2.cell(2, 2, 60)
    ws2.cell(2, 3, "FSH II - Ground Floor")
    ws2.cell(2, 4, "I MCA A")
    ws2.cell(2, 5, "Computer Applications (Projector NA)")

    # Formula cell without cached result
    ws1.cell(4, 1, "Networks")
    ws1.cell(4, 2, "CS102")
    ws1.cell(4, 3, "Dr. Beta")
    ws1.cell(4, 4, "I MCA B")
    ws1.cell(4, 5, "=1+1")
    ws1.cell(4, 6, 3)

    buf = io.BytesIO()
    wb.save(buf)
    parsed = parse_college_workload_excel(buf.getvalue(), target_calendar_year="2026-2027")

    assert parsed["summary"]["total_worksheets"] == 2
    assert parsed["summary"]["total_faculty"] == 2
    assert parsed["summary"]["total_classrooms"] == 1
    assert parsed["metadata"]["academic_year_mismatch"] is False
    assert parsed["classrooms"][0]["room_number"] == "FSH - 2 - 017"
    assert parsed["classrooms"][0]["floor"] == 0
    assert parsed["classrooms"][0]["projector_na"] is True
    assert len(parsed["validation"]["uncached_formula_cells"]) >= 1


def test_real_sample_workload_regression_if_present():
    sample_path = r"c:\Users\Welcome\Downloads\Sample_Workload.xlsx"
    if not os.path.exists(sample_path):
        pytest.skip("Downloads Sample_Workload.xlsx not accessible in sandbox")
    with open(sample_path, "rb") as f:
        parsed = parse_college_workload_excel(f.read())

    assert parsed["summary"]["total_worksheets"] == 1
    assert parsed["summary"]["total_blocks"] == 2
    assert parsed["summary"]["total_allocations"] == 100
    assert parsed["summary"]["total_faculty"] == 28
    assert parsed["summary"]["placeholder_faculty_count"] == 8
    assert parsed["summary"]["total_classrooms"] == 28
    assert parsed["summary"]["total_theory_hours"] == 256
    assert parsed["summary"]["total_practical_hours"] == 183
    assert parsed["summary"]["total_calculated_workload"] == 439

    b_c4, b_cb = parsed["blocks"][0], parsed["blocks"][1]
    assert b_c4["allocation_rows"] == 50 and b_c4["staff_count"] == 14
    assert b_c4["theory_hours"] == 126 and b_c4["practical_hours"] == 88 and b_c4["total_hours"] == 214
    assert b_cb["allocation_rows"] == 50 and b_cb["staff_count"] == 14
    assert b_cb["theory_hours"] == 130 and b_cb["practical_hours"] == 95 and b_cb["total_hours"] == 225


@pytest.mark.asyncio
async def test_import_history_readiness_and_validation_endpoints():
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
        headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

        hist_res = await client.get("/api/v1/admin/import-history", headers=headers)
        assert hist_res.status_code == 200
        assert isinstance(hist_res.json(), list)

        disc_res = await client.get("/api/v1/admin/workload-discrepancies", headers=headers)
        assert disc_res.status_code == 200
        assert "discrepancies" in disc_res.json()

        rdy_res = await client.post("/api/v1/timetables/readiness?semester=1", headers=headers)
        assert rdy_res.status_code == 200
        assert rdy_res.json()["readiness_status"] in {
            "READY", "READY_WITH_WARNINGS", "PARTIAL_DATA", "INSUFFICIENT_RESOURCES", "INFEASIBLE"
        }

        val_res = await client.post("/api/v1/timetables/validate", headers=headers)
        assert val_res.status_code == 200
        assert "valid" in val_res.json()

        met_res = await client.get("/api/v1/timetables/metrics", headers=headers)
        assert met_res.status_code == 200
        assert "active_timetables" in met_res.json()


def test_synthetic_cpsat_scale_benchmark_50_faculty_25_sections():
    """
    Synthetic benchmark: 50 faculty, 25 sections, 25 rooms, 5x5=25 periods/cycle.
    Verifies solver finds a conflict-free solution with 0 hard violations.
    """
    from ortools.sat.python import cp_model
    t0 = time.perf_counter()
    model = cp_model.CpModel()
    num_sections = 25
    num_slots = 25
    subs_per_sec = 5  # 5 subjects * 5 periods = 25 periods
    X = {}
    for s in range(num_sections):
        for t in range(num_slots):
            for k in range(subs_per_sec):
                X[(s, t, k)] = model.NewBoolVar(f"x_{s}_{t}_{k}")
            model.Add(sum(X[(s, t, k)] for k in range(subs_per_sec)) == 1)
        for k in range(subs_per_sec):
            model.Add(sum(X[(s, t, k)] for t in range(num_slots)) == 5)
    # 50 faculty: each teaches 2 or 3 (section, subject) pairs (<= 15 periods/week)
    for f in range(50):
        assigned = [(s, k) for s in range(num_sections) for k in range(subs_per_sec) if (s * subs_per_sec + k) % 50 == f]
        for t in range(num_slots):
            model.AddAtMostOne(X[(s, t, k)] for (s, k) in assigned)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = 10.0
    solver.parameters.num_search_workers = 4
    status = solver.Solve(model)
    elapsed = time.perf_counter() - t0
    assert status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    assert elapsed < 10.0
