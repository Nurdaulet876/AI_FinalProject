"""Оценка сравнения версий по data/compare: найденные изменения, изменения рисков, цитаты.

    python eval/run_compare.py

Отдельно от run_eval.py, чтобы не перезаписывать latest.* и не тратить квоту на весь набор.
Изменения пунктов находятся без модели; риски и объяснения зависят от неё.
"""

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

from app.analyze import AnalysisError  # noqa: E402
from app.compare import compare_texts  # noqa: E402
from app.extract import extract_text  # noqa: E402
from app.llm import LLM, LLMError, get_llm  # noqa: E402
from app.schemas import Comparison  # noqa: E402
from eval import metrics  # noqa: E402

DATA = ROOT / "data" / "compare"
RESULTS = ROOT / "eval" / "results"

_LABELS = {
    "change_precision": "Изменения пунктов · precision",
    "change_recall": "Изменения пунктов · recall",
    "risk_precision": "Изменения рисков · precision",
    "risk_recall": "Изменения рисков · recall",
    "grounding": "Объяснения с подтверждёнными цитатами",
}


def load_gold() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((DATA / "gold").glob("*.json"))]


def _key(item) -> tuple:
    return item["kind"], item["old_clause_id"], item["new_clause_id"]


def score(gold: dict, comparison: Comparison) -> dict:
    """Числитель и знаменатель каждой метрики и список расхождений с эталоном."""
    result = comparison.model_dump()
    expected = {_key(c) for c in gold["changes"]}
    found = {_key(c) for c in result["changes"]}

    predicted = [
        (_key(change), set((change["new"] or change["old"])["categories"])) for change in result["risk_changes"]
    ]
    left = list(predicted)
    missed = []
    for item in gold["risk_changes"]:
        hit = next((p for p in left if p[0] == _key(item) and item["category"] in p[1]), None)
        if hit:
            left.remove(hit)
        else:
            missed.append(("пропущен риск", *_key(item), item["category"]))
    matched = len(predicted) - len(left)

    return {
        "change_precision": (len(found & expected), len(found)),
        "change_recall": (len(found & expected), len(expected)),
        "risk_precision": (matched, len(predicted)),
        "risk_recall": (matched, len(gold["risk_changes"])),
        "grounding": (sum(c["verified"] for c in result["changes"]), len(result["changes"])),
        "errors": [
            *[("пропущено изменение", *key) for key in sorted(expected - found, key=str)],
            *[("лишнее изменение", *key) for key in sorted(found - expected, key=str)],
            *missed,
            *[("лишний риск", *key, ", ".join(sorted(categories))) for key, categories in left],
        ],
    }


def evaluate(llm: LLM, results: Path = RESULTS) -> dict:
    scores = {}
    for gold in load_gold():
        name = gold["name"]
        print(f"пара {name}", flush=True)
        old, new = (extract_text(DATA / f"{name}_{version}.txt") for version in ("v1", "v2"))
        comparison, _ = compare_texts(old, new, llm)  # таблица соответствий не пишется
        scores[name] = score(gold, comparison)

    totals = {}
    for key in _LABELS:
        num, den = (sum(s[key][i] for s in scores.values()) for i in (0, 1))
        totals[key] = {"value": metrics.ratio(num, den), "num": num, "den": den}
    report = {
        "meta": {
            "provider": llm.name,
            "model": llm.model,
            "pairs": len(scores),
            "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
        "metrics": totals,
        "errors": {name: s["errors"] for name, s in scores.items() if s["errors"]},
    }
    results.mkdir(parents=True, exist_ok=True)
    name = "compare-fake" if llm.name == "fake" else "compare"
    (results / f"{name}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (results / f"{name}.md").write_text(markdown(report), encoding="utf-8")
    return report


def markdown(report: dict) -> str:
    meta = report["meta"]
    lines = ["# Оценка сравнения версий", ""]
    if meta["provider"] == "fake":
        lines += ["> ⚠ Прогон на `FakeLLM`: цифры по рискам и цитатам не имеют смысла.", ""]
    lines += [
        f"Провайдер `{meta['provider']}`, модель `{meta['model']}`; пар {meta['pairs']}; {meta['date']}.",
        "",
        "| Метрика | Значение |",
        "|---|---|",
    ]
    for key, cell in report["metrics"].items():
        value = "—" if cell["value"] is None else f"{cell['value']:.0%}"
        lines.append(f"| {_LABELS[key]} | {value} ({cell['num']}/{cell['den']}) |")
    if report["errors"]:
        lines += ["", "## Расхождения с эталоном", ""]
        for pair, errors in report["errors"].items():
            for kind, change, old, new, *category in errors:
                where = f"{change}, п. {old or '—'} → {new or '—'}"
                lines.append(f"- {pair}: {kind} — {where} {' '.join(category)}".rstrip())
    return "\n".join(lines) + "\n"


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    os.environ.setdefault("LLM_CACHE_DIR", str(ROOT / ".cache" / "llm"))
    try:
        llm = get_llm()
        print(f"провайдер: {llm.name} ({llm.model})", flush=True)
        report = evaluate(llm)
    except (LLMError, AnalysisError) as error:
        print(f"Прогон прерван, отчёт не записан: {error}", file=sys.stderr)
        return 1
    print("\n" + markdown(report))
    return 0


if __name__ == "__main__":
    load_dotenv(ROOT / ".env", encoding="utf-8-sig")
    sys.exit(main())
