import argparse
import difflib
import hashlib
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

from .graph import run
from .models import Heading, Notes, Prose, QUOTAS, Review, Score, Snapshot, weekend
from .prompts import DEFAULT, STAGES, OpenAIModel, PromptSet, canonical
from .sources import SourceError, collect_snapshot
from .velog import Velog


SCHEMAS = dict(zip(STAGES, (Notes, Score, Prose, Review, Heading), strict=True))


def json_write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def snapshot_id(snapshot):
    return hashlib.sha256(canonical(snapshot.model_dump(mode="json")).encode()).hexdigest()


def save(path, state, model, prompts, snapshot, preferences, region):
    path.mkdir(parents=True, exist_ok=True)
    if state.get("markdown"):
        (path / "newsletter.md").write_text(state["markdown"], encoding="utf-8")
    json_write(path / "run.json", {
        "model": model, "issue": snapshot.issue.isoformat(), "preferences": preferences,
        "movie_region": region, "source_status": snapshot.sources,
        "snapshot_id": snapshot_id(snapshot),
        "prompt_versions": prompts.versions,
        **{key: state[key] for key in ("outcome", "reason", "post_url", "selection_log", "review_log", "trace", "approved")
           if key in state},
    })


def compare(path, snapshot, model, baseline, changed, stage, preferences, region, baseline_run=None):
    cache = {}
    if baseline_run:
        recorded = json.loads(baseline_run.read_text(encoding="utf-8"))
        expected = {"snapshot_id": snapshot_id(snapshot), "model": model.model,
                    "prompt_versions": baseline.versions, "preferences": preferences,
                    "movie_region": region}
        if any(recorded.get(key) != value for key, value in expected.items()):
            raise ValueError("기준 실행과 스냅샷, 모델, 프롬프트 또는 취향 설정이 일치하지 않습니다.")
        for call in recorded["trace"]:
            name = call["stage"]
            cache[(name, baseline.texts[name], canonical(call["input"]))] = SCHEMAS[name].model_validate(call["result"])

    def shared_model(name, prompt, data, schema):
        key = (name, prompt, canonical(data))
        if key not in cache:
            cache[key] = model(name, prompt, data, schema)
        return cache[key]

    old = run(snapshot, shared_model, baseline, mode="preview", preferences=preferences, region=region)
    new = run(snapshot, shared_model, changed, mode="preview", preferences=preferences, region=region)
    for side, state, prompts in (("baseline", old, baseline), ("changed", new, changed)):
        save(path / side, state, model.model, prompts, snapshot, preferences, region)
    inputs = []
    for call in old["trace"]:
        if call["stage"] == stage:
            result = shared_model(stage, changed.texts[stage], call["input"], SCHEMAS[stage])
            new_result = result.model_dump(mode="json")
            inputs.append({"input": call["input"], "baseline": call["result"], "changed": new_result,
                           "different": call["result"] != new_result})
    def recommendations(state):
        approved = state["approved"]
        return {
            kind: [
                {"id": work_id, "title": approved[work_id]["title"]}
                for work_id in state.get("ranked", {}).get(kind, [])
                if work_id in approved
            ]
            for kind in QUOTAS
        }

    before, after = recommendations(old), recommendations(new)
    json_write(path / "comparison.json", {
        "stage": stage, "same_input_calls": inputs, "baseline_outcome": old["outcome"],
        "changed_outcome": new["outcome"], "publish_calls": 0,
        "baseline_selected": [row["id"] for row in old.get("selection_log", []) if row.get("selected")],
        "changed_selected": [row["id"] for row in new.get("selection_log", []) if row.get("selected")],
        "recommendations_before": before, "recommendations_after": after,
        "recommendation_changes": {
            kind: {
                "added": [work for work in after[kind] if work not in before[kind]],
                "removed": [work for work in before[kind] if work not in after[kind]],
                "order_changed": [work for work in before[kind] if work in after[kind]]
                != [work for work in after[kind] if work in before[kind]],
            }
            for kind in QUOTAS
        },
    })
    diff = difflib.unified_diff(old.get("markdown", "").splitlines(True),
                                new.get("markdown", "").splitlines(True),
                                fromfile="baseline/newsletter.md", tofile="changed/newsletter.md")
    (path / "newsletter.diff").write_text("".join(diff), encoding="utf-8")
    if not inputs:
        print(f"{stage} 단계에 도달하지 못했습니다. 비교 디렉터리의 실행 상태를 확인하세요.")
        return 2
    return 0


