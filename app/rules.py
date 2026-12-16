"""Clinic rules in plain Python. The LLM cannot change or skip these."""
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

KARACHI = ZoneInfo("Asia/Karachi")
CLINIC = json.loads((Path(__file__).parent.parent / "data" / "clinic.json").read_text(encoding="utf-8"))
DOCTORS = {d["id"]: d for d in CLINIC["doctors"]}

DAYS_FROM_TODAY = {
    "today": 0, "aaj": 0, "aj": 0, "آج": 0,
    "tomorrow": 1, "kal": 1, "کل": 1,
    "day after tomorrow": 2, "parson": 2, "parso": 2, "parsoon": 2, "پرسوں": 2,
}
# Number = Python weekday (Monday is 0)
WEEKDAYS = {
    "monday": 0, "pir": 0, "peer": 0, "somwar": 0, "پیر": 0,
    "tuesday": 1, "mangal": 1, "منگل": 1,
    "wednesday": 2, "budh": 2, "بدھ": 2,
    "thursday": 3, "jumerat": 3, "jumeraat": 3, "جمعرات": 3,
    "friday": 4, "juma": 4, "jumma": 4, "jume": 4, "jumme": 4, "jumay": 4, "jummay": 4, "jummah": 4,
    "جمعہ": 4, "جمعے": 4,  # جمعے is how جمعہ is written before کو
    "saturday": 5, "hafta": 5, "ہفتہ": 5,
    "sunday": 6, "itwar": 6, "itwaar": 6, "اتوار": 6,
}


class RuleError(Exception):
    """A request the clinic rules do not allow. The text is shown to the LLM."""


def now_karachi() -> datetime:
    return datetime.now(KARACHI)


def find_doctor(name: str) -> dict:
    words = set(re.sub(r"[^a-z ]", " ", name.lower()).split()) - {"dr", "doctor"}
    matches = [d for d in DOCTORS.values()
               if words and words <= set(d["name"].lower().split())]
    if len(matches) != 1:
        names = ", ".join(d["name"] for d in DOCTORS.values())
        raise RuleError(f"No single doctor matches '{name}'. Doctors: {names}.")
    return matches[0]


def resolve_date(text: str, now: datetime) -> date:
    """Turn 'kal', 'Friday' or '2026-12-17' into an exact date."""
    word = text.strip().lower()
    if word in DAYS_FROM_TODAY:
        return now.date() + timedelta(days=DAYS_FROM_TODAY[word])
    if word in WEEKDAYS:  # the next such day; today counts
        return now.date() + timedelta(days=(WEEKDAYS[word] - now.weekday()) % 7)
    try:
        return datetime.strptime(word, "%Y-%m-%d").date()
    except ValueError:
        raise RuleError(f"Date '{text}' is not clear. Ask the patient for the exact date.")


def parse_time(text: str) -> str:
    for fmt in ("%H:%M", "%I:%M %p", "%I %p"):
        try:
            return datetime.strptime(text.strip().upper(), fmt).strftime("%H:%M")
        except ValueError:
            continue
    raise RuleError(f"Time '{text}' is not clear. Ask the patient for the time.")


def show_times(times: list[str]) -> str:
    """['17:00', '17:30'] becomes '5:00 PM, 5:30 PM'."""
    return ", ".join(datetime.strptime(t, "%H:%M").strftime("%I:%M %p").lstrip("0") for t in times) or "none"


def open_slots(doctor: dict, day: date, now: datetime) -> list[str]:
    """Every slot that may be booked that day, before removing taken ones."""
    if day < now.date():
        raise RuleError(f"{day} is in the past.")
    if day > now.date() + timedelta(days=CLINIC["max_days_ahead"]):
        raise RuleError(f"Bookings open only {CLINIC['max_days_ahead']} days ahead.")
    if day.isoformat() in CLINIC["closed_dates"]:
        raise RuleError(f"The clinic is closed on {day}.")
    if day.strftime("%A") not in doctor["days"]:
        raise RuleError(f"{doctor['name']} is not available on {day:%A}. Days: {', '.join(doctor['days'])}.")

    slot = datetime.combine(day, datetime.strptime(doctor["start"], "%H:%M").time(), KARACHI)
    end = datetime.combine(day, datetime.strptime(doctor["end"], "%H:%M").time(), KARACHI)
    slots = []
    while slot < end:
        if slot > now:
            slots.append(slot.strftime("%H:%M"))
        slot += timedelta(minutes=CLINIC["slot_minutes"])
    return slots


def check_bookable(doctor: dict, day: date, time: str, now: datetime) -> None:
    slots = open_slots(doctor, day, now)
    if time not in slots:
        raise RuleError(f"{show_times([time])} cannot be booked on {day}. Clinic slots: {show_times(slots)}.")
