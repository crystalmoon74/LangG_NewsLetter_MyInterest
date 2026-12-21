from datetime import date
from operator import add
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from .models import Candidate, Heading, KINDS, Notes, Prose, QUOTAS, Review, Score, Snapshot, weekend


class State(TypedDict, total=False):
    snapshot: dict
    candidates: dict
    notes: dict
    ranked: dict
    selection_log: list
    pending: list
    tried: list
    approved: dict
    drafts: Annotated[list, add]
    review_log: list
    issue: str
    mode: str
    outcome: str
    reason: str
    title: str
    heading: dict
    markdown: str
    post_url: str
    trace: Annotated[list, add]


def fill_slots(ranked, approved, tried):
    pending = []
    for kind in KINDS:
        have = sum(item["kind"] == kind for item in approved.values())
        remaining = [work for work in ranked[kind] if work not in tried]
        pending += [{"id": work, "attempt": 1, "feedback": []}
                    for work in remaining[:QUOTAS[kind] - have]]
    return pending


def build_graph(model, prompts, *, preferences="", region="", publisher=None):
    def ask(stage, data, schema):
        result = model(stage, prompts.texts[stage], data, schema)
        return result, {"stage": stage, "input": data, "result": result.model_dump(mode="json")}

    def collect(state):
        source = Snapshot.model_validate(state["snapshot"])
        if not all(source.sources.get(name) == "ok" for name in ("KOBIS", "TMDB", "KOPIS")):
            return {"outcome": "held", "reason": "required_source_unavailable"}
        dates = weekend(source.issue)
        candidates, notes, trace = {}, {}, []
        for work in source.candidates:
            if work.kind not in KINDS or work.id in candidates:
                continue
            sessions = [
                entry for entry in work.sessions
                if entry.day in dates
                and (entry.region in {"서울", "서울특별시"} if work.kind == "musical" else not region or entry.region == region)
            ]
            work = work.model_copy(update={"sessions": sessions})
            candidates[work.id] = work.model_dump(mode="json")
            if not sessions or not work.evidence:
                continue
            data = {"id": work.id, "title": work.title,
                    "evidence": [item.model_dump(mode="json") for item in work.evidence]}
            result, record = ask("collect", data, Notes)
            valid = {item.id for item in work.evidence}
            notes[work.id] = result.details if set(result.evidence_ids) <= valid and result.evidence_ids else ""
            trace.append(record)
        return {"candidates": candidates, "notes": notes, "trace": trace}

    def select(state):
        works = [Candidate.model_validate(row) for row in state["candidates"].values()]
        log, trace = [], []
        ranked = {genre: [] for genre in KINDS}
        for genre in KINDS:
            group = []
            for work in (item for item in works if item.kind == genre):
                if not work.sessions or not all((work.synopsis, work.director, work.cast, work.evidence)):
                    log.append({"id": work.id, "kind": genre,
                                "reason": "weekend_unconfirmed" if not work.sessions else "required_fields_missing"})
                    continue
                group.append(work)
            top = max((item.audience or 0 for item in group), default=0)
            scored = []
            for work in group:
                row = work.model_dump(mode="json")
                result, record = ask("select", {"work": row, "notes": state["notes"].get(work.id, ""),
                                               "preferences": preferences}, Score)
                trace.append(record)
                if not set(result.evidence_ids) <= {ref.id for ref in work.evidence}:
                    log.append({"id": work.id, "kind": genre, "reason": "invalid_score_evidence"})
                    continue
                popularity = round(25 * work.audience / top) if top and work.audience is not None else 0
                scored.append({"id": work.id, "kind": genre, **result.model_dump(exclude_none=True),
                               "popularity": popularity, "audience_missing": work.audience is None,
                               "total": result.quality + result.preference + popularity,
                               "revival": bool(work.revival and genre == "movie" and result.quality >= 45)})
            scored.sort(key=lambda row: (-row["total"], -row["quality"], -row["preference"], row["id"]))
            picks, reserve = scored[:QUOTAS[genre]], scored[QUOTAS[genre]:]
            revival = next((row for row in scored if row["revival"]), None)
            if revival and revival not in picks:
                displaced = picks.pop()
                picks.append(revival)
                reserve = [displaced] + [row for row in reserve if row != revival]
                revival["reason"] += " | 재상영 우선 편입"
                displaced["reason"] += " | 재상영 우선 편입으로 예비 순위 이동"
            for rank, row in enumerate(picks + reserve, 1):
                row.update(rank=rank, selected=row in picks)
                log.append(row)
            ranked[genre] = [row["id"] for row in picks + reserve]
        pending = fill_slots(ranked, {}, [])
        return {"ranked": ranked, "selection_log": log, "pending": pending,
                "trace": trace, "outcome": "held" if not pending else "processing",
                "reason": "no_eligible_candidates" if not pending else ""}

    def dispatch(state):
        sends = [
            Send("summarize", {**task, "work": state["candidates"][task["id"]],
                               "score": next(row for row in state["selection_log"] if row["id"] == task["id"])})
            for task in state["pending"]
        ]
        return sends or "finish"

    def summarize(task):
        data = {key: task[key] for key in ("work", "score", "feedback")}
        try:
            result, record = ask("summarize", data, Prose)
        except RuntimeError as error:
            return {"drafts": [{"id": task["id"], "attempt": task["attempt"], "error": str(error)}]}
        return {"drafts": [{"id": task["id"], "attempt": task["attempt"],
                            "prose": result.model_dump()}], "trace": [record]}

    def verify(state):
        drafts = {(item["id"], item["attempt"]): item for item in state["drafts"]}
        approved, log, trace, pending, tried = dict(state["approved"]), list(state["review_log"]), [], [], list(state["tried"])
        for task in state["pending"]:
            work_id, attempt = task["id"], task["attempt"]
            draft = drafts[(work_id, attempt)]
            work = state["candidates"][work_id]
            if work_id not in tried:
                tried.append(work_id)
            prose = draft.get("prose")
            issues = []
            if prose:
                allowed = {entry["id"] for entry in work["evidence"]}
                allowed.update(session["evidence"]["id"] for session in work["sessions"])
                cited = set(prose["synopsis_evidence"] + prose["recommendation_evidence"])
                if not cited <= allowed:
                    issues.append("unknown_evidence_id")
                else:
                    try:
                        result, record = ask("verify", {"work": work, "draft": prose}, Review)
                    except RuntimeError as error:
                        issues.append(str(error))
                    else:
                        trace.append(record)
                        issues.extend(result.issues)
                        if not result.passed and not issues:
                            issues.append("review_rejected")
            else:
                issues.append(draft["error"])
            if not issues:
                approved[work_id] = {**work, "prose": prose}
            elif attempt == 1:
                pending.append({"id": work_id, "attempt": 2, "feedback": issues})
            log.append({"id": work_id, "attempt": attempt, "issues": issues,
                        "decision": "approved" if not issues else "rewrite" if attempt == 1 else "excluded"})
        return {"approved": approved, "review_log": log, "trace": trace,
                "pending": pending, "tried": tried}

    def replace(state):
        ranked = {genre: list(ids) for genre, ids in state["ranked"].items()}
        revival = {row["id"] for row in state["selection_log"] if row.get("revival")}
        if revival and not revival.intersection(state["approved"]):
            ranked["movie"].sort(key=lambda work: work not in revival)
        return {"pending": fill_slots(ranked, state["approved"], state["tried"])}

    def finish(state):
        approved = state["approved"]
        counts = {genre: sum(work["kind"] == genre for work in approved.values()) for genre in KINDS}
        if sum(counts.values()) < 3 or not all(counts.values()):
            return {"outcome": "held", "reason": state.get("reason") or "too_few_verified_cards"}
        data = {"weekend": [day.isoformat() for day in weekend(date.fromisoformat(state["issue"]))],
                "counts": counts}
        heading, record = ask("publish", data, Heading)
        title = f"{plain(heading.title)} · {state['issue']}"
        intro = plain(heading.introduction)
        lines = [f"# {title}", "", intro, "", f"발행호 {state['issue']}"]
        if counts != QUOTAS:
            lines.extend(["", f"확인된 작품만 소개합니다. 영화 {counts['movie']}편, 뮤지컬 {counts['musical']}편."])
        for kind, label, director_label in (("movie", "극장 영화", "감독"), ("musical", "서울 뮤지컬", "연출")):
            lines.extend(["", f"## {label}"])
            for key in (key for key in state["ranked"][kind] if key in approved):
                work = approved[key]
                lines.extend(["", f"### {plain(work['title'])}", "",
                              f"- 작품 내용 — {plain(work['prose']['synopsis'])}",
                              f"- {director_label} — {plain(work['director'])}",
                              f"- 출연 — {', '.join(map(plain, work['cast']))}",
                              f"- 추천 사유 — {plain(work['prose']['recommendation'])}"])
                if work["revival"]:
                    lines.append(f"- 재상영 근거 — {plain(work['revival']['text'])} {link(work['revival']['url'])}")
                for session in sorted(work["sessions"], key=lambda row: (row["day"], row["time"], row["venue"])):
                    lines.append(f"- {session['day']} {session['time'][:5]} {plain(session['venue'])} {link(session['evidence']['url'], '일정')}")
                sources = dict.fromkeys(evidence["url"] for evidence in work["evidence"])
                lines.append("- 출처 — " + ", ".join(link(url) for url in sources))
        if any("themoviedb.org" in row["url"] for work in approved.values() for row in work["evidence"]):
            lines.extend(["", "[TMDB](https://www.themoviedb.org/) 데이터를 사용하며 TMDB의 보증 또는 인증을 받은 서비스가 아닙니다."])
        return {"title": title, "heading": heading.model_dump(),
                "markdown": "\n".join(lines) + "\n", "trace": [record],
                "outcome": "ready"}

    def publish(state):
        if publisher is None:
            return {"outcome": "held", "reason": "velog_not_configured"}
        status, detail = publisher(state["issue"], state["title"], state["markdown"])
        if status in {"published", "already_published"}:
            return {"outcome": status, "post_url": detail}
        return {"outcome": status, "reason": detail}

    graph = StateGraph(State)
    for name, node in (("collect", collect), ("select", select), ("summarize", summarize),
                       ("verify", verify), ("replace", replace), ("finish", finish), ("publish", publish)):
        graph.add_node(name, node)
    graph.add_edge(START, "collect")
    graph.add_conditional_edges("collect", lambda state: END if state.get("outcome") == "held" else "select",
                                [END, "select"])
    graph.add_conditional_edges("select", dispatch, ["summarize", "finish"])
    graph.add_edge("summarize", "verify")
    graph.add_conditional_edges("verify", lambda state: dispatch(state) if state["pending"] else "replace",
                                ["summarize", "replace"])
    graph.add_conditional_edges("replace", dispatch, ["summarize", "finish"])
    graph.add_conditional_edges("finish", lambda state: "publish" if state["mode"] == "publish" and state["outcome"] == "ready" else END,
                                ["publish", END])
    graph.add_edge("publish", END)
    return graph.compile()


def plain(value):
    text = " ".join(value.split())
    for character in "\\`*_{}[]<>()#+!|~":
        text = text.replace(character, "\\" + character)
    return text.replace("://", ":&#47;&#47;")


def link(url, label="근거"):
    safe_url = url.replace("(", "%28").replace(")", "%29")
    return f"[{label}]({safe_url})"


def run(snapshot, model, prompts, *, mode="preview", preferences="", region="", publisher=None):
    graph = build_graph(model, prompts, preferences=preferences, region=region, publisher=publisher)
    return graph.invoke({"snapshot": snapshot.model_dump(mode="json"), "issue": snapshot.issue.isoformat(),
                         "outcome": "", "mode": mode, "approved": {}, "drafts": [],
                         "review_log": [], "tried": [], "trace": []},
                        {"recursion_limit": 20 + 6 * len(snapshot.candidates)})