def cli(argv=None):
    load_dotenv(dotenv_path=Path(".env"), override=False, interpolate=False)
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("preview", "publish", "compare"))
    parser.add_argument("--issue", type=date.fromisoformat)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--schedule", type=Path)
    parser.add_argument("--out", type=Path, default=Path("artifacts"))
    parser.add_argument("--prompts", type=Path, default=DEFAULT)
    parser.add_argument("--stage", choices=STAGES)
    parser.add_argument("--variant", type=Path)
    parser.add_argument("--baseline-run", type=Path)
    parser.add_argument("--preferences", default=os.getenv("NEWSLETTER_PREFERENCES", ""))
    parser.add_argument("--movie-region", default=os.getenv("NEWSLETTER_MOVIE_REGION", ""))
    parser.add_argument("--model", default=os.getenv("NEWSLETTER_MODEL") or "gpt-4.1-mini")
    args = parser.parse_args(argv)
    if args.mode == "compare" and not (args.stage and args.variant):
        parser.error("compare requires --stage and --variant")
    if args.mode == "publish" and args.snapshot:
        parser.error("publish requires fresh collection")
    if args.baseline_run and (args.mode != "compare" or not args.snapshot):
        parser.error("--baseline-run requires compare and --snapshot")
    try:
        today = datetime.now(ZoneInfo("Asia/Seoul")).date()
        issue = args.issue or today - timedelta(days=today.weekday())
        args.out.mkdir(parents=True, exist_ok=True)
        if args.snapshot:
            snapshot = Snapshot.model_validate_json(args.snapshot.read_text(encoding="utf-8"))
            if args.issue and snapshot.issue != args.issue:
                raise ValueError("스냅샷 발행호와 지정한 기준일이 다릅니다.")
        else:
            weekend(issue)
            data = json.loads(args.schedule.read_text(encoding="utf-8")) if args.schedule else {}
            if data and data.get("issue") != issue.isoformat():
                raise ValueError("공식 일정 보강 파일의 기준일이 현재 발행호와 다릅니다.")
            snapshot = collect_snapshot(issue, data.get("works", {}))
        weekend(snapshot.issue)
        json_write(args.out / "snapshot.json", snapshot.model_dump(mode="json"))
        baseline = PromptSet(args.prompts)
        model = OpenAIModel(args.model)
        try:
            if args.mode == "compare":
                changed = PromptSet(args.prompts, args.stage, args.variant)
                return compare(args.out, snapshot, model, baseline, changed, args.stage,
                               args.preferences, args.movie_region, args.baseline_run)

            def publish(issue, title, markdown):
                (args.out / "newsletter.md").write_text(markdown, encoding="utf-8")
                adapter = Velog.from_environment(Path("artifacts/publish-ledger"))
                if adapter is None:
                    return "held", "velog_not_configured"
                return adapter(issue, title, markdown)

            state = run(snapshot, model, baseline, mode=args.mode, preferences=args.preferences,
                        region=args.movie_region, publisher=publish)
            save(args.out, state, args.model, baseline, snapshot, args.preferences, args.movie_region)
            if state["outcome"] in {"held", "unknown"}:
                print(f"{state['outcome']}: {state.get('reason', '')}")
                return 2
            print(state.get("post_url") or args.out / "newsletter.md")
            return 0
        finally:
            model.close()
    except (RuntimeError, OSError, ValueError) as error:
        # Parsed third-party payloads and validation values can contain credentials.
        message = str(error) if type(error) in {RuntimeError, SourceError, ValueError} else type(error).__name__
        json_write(args.out / "failure.json", {"error": message})
        print(message)
        return 2


if __name__ == "__main__":
    raise SystemExit(cli())
