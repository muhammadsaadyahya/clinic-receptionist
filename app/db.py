"""SQLite storage: bookings, chats that need staff, and handled message ids and daily reply counts."""
import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel TEXT NOT NULL, user_id TEXT NOT NULL,
    doctor_id TEXT NOT NULL, date TEXT NOT NULL, time TEXT NOT NULL,
    patient_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'booked' CHECK (status IN ('booked', 'cancelled')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- The double-booking rule. Cancelled rows don't count, so the slot can be used again.
CREATE UNIQUE INDEX IF NOT EXISTS one_active_booking_per_slot
    ON bookings (doctor_id, date, time) WHERE status = 'booked';

CREATE TABLE IF NOT EXISTS help_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel TEXT NOT NULL, user_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_request_per_chat
    ON help_requests (channel, user_id) WHERE status = 'open';

CREATE TABLE IF NOT EXISTS handled_messages (
    channel TEXT NOT NULL, message_id TEXT NOT NULL,
    PRIMARY KEY (channel, message_id)
);

-- Voice notes already transcribed, kept for one day
CREATE TABLE IF NOT EXISTS transcripts (
    fingerprint TEXT PRIMARY KEY, text TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS daily_replies (
    channel TEXT NOT NULL, day TEXT NOT NULL, count INTEGER NOT NULL,
    PRIMARY KEY (channel, day)
);

-- Messages to patients after staff cancel a booking.
-- waiting: not sent yet. taken: n8n is sending it. sent: WhatsApp accepted it. call: staff must phone the patient.
CREATE TABLE IF NOT EXISTS notices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id INTEGER NOT NULL UNIQUE REFERENCES bookings (id),
    text TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('waiting', 'taken', 'sent', 'call'))
);

-- Days when staff said a doctor is absent. The two rules below refuse any booking on such a day,
-- even one the patient confirms at the same moment.
CREATE TABLE IF NOT EXISTS absences (
    doctor_id TEXT NOT NULL, date TEXT NOT NULL,
    PRIMARY KEY (doctor_id, date)
);
CREATE TRIGGER IF NOT EXISTS no_booking_when_absent BEFORE INSERT ON bookings
    WHEN EXISTS (SELECT 1 FROM absences WHERE doctor_id = NEW.doctor_id AND date = NEW.date)
    BEGIN SELECT RAISE(ABORT, 'doctor is absent'); END;
CREATE TRIGGER IF NOT EXISTS no_move_when_absent BEFORE UPDATE OF date, time ON bookings
    WHEN EXISTS (SELECT 1 FROM absences WHERE doctor_id = NEW.doctor_id AND date = NEW.date)
    BEGIN SELECT RAISE(ABORT, 'doctor is absent'); END;

