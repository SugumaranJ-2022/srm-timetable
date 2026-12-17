import hashlib
import io
import re
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple
import openpyxl

PLACEHOLDER_PATTERN = re.compile(r"^[A-Z]{1,3}\d{1,3}$")


def _clean_str(val: Any) -> str:
    if val is None:
        return ""
    return re.sub(r"\s+", " ", str(val).replace("\xa0", " ").replace("\n", " ")).strip()


def _to_int(val: Any, default: int = 0) -> int:
    if val is None or val == "":
        return default
    try:
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return default


def _is_placeholder_faculty(name: str) -> bool:
    return bool(PLACEHOLDER_PATTERN.match(_clean_str(name).upper()))


def normalize_section_name(raw_name: str) -> str:
    """
    Normalizes inconsistent section names while preserving program distinctions
    (BCA, BCA DS, BCA GENAI, MCA, MCA GENAI, MSC ADS) and converting leading
    Roman numerals (I, II, III, IV) to Arabic numbers (1, 2, 3, 4).
    """
    s = _clean_str(raw_name).upper()
    s = re.sub(r"\bGEN\s*AI\b", "GEN AI", s)
    s = re.sub(r"\s*[-–—]\s*([A-Z])$", r" \1", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^IV\b", "4", s)
    s = re.sub(r"^III\b", "3", s)
    s = re.sub(r"^II\b", "2", s)
    s = re.sub(r"^I\b", "1", s)
    return s


def infer_program_info(normalized_sec: str) -> Tuple[str, str, str]:
    """Returns (program_code, program_name, degree_type) without merging distinct programs."""
    s = normalized_sec.upper()
    if "MSC ADS" in s:
        return ("MSC_ADS", "M.Sc Applied Data Science", "PG")
    if "MCA GEN AI" in s or "MCA GENAI" in s:
        return ("MCA_GENAI", "MCA Generative AI", "PG")
    if "MCA" in s:
        return ("MCA_CA", "MCA Computer Applications", "PG")
    if "BCA GEN AI" in s or "BCA GENAI" in s:
        return ("BCA_GENAI", "BCA Generative AI", "UG")
    if "BCA DS" in s:
        return ("BCA_DS", "BCA Data Science", "UG")
    if "BCA" in s:
        return ("BCA_CA", "BCA Computer Applications", "UG")
    return ("CA_GEN", "Computer Applications", "PG")


def parse_elective_info(raw_class: str) -> Dict[str, Any]:
    norm = normalize_section_name(raw_class)
    is_elective = bool(
        re.search(r"\(\s*E(?:LE|LEC)?\s*\)", norm)
        or re.search(r"\bELE\s*\d*\b", norm)
        or "&" in norm
    )
    if not is_elective:
        return {"is_elective": False, "target_sections": [norm], "resolved": True}

    pair_match = re.search(r"^(.*?)\s*\(\s*E(?:LE|LEC)?\s*\)\s*[-–—]?\s*([A-Z])\s*&\s*([A-Z])$", norm)
    if pair_match:
        prefix = re.sub(r"\s+", " ", pair_match.group(1)).strip()
        sec1 = f"{prefix} {pair_match.group(2)}"
        sec2 = f"{prefix} {pair_match.group(3)}"
        return {"is_elective": True, "target_sections": [sec1, sec2], "resolved": True}

    return {"is_elective": True, "target_sections": [], "resolved": False, "label": norm}


def _detect_workload_columns(row_vals: Dict[int, str], merged_values: Dict[Tuple[int, int], Any], r: int) -> Optional[Dict[str, Any]]:
    """Dynamically detects workload table column indices by normalized header names."""
    col_map: Dict[str, int] = {}
    for c, raw_h in row_vals.items():
        h = raw_h.lower().replace("0", "o") if "r00m" in raw_h.lower() else raw_h.lower()
        h = re.sub(r"[^a-z0-9\s]", " ", h)
        h = re.sub(r"\s+", " ", h).strip()
        if h in ("sl no", "slno", "s no", "sno", "serial no", "serial number"):
            col_map["sl_no"] = c
        elif "staff" in h or "faculty" in h:
            col_map["staff"] = c
        elif h in ("class", "section", "class section", "batch"):
            col_map["class"] = c
        elif "subject code" in h or "course code" in h or h == "code":
            col_map["code"] = c
        elif "course title" in h or "subject name" in h or "subject title" in h or h == "title":
            col_map["title"] = c
        elif h == "theory" or h == "theory hrs" or h == "theory hours":
            col_map["theory"] = c
        elif h == "practical" or h == "practical hrs" or h == "practical hours" or h == "lab":
            col_map["practical"] = c
        elif "total" in h and "total" not in col_map:
            col_map["total"] = c

    if "staff" in col_map and "class" in col_map and ("code" in col_map or "title" in col_map):
        total_col = col_map.get("total")
        has_split_totals = bool(total_col and (r, total_col) in merged_values and (r, total_col + 1) in merged_values)
        col_map["has_split_totals"] = 1 if has_split_totals else 0
        return col_map
    return None


def _detect_classroom_columns(row_vals: Dict[int, str]) -> Optional[Dict[str, int]]:
    """Dynamically detects classroom table column indices across spelling variants."""
    col_map: Dict[str, int] = {}
    for c, raw_h in row_vals.items():
        h = raw_h.lower().replace("0", "o")
        h = re.sub(r"[^a-z0-9\s]", " ", h)
        h = re.sub(r"\s+", " ", h).strip()
        if h in ("room no", "room number", "room", "classroom"):
            col_map["room"] = c
        elif "capacity" in h:
            col_map["capacity"] = c
        elif "department" in h or h == "dept":
            col_map["department"] = c
        elif "fore noon" in h or "forenoon" in h or "section" in h:
            col_map["forenoon"] = c
        elif "floor" in h:
            col_map["floor"] = c

    if "room" in col_map and ("capacity" in col_map or "forenoon" in col_map):
        return col_map
    return None


def _parse_room_info(raw_room: str, raw_floor: str, raw_cap: Any, raw_dept: str, raw_forenoon: str, row_idx: int, sheet_name: str) -> Dict[str, Any]:
    room_clean = _clean_str(raw_room)
    # Convert Roman block numerals (FSH I / FSH II / FSH-I / FSH-II) to FSH - 1 / FSH - 2
    room_clean = re.sub(r"(?i)\bFSH\s*[-–—]?\s*II\b", "FSH - 2", room_clean)
    room_clean = re.sub(r"(?i)\bFSH\s*[-–—]?\s*I\b", "FSH - 1", room_clean)
    room_clean = re.sub(r"\s*-\s*", " - ", room_clean)
    room_clean = re.sub(r"\s+", " ", room_clean).strip()

    upper_r = room_clean.upper()
    building = "FSH - 2" if "FSH - 2" in upper_r else ("FSH - 1" if "FSH - 1" in upper_r else "FSH")
    m_num = re.search(r"-\s*([A-Za-z0-9]+)$", room_clean)
    short_num = m_num.group(1) if m_num else room_clean
    floor_str = _clean_str(raw_floor).lower()
    if "ground" in floor_str:
        floor_num = 0
    else:
        m_fl = re.search(r"(\d+)$", floor_str)
        floor_num = int(m_fl.group(1)) if m_fl else 0

    dept_clean = _clean_str(raw_dept)
    return {
        "sheet": sheet_name,
        "row": row_idx,
        "room_number": room_clean,
        "short_number": short_num,
        "building": building,
        "floor": floor_num,
        "capacity": _to_int(raw_cap, 60),
        "department_note": dept_clean,
        "forenoon_section": normalize_section_name(raw_forenoon) if _clean_str(raw_forenoon) else None,
        "projector_available": False if "projector na" in dept_clean.lower() else None,
        "projector_na": "projector na" in dept_clean.lower(),
    }


def parse_college_workload_excel(file_bytes: bytes, target_calendar_year: str = "2026-2027") -> Dict[str, Any]:
    """
    Dynamic, multi-worksheet Excel processing pipeline for SRMIST college workload workbooks.
    Never relies on hardcoded row numbers or fixed column letters.
    """
    file_hash = hashlib.sha256(file_bytes).hexdigest()
    wb_data = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
    wb_formulas = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=False)

    detected_year = None
    detected_semester = None

    faculty_map: Dict[str, Dict[str, Any]] = {}
    block_stats: Dict[str, Dict[str, Any]] = {}
    allocations: List[Dict[str, Any]] = []
    classrooms: List[Dict[str, Any]] = []
    subjects_by_key: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    code_titles_map: Dict[str, set] = defaultdict(set)
    uncached_formula_cells: List[Dict[str, Any]] = []

    for ws in wb_data.worksheets:
        ws_f = wb_formulas[ws.title]
        merged_values: Dict[Tuple[int, int], Any] = {}
        for m_range in ws.merged_cells.ranges:
            top_left_val = ws.cell(m_range.min_row, m_range.min_col).value
            for rr in range(m_range.min_row, m_range.max_row + 1):
                for cc in range(m_range.min_col, m_range.max_col + 1):
                    merged_values[(rr, cc)] = top_left_val

        def cell_val(rr: int, cc: Optional[int]) -> Any:
            if not cc:
                return None
            v = ws.cell(rr, cc).value
            if v is None and (rr, cc) in merged_values:
                return merged_values[(rr, cc)]
            if v is None:
                fv = ws_f.cell(rr, cc).value
                if isinstance(fv, str) and fv.startswith("="):
                    uncached_formula_cells.append({"sheet": ws.title, "row": rr, "col": cc, "formula": fv})
            return v

        current_block = f"{ws.title} — Default Block"
        mode = None
        w_cols: Optional[Dict[str, Any]] = None
        r_cols: Optional[Dict[str, int]] = None
        current_sl = None
        current_staff = None
        current_reported_total = 0

        for r in range(1, ws.max_row + 1):
            row_strs = {c: _clean_str(cell_val(r, c)) for c in range(1, ws.max_column + 1)}
            non_empty = [v for v in row_strs.values() if v]
            if not non_empty:
                continue

            joined_upper = " ".join(non_empty).upper()
            if "WORKLOAD ALLOCATION" in joined_upper:
                current_block = non_empty[0]
                m_yr = re.search(r"(20\d{2}\s*-\s*\d{2,4})", current_block)
                if m_yr:
                    detected_year = m_yr.group(1).replace(" ", "")
                if "ODD" in current_block.upper():
                    detected_semester = "Odd Semester"
                elif "EVEN" in current_block.upper():
                    detected_semester = "Even Semester"
                mode = None
                w_cols = None
                current_sl = None
                current_staff = None
                current_reported_total = 0
                continue

            detected_w = _detect_workload_columns(row_strs, merged_values, r)
            if detected_w:
                mode = "WORKLOAD"
                w_cols = detected_w
                current_sl = None
                current_staff = None
                current_reported_total = 0
                if current_block not in block_stats:
                    block_stats[current_block] = {
                        "block": current_block,
                        "sheet": ws.title,
                        "allocation_rows": 0,
                        "staff_count": 0,
                        "theory_hours": 0,
                        "practical_hours": 0,
                        "total_hours": 0,
                    }
                continue

            detected_r = _detect_classroom_columns(row_strs)
            if detected_r:
                mode = "CLASSROOM"
                r_cols = detected_r
                current_sl = None
                current_staff = None
                continue

            if mode == "WORKLOAD" and w_cols:
                d_val = row_strs.get(w_cols["class"], "")
                e_val = row_strs.get(w_cols.get("code", 0), "")
                f_val = row_strs.get(w_cols.get("title", 0), "")
                if not d_val and not e_val and not f_val:
                    continue

                sl_val = row_strs.get(w_cols.get("sl_no", 0), "")
                staff_val = row_strs.get(w_cols["staff"], "")
                tot_col = w_cols.get("total")
                has_split = bool(w_cols.get("has_split_totals"))

                if (sl_val and sl_val != str(current_sl)) or (staff_val and staff_val != current_staff):
                    current_sl = sl_val or current_sl
                    current_staff = staff_val or current_staff
                    if tot_col:
                        if has_split:
                            current_reported_total = _to_int(cell_val(r, tot_col + 2), 0)
                        else:
                            current_reported_total = _to_int(cell_val(r, tot_col + 1), 0)

                if not current_staff:
                    continue

                theory_hrs = _to_int(cell_val(r, w_cols.get("theory")), 0)
                practical_hrs = _to_int(cell_val(r, w_cols.get("practical")), 0)
                row_total = theory_hrs + practical_hrs

                fac_key = f"{current_block}::{current_staff}"
                if current_staff not in faculty_map:
                    faculty_map[current_staff] = {
                        "sl_no": current_sl,
                        "name": current_staff,
                        "is_placeholder": _is_placeholder_faculty(current_staff),
                        "block": current_block,
                        "sheet": ws.title,
                        "reported_total": current_reported_total,
                        "calculated_theory": 0,
                        "calculated_practical": 0,
                        "calculated_total": 0,
                        "allocations_count": 0,
                    }
                    block_stats[current_block]["staff_count"] += 1

                fac = faculty_map[current_staff]
                fac["calculated_theory"] += theory_hrs
                fac["calculated_practical"] += practical_hrs
                fac["calculated_total"] += row_total
                fac["allocations_count"] += 1

                bs = block_stats[current_block]
                bs["allocation_rows"] += 1
                bs["theory_hours"] += theory_hrs
                bs["practical_hours"] += practical_hrs
                bs["total_hours"] += row_total

                elective_info = parse_elective_info(d_val)
                norm_class = normalize_section_name(d_val)
                prog_code, prog_name, degree_type = infer_program_info(norm_class)
                norm_title = _clean_str(f_val)
                sub_code = _clean_str(e_val).upper()

                if sub_code:
                    code_titles_map[sub_code].add(norm_title)
                    comp_key = (sub_code, norm_title.lower(), prog_code)
                    if comp_key not in subjects_by_key:
                        subjects_by_key[comp_key] = {
                            "code": sub_code,
                            "title": norm_title,
                            "program_code": prog_code,
                            "theory_hours": theory_hrs,
                            "practical_hours": practical_hrs,
                            "total_hours": row_total,
                        }

                allocations.append({
                    "sheet": ws.title,
                    "source_row": r,
                    "block": current_block,
                    "staff_name": current_staff,
                    "is_placeholder_staff": _is_placeholder_faculty(current_staff),
                    "raw_class": d_val,
                    "normalized_class": norm_class,
                    "program_code": prog_code,
                    "program_name": prog_name,
                    "degree_type": degree_type,
                    "subject_code": sub_code,
                    "course_title": norm_title,
                    "theory_hours": theory_hrs,
                    "practical_hours": practical_hrs,
                    "total_hours": row_total,
                    "is_elective": elective_info["is_elective"],
                    "elective_resolved": elective_info["resolved"],
                    "target_sections": elective_info["target_sections"],
                })

            elif mode == "CLASSROOM" and r_cols:
                rm_val = row_strs.get(r_cols["room"], "")
                if rm_val:
                    classrooms.append(_parse_room_info(
                        rm_val,
                        row_strs.get(r_cols.get("floor", 0), ""),
                        cell_val(r, r_cols.get("capacity")),
                        row_strs.get(r_cols.get("department", 0), ""),
                        row_strs.get(r_cols.get("forenoon", 0), ""),
                        r,
                        ws.title,
                    ))

    workload_discrepancies = [
        {
            "staff_name": fac["name"],
            "block": fac["block"],
            "reported_total": fac["reported_total"],
            "calculated_theory": fac["calculated_theory"],
            "calculated_practical": fac["calculated_practical"],
            "calculated_total": fac["calculated_total"],
            "difference": fac["calculated_total"] - fac["reported_total"],
            "severity": "WARNING",
            "explanation": f"{fac['name']}: calculated workload is {fac['calculated_total']} hrs (Theory {fac['calculated_theory']} + Practical {fac['calculated_practical']}), but reported total in Excel is {fac['reported_total']}.",
        }
        for fac in faculty_map.values()
        if fac["reported_total"] != fac["calculated_total"]
    ]

    conflicting_subject_codes = [
        {"code": code, "titles": sorted(list(titles)), "severity": "WARNING"}
        for code, titles in code_titles_map.items()
        if len(titles) > 1
    ]

    # Detect split-faculty / multi-faculty allocations on the same (section, subject_code)
    sec_sub_allocs = defaultdict(list)
    section_hours = defaultdict(int)
    unresolved_electives = []

    for a in allocations:
        if a["is_elective"] and not a["elective_resolved"]:
            unresolved_electives.append({
                "sheet": a["sheet"],
                "source_row": a["source_row"],
                "raw_class": a["raw_class"],
                "subject_code": a["subject_code"],
                "course_title": a["course_title"],
                "staff_name": a["staff_name"],
                "hours": a["total_hours"],
            })
        elif a["elective_resolved"]:
            for sec in a["target_sections"]:
                section_hours[sec] += a["total_hours"]
                sec_sub_allocs[(sec, a["subject_code"], a["course_title"])].append(a)

    split_faculty_allocations = []
    for (sec, code, title), alist in sec_sub_allocs.items():
        if len({x["staff_name"] for x in alist}) > 1:
            split_faculty_allocations.append({
                "section": sec,
                "subject_code": code,
                "course_title": title,
                "parts": [
                    {
                        "staff_name": x["staff_name"],
                        "theory_hours": x["theory_hours"],
                        "practical_hours": x["practical_hours"],
                        "total_hours": x["total_hours"],
                        "source_row": x["source_row"],
                    }
                    for x in alist
                ],
            })

    classroom_sections = {c["forenoon_section"] for c in classrooms if c.get("forenoon_section")}
    all_sections = sorted(set(section_hours.keys()) | classroom_sections)
    sections_without_subjects = sorted([s for s in classroom_sections if section_hours.get(s, 0) == 0])
    missing_classroom_mappings = sorted([s for s in section_hours.keys() if s not in classroom_sections])
    partial_sections = sorted([s for s, hrs in section_hours.items() if 0 < hrs < 25])
    overloaded_sections = sorted([s for s, hrs in section_hours.items() if hrs > 25])

    year_mismatch = bool(detected_year and detected_year not in target_calendar_year and "2025-26" in detected_year)

    return {
        "valid": len(overloaded_sections) == 0 and len(faculty_map) > 0,
        "file_hash": file_hash,
        "worksheets": wb_data.sheetnames,
        "blocks": list(block_stats.values()),
        "metadata": {
            "detected_academic_year": detected_year or "Unknown",
            "detected_semester": detected_semester or "Unknown",
            "target_calendar_year": target_calendar_year,
            "academic_year_mismatch": year_mismatch,
            "availability_assumption": "Provisional default: all imported faculty assumed available DO-I to DO-V, Hours 1-5 (25 slots/cycle).",
            "lab_inventory_note": "No separate laboratory inventory in Excel; practical hours marked provisional until lab rooms are designated.",
        },
        "summary": {
            "total_worksheets": len(wb_data.sheetnames),
            "total_blocks": len(block_stats),
            "total_faculty": len(faculty_map),
            "placeholder_faculty_count": sum(1 for f in faculty_map.values() if f["is_placeholder"]),
            "total_classrooms": len(classrooms),
            "total_laboratories": 0,
            "total_subjects": len(subjects_by_key),
            "total_sections": len(all_sections),
            "total_allocations": len(allocations),
            "total_theory_hours": sum(f["calculated_theory"] for f in faculty_map.values()),
            "total_practical_hours": sum(f["calculated_practical"] for f in faculty_map.values()),
            "total_calculated_workload": sum(f["calculated_total"] for f in faculty_map.values()),
            "total_reported_workload": sum(f["reported_total"] for f in faculty_map.values()),
        },
        "faculty": list(faculty_map.values()),
        "classrooms": classrooms,
        "subjects": list(subjects_by_key.values()),
        "allocations": allocations,
        "section_hours": dict(section_hours),
        "validation": {
            "workload_discrepancies": workload_discrepancies,
            "conflicting_subject_codes": conflicting_subject_codes,
            "split_faculty_allocations": split_faculty_allocations,
            "unresolved_electives": unresolved_electives,
            "sections_without_subjects": sections_without_subjects,
            "missing_classroom_mappings": missing_classroom_mappings,
            "partial_sections": partial_sections,
            "overloaded_sections": overloaded_sections,
            "uncached_formula_cells": uncached_formula_cells,
        },
    }
