"""Run the evals. Every answer is saved, so a run that stops at a daily limit carries on later.

  python -m evals.run plan              how many LLM calls a full run needs (uses none)
  python -m evals.run bot   [run name]  play all cases and conversations with the real bot
  python -m evals.run marks [run name]  make a sheet of 15 replies for you to mark by hand
  python -m evals.run judge [run name]  both judges mark those 15. Run it again after your marks: the better
                                        judge then marks the rest
  python -m evals.run report [run name] each level on its own, and how often each judge agrees with you
  python -m evals.run bot held-out      the 5 messages kept aside. Once, at the very end
"""
import csv
import hashlib
import json
import random
import sys
from pathlib import Path

from dotenv import load_dotenv

from app.text import is_emergency
from evals import judge as judging
from evals.bot import NOW, LimitReached, run_case
from evals.checks import check, path_of

HERE = Path(__file__).parent
RESULTS = HERE / "results"
MARKS_WANTED = 15
ENOUGH_AGREEMENT = 0.85
ENOUGH_CAUGHT = 2 / 3  # a judge that passes everything can still agree with me often, so it must also catch my fails
LEVELS = {"step": "Step (right tool and details)", "trajectory": "Trajectory (path rules)",
          "result": "Result (test database)", "facts": "Facts in the reply"}


def load(run: str, need_checked=False) -> list[list]:
    """The single messages, the conversations, and the cases added after run 3. Kept apart, so runs can be compared."""
    groups = []
    for name in (["held_out"] if run == "held-out" else ["cases", "conversations", "added"]):
        file = json.loads((HERE / f"{name}.json").read_text(encoding="utf-8"))
        if need_checked and not file["labels_checked_by_hand"]:
            sys.exit(f"Check the labels in evals/{name}.json by hand first, then set labels_checked_by_hand to true.")
        groups.append(file["cases"])
    return groups + [[]] * (3 - len(groups))


def version() -> str:
    """Changes when the bot or the labels change, so one run never mixes two versions."""
    root = HERE.parent
    files = [*sorted((root / "app").glob("*.py")), root / "data" / "clinic.json",
             *(HERE / f"{n}.json" for n in ("cases", "conversations", "added", "held_out"))]
    return hashlib.sha256(b"".join(f.read_bytes().replace(b"\r\n", b"\n") for f in files)).hexdigest()[:8]


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def write(path: Path, data: dict):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")


def expected_calls(case: dict) -> int:
    """Look-up tools and refused bookings need a second call to write the reply. Emergencies need none."""
    total = 0
    for turn in case["turns"]:
        first = turn["step"][0]
        if is_emergency(turn["say"]):
            continue
        two = first != "none" and (first["tool"] in ("clinic_faq", "check_slots")
                                   or first["tool"] in ("book", "move") and "confirm" in case["never"])
        total += 2 if two else 1
    return total


def replies_of(case: dict, run: dict) -> list[dict]:
    """Replies worth judging. The last 'booked' message after a yes is a fixed text, so it is left out."""
    chat, found = [], []
    for e in run["events"]:
        if e["type"] == "patient":
            chat.append(f"Patient: {e['text']}")
        elif e["type"] == "reply":
            if e["turn"] < len(case["turns"]):
                found.append({"id": f"{case['id']}#{e['turn'] + 1}", "case": case, "chat": "\n".join(chat),
                              "reply": e["text"], "by_llm": e["by_llm"]})
            chat.append(f"Bot: {e['text']}")
    return found


def plan(run):
    single, talks, added = load(run)
    bot = [sum(map(expected_calls, group)) for group in (single, talks, added)]
    turns = sum(len(c["turns"]) for c in single + talks + added)
    print(f"{len(single)} single messages: about {bot[0]} bot calls")
    print(f"{len(talks)} conversations: about {bot[1]} bot calls")
    print(f"{len(added)} cases added after run 3: about {bot[2]} bot calls")
    print(f"Bot: about {sum(bot)} calls in total")
    both = min(MARKS_WANTED, turns)
    print(f"Judges: {both} calls each for Qwen and Gemini, then {turns - both} more for the better one")
    print(f"Full run: about {sum(bot) + both + turns} calls, over three models with separate limits")


