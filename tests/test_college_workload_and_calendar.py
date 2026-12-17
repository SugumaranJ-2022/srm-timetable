import io
import openpyxl
import pytest
import httpx
from httpx import ASGITransport

from backend.app.main import app
from backend.app.core.day_order import get_day_order_info
from backend.app.services.college_excel_service import (
    parse_college_workload_excel,
    normalize_section_name,
    parse_elective_info,
)


def _build_sample_college_workbook_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"

    # Block 1 header
    ws.cell(2, 2, "WORKLOAD ALLOCATION 2025-26[Odd Semester] -C4-M.Sc(ADS) & BCA (GENAI)")
    headers = ["Sl.No", "Staff name", "Class", "Subject Code", "Course Title", "Theory", "Practical", "TOTAL"]
    for idx, h in enumerate(headers, 2):
        ws.cell(3, idx, h)

    # Row 4-5: Dr.Srividhya (10)
    ws.cell(4, 2, 1); ws.cell(4, 3, "Dr.Srividhya"); ws.cell(4, 4, "I MSC ADS A"); ws.cell(4, 5, "PAD25C02J"); ws.cell(4, 6, "Data Analysis Fundamentals"); ws.cell(4, 7, 3); ws.cell(4, 8, 1); ws.cell(4, 9, 4); ws.cell(4, 10, 10)
    ws.cell(5, 4, "I BCA GenAI B"); ws.cell(5, 5, "UDS24101J"); ws.cell(5, 6, "Programming using Java"); ws.cell(5, 7, 3); ws.cell(5, 8, 3); ws.cell(5, 9, 6)

    # Row 6-7: C3 (18) with elective
    ws.cell(6, 2, 2); ws.cell(6, 3, "C3"); ws.cell(6, 4, "II MSC ADS(ELE) -C & D"); ws.cell(6, 5, "PAD21D07J"); ws.cell(6, 6, "Cloud Computing"); ws.cell(6, 7, 4); ws.cell(6, 8, 4); ws.cell(6, 9, 8); ws.cell(6, 10, 18)
    ws.cell(7, 4, "I MSC ADS (ELEC)"); ws.cell(7, 5, "PAD25D01J"); ws.cell(7, 6, "Artificial Intelligence"); ws.cell(7, 7, 3); ws.cell(7, 8, 2); ws.cell(7, 9, 5)
    ws.cell(8, 4, "II BCA A"); ws.cell(8, 5, "UCA24M02J"); ws.cell(8, 6, "Multidisciplinary Course – II (Go Programming)"); ws.cell(8, 7, 3); ws.cell(8, 8, 2); ws.cell(8, 9, 5)

    # Row 9: Dr.Seeja with I MCA GEN AI -A
    ws.cell(9, 2, 3); ws.cell(9, 3, "Dr.Seeja"); ws.cell(9, 4, "I MCA GEN AI -A"); ws.cell(9, 5, "PGI25C01J"); ws.cell(9, 6, "Object Oriented using Java"); ws.cell(9, 7, 3); ws.cell(9, 8, 0); ws.cell(9, 9, 3); ws.cell(9, 10, 3)

    # Block 2 header (merged I:J TOTAL, grand total in K)
    ws.cell(11, 2, "WORKLOAD ALLOCATION 2025-26[Odd Semester] -CB - BCA and MCA")
    for idx, h in enumerate(headers, 2):
        ws.cell(12, idx, h)
    ws.merge_cells("I12:J12")

    # B3: calculated 18, reported 17
    ws.cell(13, 2, 12); ws.cell(13, 3, "B3"); ws.cell(13, 4, "I BCA B"); ws.cell(13, 5, "USA24101J"); ws.cell(13, 6, "Programming for Problem Solving"); ws.cell(13, 7, 3); ws.cell(13, 8, 2); ws.cell(13, 9, 9); ws.cell(13, 10, 8); ws.cell(13, 11, 17)
    ws.cell(14, 4, "II BCA B"); ws.cell(14, 5, "UCA24M02J"); ws.cell(14, 6, "Multidisciplinary Course – II (CYBER SECURITY)"); ws.cell(14, 7, 3); ws.cell(14, 8, 3)
    ws.cell(15, 4, "I MCA D"); ws.cell(15, 5, "PCA25S01J"); ws.cell(15, 6, "Data Mining Techniques"); ws.cell(15, 7, 0); ws.cell(15, 8, 2)
    ws.cell(16, 4, "I MCA ELE 1"); ws.cell(16, 5, "PCA25D04J"); ws.cell(16, 6, "Natural Language Processing"); ws.cell(16, 7, 3); ws.cell(16, 8, 2)
    ws.merge_cells("B13:B16"); ws.merge_cells("C13:C16"); ws.merge_cells("K13:K16")

    # B4: calculated 15, reported 17
    ws.cell(17, 2, 13); ws.cell(17, 3, "B4"); ws.cell(17, 4, "I BCA B"); ws.cell(17, 5, "USA24101J"); ws.cell(17, 6, "Programming for Problem Solving"); ws.cell(17, 7, 0); ws.cell(17, 8, 1); ws.cell(17, 11, 17)
    ws.cell(18, 4, "II BCA B"); ws.cell(18, 5, "UCA24301J"); ws.cell(18, 6, "Programming using Java"); ws.cell(18, 7, 3); ws.cell(18, 8, 2)
    ws.cell(19, 4, "I MCA ELE 2"); ws.cell(19, 5, "PCA25G03T"); ws.cell(19, 6, "BlockChain Technology"); ws.cell(19, 7, 2); ws.cell(19, 8, 0)
    ws.cell(20, 4, "I MCA F"); ws.cell(20, 5, "PCA25C01J"); ws.cell(20, 6, "Object Oriented Programming using Java"); ws.cell(20, 7, 0); ws.cell(20, 8, 2)
    ws.cell(21, 4, "I MCA D"); ws.cell(21, 5, "PCA25C01J"); ws.cell(21, 6, "Object Oriented Programming using Java"); ws.cell(21, 7, 3); ws.cell(21, 8, 2)
    ws.merge_cells("B17:B21"); ws.merge_cells("C17:C21"); ws.merge_cells("K17:K21")

    # B5: calculated 16, reported 11
    ws.cell(22, 2, 14); ws.cell(22, 3, "B5"); ws.cell(22, 4, "I MCA ELE 1"); ws.cell(22, 5, "PCA25D02J"); ws.cell(22, 6, "Advanced Web Technology"); ws.cell(22, 7, 3); ws.cell(22, 8, 2); ws.cell(22, 11, 11)
    ws.cell(23, 4, "I BCA C"); ws.cell(23, 5, "USA24102J"); ws.cell(23, 6, "Digital Logic Fundamentals"); ws.cell(23, 7, 3); ws.cell(23, 8, 3)
    ws.cell(24, 4, "I MCA ELE 1"); ws.cell(24, 5, "PCA25D04J"); ws.cell(24, 6, "Natural Language Processing"); ws.cell(24, 7, 3); ws.cell(24, 8, 2)
    ws.merge_cells("B22:B24"); ws.merge_cells("C22:C24"); ws.merge_cells("K22:K24")

    # Classroom table
    ws.cell(26, 2, "ROOM NO"); ws.cell(26, 3, "R00M CAPACITY"); ws.cell(26, 4, "DEPARTMENT"); ws.cell(26, 5, "FORE NOON"); ws.cell(26, 6, "Floor No:")
    ws.cell(27, 2, "FSH I - 301"); ws.cell(27, 3, 60); ws.cell(27, 4, "Computer Applications"); ws.cell(27, 5, "I MSC ADS A"); ws.cell(27, 6, "FSH I - 3")
    ws.cell(28, 2, "FSH II - 017"); ws.cell(28, 3, 60); ws.cell(28, 4, "Computer Applications"); ws.cell(28, 5, "I BCA A"); ws.cell(28, 6, "FSH II - Ground Floor")
    ws.cell(29, 2, "FSH II - 018"); ws.cell(29, 3, 60); ws.cell(29, 4, "Computer Applications"); ws.cell(29, 5, "I BCA B"); ws.cell(29, 6, "FSH II - Ground Floor")

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_section_normalization_and_elective_parsing():
    assert normalize_section_name("I MCA GEN AI -A") == "1 MCA GEN AI A"
    assert normalize_section_name("I BCA GenAI B") == "1 BCA GEN AI B"
    assert normalize_section_name("II Msc Ads A") == "2 MSC ADS A"

    e1 = parse_elective_info("II MSC ADS(ELE) -C & D")
    assert e1["is_elective"] is True
    assert e1["resolved"] is True
    assert e1["target_sections"] == ["2 MSC ADS C", "2 MSC ADS D"]

    e2 = parse_elective_info("I MCA ELE 1")
    assert e2["is_elective"] is True
    assert e2["resolved"] is False


