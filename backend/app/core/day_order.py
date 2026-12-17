import datetime
from zoneinfo import ZoneInfo
from typing import Optional, Dict, Any, List
from backend.app.core.config import settings

IST = ZoneInfo(settings.TIMEZONE)

def ist_now() -> datetime.datetime:
    """Returns current institutional datetime in Asia/Kolkata (IST)."""
    return datetime.datetime.now(IST)

def ist_today() -> datetime.date:
    """Returns current institutional date in Asia/Kolkata (IST)."""
    return ist_now().date()

# Official SRMIST FSH 2026-2027 Academic Calendar Holidays (from Approved UG & PG Academic Calendar)
OFFICIAL_HOLIDAYS = {
    # June 2026
    '2026-06-20', '2026-06-21', '2026-06-26', '2026-06-27', '2026-06-28',
    # July 2026
    '2026-07-04', '2026-07-05', '2026-07-11', '2026-07-12',
    '2026-07-18', '2026-07-19', '2026-07-25', '2026-07-26',
    # August 2026
    '2026-08-01', '2026-08-02', '2026-08-08', '2026-08-09',
    '2026-08-15', '2026-08-16', '2026-08-22', '2026-08-23',
    '2026-08-26', '2026-08-29', '2026-08-30',
    # September 2026
    '2026-09-05', '2026-09-06', '2026-09-12', '2026-09-13',
    '2026-09-14', '2026-09-19', '2026-09-20', '2026-09-26', '2026-09-27',
    # October 2026
    '2026-10-02', '2026-10-03', '2026-10-04', '2026-10-10', '2026-10-11',
    '2026-10-17', '2026-10-18', '2026-10-19', '2026-10-20',
    '2026-10-25', '2026-10-31',
    # November 2026
    '2026-11-01', '2026-11-07', '2026-11-08', '2026-11-15',
    '2026-11-22', '2026-11-28', '2026-11-29',
    # December 2026 (includes Winter Holidays Dec 23-31)
    '2026-12-05', '2026-12-06', '2026-12-12', '2026-12-13',
    '2026-12-19', '2026-12-20',
    '2026-12-23', '2026-12-24', '2026-12-25', '2026-12-26',
    '2026-12-27', '2026-12-28', '2026-12-29', '2026-12-30', '2026-12-31',
    # January 2027
    '2027-01-01', '2027-01-02', '2027-01-03', '2027-01-09', '2027-01-10',
    '2027-01-14', '2027-01-15', '2027-01-16', '2027-01-17',
    '2027-01-23', '2027-01-24', '2027-01-26', '2027-01-30', '2027-01-31',
    # February 2027
    '2027-02-06', '2027-02-07', '2027-02-13', '2027-02-14',
    '2027-02-20', '2027-02-21', '2027-02-27', '2027-02-28',
    # March 2027
    '2027-03-06', '2027-03-07', '2027-03-10', '2027-03-13', '2027-03-14',
    '2027-03-20', '2027-03-21', '2027-03-22', '2027-03-26',
    '2027-03-27', '2027-03-28',
    # April 2027
    '2027-04-03', '2027-04-04', '2027-04-08', '2027-04-11',
    '2027-04-14', '2027-04-18', '2027-04-19', '2027-04-25',
    # May 2027
    '2027-05-01', '2027-05-02', '2027-05-09', '2027-05-16',
    '2027-05-17', '2027-05-22', '2027-05-23', '2027-05-29', '2027-05-30',
}

# First-year Odd Semester special working Saturdays in official PDF (First Years have DO, Others='-')
FIRST_YEAR_SPECIAL_SATURDAYS = {
    '2026-07-11': 'I',
    '2026-07-18': 'II',
    '2026-08-01': 'III',
    '2026-08-22': 'IV',
    '2026-09-12': 'V',
    '2026-09-19': 'I',
}

DO_TO_WEEKDAY_MAP = {
    'I':   'Monday',
    'II':  'Tuesday',
    'III': 'Wednesday',
    'IV':  'Thursday',
    'V':   'Friday',
}