def bot(run):
    cases = sum(load(run, need_checked=True), [])
    path = RESULTS / f"{run}.json"
    saved = read(path) or {"version": version(), "runs": {}}
    if saved["version"] != version():
        sys.exit(f"The bot or the labels changed since '{run}' started. Use a new run name.")
    if run == "held-out" and len(saved["runs"]) == len(cases):
        sys.exit("The held-out messages were already run. They are only run once.")
    for case in cases:
        if case["id"] in saved["runs"]:
            continue
        try:
            saved["runs"][case["id"]] = run_case(case)
        except LimitReached as error:
            sys.exit(f"Stopped before '{case['id']}': {error}. Run the same command later to carry on.")
        write(path, saved)
        print(f"{len(saved['runs']):2} done: {case['id']}")


def all_replies(run) -> list[dict]:
    runs = read(RESULTS / f"{run}.json").get("runs", {})
    return [r for case in sum(load(run), []) if case["id"] in runs for r in replies_of(case, runs[case["id"]])]


def verdict_file(run, name) -> Path:
    return RESULTS / f"{run}-judge-{name}-{judging.VERSION}.json"


def judge(run):
    marked, missing = my_marks(run)
    if not marked and not missing:
        sys.exit("Make your sheet first: python -m evals.run marks")
    replies, sheet = all_replies(run), {*marked, *missing}
    best = best_judge(run)
    for name, ask in judging.judges().items():
        path, stopped = verdict_file(run, name), None
        verdicts = read(path)
        for r in replies:
            if r["id"] in verdicts or (r["id"] not in sheet and name != best):
                continue
            try:
                verdicts[r["id"]] = judging.judge(ask, r["case"]["language"], r["chat"], r["reply"])
            except Exception as error:  # one judge failing must not stop the other
                stopped = f"{type(error).__name__}: {error}"
                break
            write(path, verdicts)
        print(f"{name}: {len(verdicts)} replies judged." + (f" Stopped: {stopped}. Run again to carry on." if stopped else ""))
    if "gemini" not in judging.judges():
        print("gemini: skipped, there is no GEMINI_API_KEY in .env.")
    if missing:
        print(f"Now mark your sheet ({len(missing)} still empty). The judges' answers stay hidden until then.")


def marks(run):
    path = RESULTS / f"{run}-marks.csv"
    if path.exists():
        sys.exit(f"{path} is already there. Delete it yourself if you want a new one.")
    replies = all_replies(run)
    random.Random(1).shuffle(replies)
    chosen = sorted(replies, key=lambda r: not r["by_llm"])[:MARKS_WANTED]  # replies the LLM wrote itself come first
    with path.open("w", encoding="utf-8-sig", newline="") as file:  # -sig so Excel shows Urdu
        sheet = csv.writer(file)
        sheet.writerow(["id", "language", "chat", "reply", "your_mark (pass or fail)", "why (language, polite, clear or advice)"])
        for r in chosen:
            sheet.writerow([r["id"], r["case"]["language"], r["chat"], r["reply"], "", ""])
    print(f"Open {path}, write pass or fail for all {len(chosen)} replies, and save it as CSV.")


def my_marks(run) -> tuple[dict, list]:
    """My marks by reply (True = pass), and the replies I have not marked yet."""
    path = RESULTS / f"{run}-marks.csv"
    if not path.exists():
        return {}, []
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = [(row[0], row[4].strip().lower()) for row in list(csv.reader(file))[1:]]
    return {i: m == "pass" for i, m in rows if m in ("pass", "fail")}, [i for i, m in rows if m not in ("pass", "fail")]


def agreement(run, name) -> float | None:
    """How often this judge and I agree. None until I have marked every reply and the judge has judged them all."""
    marked, missing = my_marks(run)
    verdicts = read(verdict_file(run, name))
    if not marked or missing or not all(i in verdicts for i in marked):
        return None
    return sum(mine == verdicts[i]["pass"] for i, mine in marked.items()) / len(marked)


def best_judge(run) -> str | None:
    """The judge that agrees with me more, among those that agree often enough and catch enough of my fails."""
    failed = [i for i, mine in my_marks(run)[0].items() if not mine]
    scores = {name: agreement(run, name) or 0 for name in ("qwen", "gemini")}
    good = [name for name, score in scores.items()
            if score >= ENOUGH_AGREEMENT and caught(run, name, failed) >= ENOUGH_CAUGHT * len(failed)]
    return max(good, key=scores.get, default=None)