def test_college_workload_parser_discrepancies_and_composite_subjects():
    raw = _build_sample_college_workbook_bytes()
    parsed = parse_college_workload_excel(raw)

    assert parsed["metadata"]["academic_year_mismatch"] is True
    assert parsed["summary"]["total_classrooms"] == 3

    # Verify leading zeros and ground floor preserved
    rm_017 = next(r for r in parsed["classrooms"] if r["room_number"] == "FSH - 2 - 017")
    assert rm_017["floor"] == 0
    assert rm_017["capacity"] == 60

    # Verify B3, B4, B5 workload discrepancies caught accurately
    disc = {d["staff_name"]: d for d in parsed["validation"]["workload_discrepancies"]}
    assert disc["B3"]["calculated_total"] == 18 and disc["B3"]["reported_total"] == 17
    assert disc["B4"]["calculated_total"] == 15 and disc["B4"]["reported_total"] == 17
    assert disc["B5"]["calculated_total"] == 16 and disc["B5"]["reported_total"] == 11

    # Verify duplicate subject code UCA24M02J flagged & kept distinct
    codes = {c["code"]: c["titles"] for c in parsed["validation"]["conflicting_subject_codes"]}
    assert "UCA24M02J" in codes
    assert len(codes["UCA24M02J"]) == 2

    # Verify unresolved electives preserved (not guessed)
    assert len(parsed["validation"]["unresolved_electives"]) >= 4