def _cycle_semester_range(
    start_date: datetime.date,
    end_date: datetime.date,
    holidays: set,
    result_map: Dict[str, str],
    special_saturdays: Optional[Dict[str, str]] = None
) -> None:
    day_orders = ['I', 'II', 'III', 'IV', 'V']
    current = start_date
    order_idx = 0
    while current <= end_date:
        date_str = current.strftime("%Y-%m-%d")
        weekday = current.weekday()
        if special_saturdays and date_str in special_saturdays:
            result_map[date_str] = special_saturdays[date_str]
        elif weekday < 5 and date_str not in holidays:
            result_map[date_str] = day_orders[order_idx % 5]
            order_idx += 1
        current += datetime.timedelta(days=1)


def build_day_order_map(
    custom_holidays: Optional[List[str]] = None,
    anchor_date_str: Optional[str] = None,
    cohort: str = "ALL"
) -> Dict[str, str]:
    result_map: Dict[str, str] = {}
    extra_holidays = set(custom_holidays) if custom_holidays else set()
    holidays = OFFICIAL_HOLIDAYS | extra_holidays

    # Odd Semester 2026-27 (Jun 24 - Oct 12, 2026; First-years include special working Saturdays)
    odd_start = datetime.date(2026, 6, 24)
    odd_end = datetime.date(2026, 10, 12)
    special_sats = FIRST_YEAR_SPECIAL_SATURDAYS if cohort.upper() == "FIRST_YEAR" else None
    _cycle_semester_range(odd_start, odd_end, holidays, result_map, special_saturdays=special_sats)

    # Even Semester 2026-27 (Nov 30, 2026 - Apr 1, 2027)
    even_anchor = anchor_date_str or settings.DAY_ORDER_ANCHOR_DATE
    try:
        even_start = datetime.datetime.strptime(even_anchor, "%Y-%m-%d").date()
        if even_start < datetime.date(2026, 11, 1):
            even_start = datetime.date(2026, 11, 30)
    except ValueError:
        even_start = datetime.date(2026, 11, 30)
    even_end = datetime.date(2027, 4, 1)
    _cycle_semester_range(even_start, even_end, holidays, result_map)

    return result_map


_CACHED_DAY_ORDER_MAP = None


def get_day_order_info(
    target_date_str: str,
    custom_holidays: Optional[List[str]] = None,
    cohort: str = "ALL",
    override_day_order: Optional[str] = None
) -> Dict[str, Any]:
    global _CACHED_DAY_ORDER_MAP
    if _CACHED_DAY_ORDER_MAP is None or custom_holidays or cohort != "ALL":
        day_map = build_day_order_map(custom_holidays, cohort=cohort)
        if not custom_holidays and cohort == "ALL":
            _CACHED_DAY_ORDER_MAP = day_map
    else:
        day_map = _CACHED_DAY_ORDER_MAP

    try:
        parsed = datetime.datetime.strptime(target_date_str, "%Y-%m-%d").date()
    except ValueError:
        parsed = ist_today()
        target_date_str = parsed.strftime("%Y-%m-%d")

    day_of_week_name = parsed.strftime("%A")
    is_weekend = parsed.weekday() >= 5
    is_special_working_sat = (cohort.upper() == "FIRST_YEAR" and target_date_str in FIRST_YEAR_SPECIAL_SATURDAYS)

    extra_holidays = set(custom_holidays) if custom_holidays else set()
    is_holiday = (not is_special_working_sat) and (is_weekend or target_date_str in OFFICIAL_HOLIDAYS or target_date_str in extra_holidays)

    day_order = override_day_order or day_map.get(target_date_str)
    if is_holiday and not override_day_order:
        day_order = None
    timetable_day = DO_TO_WEEKDAY_MAP.get(day_order) if day_order else None

    return {
        "date_str": target_date_str,
        "day_of_week_name": day_of_week_name,
        "day_order": day_order,
        "day_order_label": f"DO-{day_order}" if day_order else None,
        "timetable_day": timetable_day,
        "is_class_day": not is_holiday and bool(day_order),
        "is_holiday": is_holiday,
        "is_weekend": is_weekend,
        "cohort": cohort,
    }