CREATE TABLE IF NOT EXISTS staff_sessions (
    fingerprint TEXT PRIMARY KEY, expires_at TEXT NOT NULL
);
"""


class SlotTaken(Exception):
    pass


class Database:
    def __init__(self, path):
        self.path = str(path)
        with self._connect() as con:
            con.executescript(SCHEMA)

    @contextmanager
    def _connect(self):
        """A new connection each time, so it is safe to use from many threads."""
        con = sqlite3.connect(self.path, timeout=10)
        con.row_factory = sqlite3.Row
        try:
            with con:  # commits, or rolls back on an error
                yield con
        finally:
            con.close()

    def book(self, channel, user_id, doctor_id, date, time, patient_name) -> int:
        try:
            with self._connect() as con:
                return con.execute(
                    "INSERT INTO bookings (channel, user_id, doctor_id, date, time, patient_name)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (channel, user_id, doctor_id, date, time, patient_name)).lastrowid
        except sqlite3.IntegrityError:
            raise SlotTaken()

    def cancel(self, channel, user_id, booking_id) -> bool:
        """The WHERE clause means a patient can only cancel their own booking."""
        with self._connect() as con:
            return con.execute(
                "UPDATE bookings SET status = 'cancelled'"
                " WHERE id = ? AND channel = ? AND user_id = ? AND status = 'booked'",
                (booking_id, channel, user_id)).rowcount == 1

    def move(self, channel, user_id, booking_id, date, time) -> bool:
        """One step, so the old slot is given up only if the new one is free."""
        try:
            with self._connect() as con:
                return con.execute(
                    "UPDATE bookings SET date = ?, time = ?"
                    " WHERE id = ? AND channel = ? AND user_id = ? AND status = 'booked'",
                    (date, time, booking_id, channel, user_id)).rowcount == 1
        except sqlite3.IntegrityError:
            raise SlotTaken()

    def upcoming(self, channel, user_id, now) -> list[dict]:
        """This patient's own future bookings."""
        with self._connect() as con:
            return [dict(r) for r in con.execute(
                "SELECT * FROM bookings WHERE channel = ? AND user_id = ? AND status = 'booked'"
                " AND date || ' ' || time > ? ORDER BY date, time",
                (channel, user_id, now.strftime("%Y-%m-%d %H:%M")))]

    def from_day(self, date) -> list[dict]:
        """Everyone's bookings from this day on, cancelled ones too. For clinic staff only."""
        with self._connect() as con:
            return [dict(r) for r in con.execute(
                "SELECT id, channel, user_id, doctor_id, date, time, patient_name, status FROM bookings WHERE date >= ?"
                " ORDER BY id", (date,))]

    # --- for the staff dashboard ---

    def bookings_in(self, day_or_month) -> list[dict]:
        """Everyone's bookings, cancelled ones too. Takes 2026-12-17 or 2026-12."""
        with self._connect() as con:
            return [dict(r) for r in con.execute(
                "SELECT b.*, n.status AS notice FROM bookings b LEFT JOIN notices n ON n.booking_id = b.id"
                " WHERE b.date LIKE ? ORDER BY b.date, b.time, b.doctor_id, b.id", (day_or_month + "%",))]

    def booking(self, booking_id) -> dict | None:
        with self._connect() as con:
            row = con.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
            return dict(row) if row else None

    def staff_cancel(self, seen, text, notice) -> bool:
        """Cancel and save the message to the patient in one step, so neither can happen without the other."""
        with self._connect() as con:
            done = con.execute(
                "UPDATE bookings SET status = 'cancelled' WHERE id = ? AND date = ? AND time = ? AND status = 'booked'",
                (seen["id"], seen["date"], seen["time"])).rowcount == 1
            if done:
                con.execute("INSERT INTO notices (booking_id, text, status) VALUES (?, ?, ?)", (seen["id"], text, notice))
            return done

    def mark_absent(self, doctor_id, date) -> None:
        with self._connect() as con:
            con.execute("INSERT OR IGNORE INTO absences VALUES (?, ?)", (doctor_id, date))

    def absent_doctors(self, date) -> set[str]:
        with self._connect() as con:
            return {r["doctor_id"] for r in con.execute("SELECT doctor_id FROM absences WHERE date = ?", (date,))}

    def take_notices(self) -> list[dict]:
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")  # two callers can't take the same notice
            rows = [dict(r) for r in con.execute(
                "SELECT n.id, n.text, b.channel, b.user_id FROM notices n JOIN bookings b ON b.id = n.booking_id"
                " WHERE n.status = 'waiting' ORDER BY n.id LIMIT 10")]
            con.executemany("UPDATE notices SET status = 'taken' WHERE id = ?", [(r["id"],) for r in rows])
            return rows

    def set_notice(self, notice_id, status) -> None:
        with self._connect() as con:
            con.execute("UPDATE notices SET status = ? WHERE id = ? AND status = 'taken'", (status, notice_id))

    def open_requests(self) -> list[dict]:
        with self._connect() as con:
            return [dict(r) for r in con.execute("SELECT * FROM help_requests WHERE status = 'open' ORDER BY id")]

    def close_request(self, request_id) -> bool:
        with self._connect() as con:
            return con.execute("UPDATE help_requests SET status = 'done' WHERE id = ? AND status = 'open'",
                               (request_id,)).rowcount == 1

    def open_session(self, fingerprint, hours) -> None:
        with self._connect() as con:
            con.execute("DELETE FROM staff_sessions WHERE expires_at < datetime('now')")
            con.execute("INSERT INTO staff_sessions VALUES (?, datetime('now', ?))", (fingerprint, f"+{hours} hours"))

    def session_is_open(self, fingerprint) -> bool:
        with self._connect() as con:
            return con.execute("SELECT 1 FROM staff_sessions WHERE fingerprint = ? AND expires_at > datetime('now')",
                               (fingerprint,)).fetchone() is not None

    def close_session(self, fingerprint) -> None:
        with self._connect() as con:
            con.execute("DELETE FROM staff_sessions WHERE fingerprint = ?", (fingerprint,))

    def taken_times(self, doctor_id, date) -> set[str]:
        with self._connect() as con:
            return {r["time"] for r in con.execute(
                "SELECT time FROM bookings WHERE doctor_id = ? AND date = ? AND status = 'booked'",
                (doctor_id, date))}

    def flag_for_staff(self, channel, user_id, reason) -> None:
        with self._connect() as con:
            con.execute("INSERT OR IGNORE INTO help_requests (channel, user_id, reason) VALUES (?, ?, ?)",
                        (channel, user_id, reason))

    def open_request(self, channel, user_id) -> dict | None:
        with self._connect() as con:
            row = con.execute("SELECT * FROM help_requests WHERE channel = ? AND user_id = ?"
                              " AND status = 'open'", (channel, user_id)).fetchone()
            return dict(row) if row else None

    def saved_transcript(self, fingerprint) -> str | None:
        with self._connect() as con:
            con.execute("DELETE FROM transcripts WHERE created_at < datetime('now', '-1 day')")
            row = con.execute("SELECT text FROM transcripts WHERE fingerprint = ?", (fingerprint,)).fetchone()
            return row["text"] if row else None

    def save_transcript(self, fingerprint, text) -> None:
        with self._connect() as con:
            con.execute("INSERT OR REPLACE INTO transcripts (fingerprint, text) VALUES (?, ?)", (fingerprint, text))

    def count_reply(self, channel, day, limit) -> bool:
        """Count one more reply. False, and not counted, if the day's limit is already reached."""
        with self._connect() as con:
            return con.execute(
                "INSERT INTO daily_replies SELECT ?, ?, 1 WHERE ? > 0"
                " ON CONFLICT (channel, day) DO UPDATE SET count = count + 1 WHERE count < ?",
                (channel, day, limit, limit)).rowcount == 1

    def first_time_seen(self, channel, message_id) -> bool:
        with self._connect() as con:
            return con.execute("INSERT OR IGNORE INTO handled_messages VALUES (?, ?)",
                               (channel, message_id)).rowcount == 1