def test_official_rotating_day_order_calendar_even_semester():
    # Official PDF sample: 25 Jan 2027 = DO-I, 26 Jan = Holiday, 27 Jan = DO-II ... 2 Feb = DO-I
    expected = {
        "2027-01-25": ("Monday", "I", False),
        "2027-01-26": ("Tuesday", None, True),
        "2027-01-27": ("Wednesday", "II", False),
        "2027-01-28": ("Thursday", "III", False),
        "2027-01-29": ("Friday", "IV", False),
        "2027-01-30": ("Saturday", None, True),
        "2027-01-31": ("Sunday", None, True),
        "2027-02-01": ("Monday", "V", False),
        "2027-02-02": ("Tuesday", "I", False),
    }
    for dt_str, (wkday, do, is_hol) in expected.items():
        info = get_day_order_info(dt_str)
        assert info["day_of_week_name"] == wkday
        assert info["day_order"] == do
        assert info["is_holiday"] is is_hol

    # First-year special working Saturday in Odd Semester (11 July 2026 = DO-I)
    fy_sat = get_day_order_info("2026-07-11", cohort="FIRST_YEAR")
    assert fy_sat["day_order"] == "I"
    assert fy_sat["is_class_day"] is True


@pytest.mark.asyncio
async def test_college_workload_preview_endpoint():
    raw = _build_sample_college_workbook_bytes()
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

        res = await client.post(
            "/api/v1/admin/import-college-workload/preview",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("Sample_Workload(2).xlsx", raw, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
        )
        assert res.status_code == 200
        data = res.json()
        assert data["summary"]["total_faculty"] == 6
        assert len(data["validation"]["workload_discrepancies"]) == 3

        # Also verify actual commit endpoint handles co-taught (section, subject) rows without IntegrityError
        res_commit = await client.post(
            "/api/v1/admin/import-college-workload",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("Sample_Workload(2).xlsx", raw, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
        )
        assert res_commit.status_code == 200
        assert res_commit.json()["success"] is True