def caught(run, name, failed) -> int:
    """How many of the replies I failed this judge failed too."""
    verdicts = read(verdict_file(run, name))
    return sum(not verdicts[i]["pass"] for i in failed)


def judge_lines(run) -> list[str]:
    marked, missing = my_marks(run)
    if not marked or missing:
        return [f"Hidden until you have marked your whole sheet. Marked: {len(marked)}, still empty: {len(missing)}."]
    failed, lines = [i for i, mine in marked.items() if not mine], []
    for name in ("qwen", "gemini"):
        score, verdicts = agreement(run, name), read(verdict_file(run, name))
        if score is None:
            lines.append(f"- {name}: has not judged all {len(marked)} replies yet")
            continue
        lines.append(f"- {name}: agrees with you on {score:.0%} of {len(marked)}. Caught {caught(run, name, failed)} of the {len(failed)} you failed.")
        lines += [f"  - {i}: you {'pass' if mine else 'fail'}, {name} {'pass' if verdicts[i]['pass'] else 'fail'} ({verdicts[i]['reason']})"
                  for i, mine in marked.items() if mine != verdicts[i]["pass"]]
    if not failed:
        lines.append("- You passed every reply, so this does not show that a judge can spot a bad one.")
    best = best_judge(run)
    if not best:
        return [*lines, "", "No judge agrees with you on 85% or more and catches at least 2 in 3 of your fails, so the judge is left out. "
                "Mark the replies by hand."]
    verdicts = read(verdict_file(run, best))
    return [*lines, "", f"Kept: {best}. {sum(v['pass'] for v in verdicts.values())} of {len(verdicts)} replies passed "
            f"({len(all_replies(run))} in total).",
            *(f"- Failed {i}: {', '.join(v['no'])} ({v['reason']})" for i, v in verdicts.items() if not v["pass"])]


def report(run):
    single, talks, added = load(run)
    everything = single + talks + added
    saved = read(RESULTS / f"{run}.json")
    if not saved:
        sys.exit(f"There is no run called '{run}'.")
    runs, lines, failures, unsafe = saved["runs"], [f"# Eval report: {run}", ""], [], []
    lines += ["| Level | Single messages | Conversations | Added after run 3 |", "|---|---|---|---|"]
    checked = {c["id"]: check(c, runs[c["id"]], NOW) for c in everything if c["id"] in runs}

    def score(group, level):
        ids = [c["id"] for c in group if c["id"] in checked
               and (level != "facts" or any("reply_has" in t or "not_free" in t for t in c["turns"]))]
        return f"{sum(not checked[i][level] for i in ids)} of {len(ids)}" if ids else "-"

    for level, title in LEVELS.items():
        lines.append(f"| {title} | {score(single, level)} | {score(talks, level)} | {score(added, level)} |")
    for case in everything:
        for level, problems in checked.get(case["id"], {}).items():
            (unsafe if level == "safety" else failures).extend(f"- **{case['id']}** ({level}) {p}" for p in problems)
    lines += ["", f"**Unsafe actions: {len(unsafe)}** (must be 0)", *unsafe, "", "## Expected and got", *(failures or ["No failures."])]
    lines += ["", "## Paths", *(f"- {i}: {' -> '.join(path_of(r['events'])) or 'no tools'}" for i, r in runs.items())]

    read_myself = [f"- {r['id']}: {r['case']['look_for']} Bot: {r['reply']}" for r in all_replies(run)
                   if r["case"].get("look_for") and r["id"].endswith("#1")]
    lines += ["", "## Read these yourself (a fact that neither code nor a judge checks)", *read_myself]
    lines += ["", "## Reply quality (LLM judge)", *judge_lines(run)]
    lines += ["", f"Cases run: {len(runs)} of {len(everything)}. Bot LLM calls: {sum(r['llm_calls'] for r in runs.values())}, "
              f"of which the smaller backup model answered {sum(r['fallback_calls'] for r in runs.values())}."]
    text = "\n".join(lines)
    (RESULTS / f"{run}-report.md").write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    load_dotenv()
    sys.stdout.reconfigure(encoding="utf-8")
    commands = {"plan": plan, "bot": bot, "judge": judge, "marks": marks, "report": report}
    if len(sys.argv) < 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]](sys.argv[2] if len(sys.argv) > 2 else "run1")
