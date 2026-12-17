"""The tools the LLM can ask for. Each class name is the tool name the LLM sees."""
import json
from typing import Literal

from pydantic import BaseModel, Field

from app.rules import CLINIC, DOCTORS, RuleError, check_bookable, find_doctor, open_slots, parse_time, resolve_date, show_times

DATE_HELP = "The patient's own day word (today, kal, parson, friday) or an exact date as YYYY-MM-DD"


class check_slots(BaseModel):
    """Get a doctor's free appointment times on one day."""
    doctor: str = Field(description="Doctor's name in English letters")
    date: str = Field(description=DATE_HELP)


class book(BaseModel):
    """Request a booking. The system asks the patient to confirm. Use only when all four details are known."""
    doctor: str = Field(description="Doctor's name in English letters")
    date: str = Field(description=DATE_HELP)
    time: str = Field(description="24-hour time, HH:MM")
    patient_name: str = Field(min_length=2, max_length=60)


class cancel(BaseModel):
    """Request cancelling one of this patient's own bookings. The system asks the patient to confirm."""
    booking_id: int


class move(BaseModel):
    """Request moving one of this patient's own bookings to a new day or time, with the same doctor.
    The system asks the patient to confirm."""
    booking_id: int
    date: str = Field(description=DATE_HELP)
    time: str = Field(description="24-hour time, HH:MM")


class clinic_faq(BaseModel):
    """Get the clinic's facts: timings, fees, address, phone, payment, doctors."""
    question: str


class not_sure(BaseModel):
    """Use ONLY when you cannot understand the request, or it is outside what you can do.
    Never use it for a missing detail such as the date or doctor: ask the patient for that instead."""
    reason: Literal["medical_advice", "other_patients", "other"] = Field(
        default="other", description="medical_advice if they ask about medicine, symptoms or treatment. "
        "other_patients if they ask who else has a booking, or about anyone else's booking or details")


class talk_to_person(BaseModel):
    """Use when the patient asks to talk to a person or staff member."""


TOOLS = [check_slots, book, cancel, move, clinic_faq, not_sure, talk_to_person]


def free_slots(db, doctor, day, now) -> list[str]:
    slots, taken = open_slots(doctor, day, now), db.taken_times(doctor["id"], day.isoformat())
    if doctor["id"] in db.absent_doctors(day.isoformat()):
        raise RuleError(f"{doctor['name']} is not at the clinic on {day}. Offer another day or another doctor.")
    return [t for t in slots if t not in taken]


def run_read_only(name: str, args: dict, db, now) -> str:
    """Tools that only look things up, so they need no confirmation."""
    if name == "check_slots":
        request = check_slots(**args)
        doctor, day = find_doctor(request.doctor), resolve_date(request.date, now)
        slots = free_slots(db, doctor, day, now)
        return (f"{doctor['name']}, {day:%A} {day}: free times: {show_times(slots)}. "
                "If the patient already gave a free time and a name, call book now. Otherwise tell them these times.")
    if name == "clinic_faq":
        # The file is small, so we return all of it and the LLM picks the answer.
        return json.dumps(CLINIC, ensure_ascii=False)
    raise RuleError(f"There is no tool called '{name}'.")


def free_day_and_time(request, doctor, db, now) -> dict:
    """The exact day and time asked for, if the doctor is free then."""
    day, time = resolve_date(request.date, now), parse_time(request.time)
    check_bookable(doctor, day, time, now)
    free = free_slots(db, doctor, day, now)
    if time not in free:
        raise RuleError(f"{show_times([time])} is already taken. Free times: {show_times(free)}.")
    return {"date": day.isoformat(), "time": time}


def prepare_action(name: str, args: dict, patient, db, now) -> dict:
    """Check a booking, move or cancellation and return its exact details. Changes nothing."""
    if name == "book":
        request = book(**args)
        doctor = find_doctor(request.doctor)
        return {"type": "book", "doctor_id": doctor["id"], "doctor": doctor["name"],
                **free_day_and_time(request, doctor, db, now), "name": " ".join(request.patient_name.split())}

    request = move(**args) if name == "move" else cancel(**args)
    for b in db.upcoming(patient.channel, patient.user_id, now):
        if b["id"] == request.booking_id:
            doctor = DOCTORS[b["doctor_id"]]
            when = {"date": b["date"], "time": b["time"]}
            if name == "move":
                when = {"old_date": b["date"], "old_time": b["time"], **free_day_and_time(request, doctor, db, now)}
            return {"type": name, "id": b["id"], "doctor_id": doctor["id"], "doctor": doctor["name"],
                    **when, "name": b["patient_name"]}
    raise RuleError("This patient has no upcoming booking with that number.")
