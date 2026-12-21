from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import httpx

from newsletter.__main__ import compare
from newsletter.discord import image_names, webhook_payload
from newsletter.graph import run
from newsletter.models import Candidate, Evidence, Heading, Notes, Prose, Review, Score, Snapshot
from newsletter.official_schedules import OfficialSchedules, parse_kobis_schedule, weekday_times
from newsletter.prompts import PromptSet, STAGES
from newsletter.sources import Sources, dated_performances
from newsletter.velog import Velog


ISSUE = date(2026, 12, 21)


def snapshot():
    works = []
    for kind, count in (("movie", 5), ("musical", 3)):
        for rank in range(count):
            work_id = f"{kind}-{rank}"
            ref = Evidence(id=work_id, url="https://example.org/work", field="synopsis",
                           text="가상의 가족 이야기")
            works.append(Candidate(
                id=work_id, title=work_id, kind=kind, synopsis=ref.text, director="감독",
                cast=["배우"], audience=100 - rank * 20,
                evidence=[ref],
                sessions=[{"day": "2026-12-26", "time": "15:00", "venue": "시험 극장",
                           "region": "서울특별시", "evidence": ref}],
                revival=ref if work_id == "movie-3" else None,
            ))
    return Snapshot(issue=ISSUE, collected_at="2026-12-21T10:00:00+09:00",
                    sources=dict.fromkeys(("KOBIS", "TMDB", "KOPIS"), "ok"), candidates=works)


class Model:
    model = "test-double"
    reject = False

    def __call__(self, stage, prompt, data, schema):
        work = data.get("work", data)
        work_id = work.get("id", "")
        choice = "변경된" if prompt == "variant" else "기본"
        if stage == "collect":
            return Notes(details=choice, evidence_ids=[work_id])
        if stage == "select":
            quality = 58 if choice == "변경된" and work_id.endswith("-4") else 50
            return Score(quality=quality, preference=7, reason=choice, evidence_ids=[work_id])
        if stage == "summarize":
            return Prose(synopsis=choice, recommendation="가족 이야기를 보고 싶은 독자에게 추천합니다.",
                         synopsis_evidence=[work_id], recommendation_evidence=[work_id])
        if stage == "verify":
            if self.reject and work_id == "movie-0":
                return Review(passed=False, issues=["원문에 없는 날짜"])
            return Review(passed=True, issues=[choice] if choice == "변경된" else [])
        return Heading(title=f"{choice} 주말", introduction="이번 주말의 추천작입니다.")


class NewsletterTests(unittest.TestCase):
    def test_official_cinema_rows_require_a_start_time_and_requested_date(self):
        day = date(2027, 1, 2)
        rows = [
            {"movieCd": "20250808", "movieNm": "영화", "scrnNm": "1관", "showTm": "1430"},
            {"movieCd": "20250808", "movieNm": "영화", "scrnNm": "1관", "showTm": "2400"},
            {"movieCd": "20250808", "movieNm": "영화", "scrnNm": "2관", "showTm": "1800", "showDt": "20270103"},
        ]
        session, = parse_kobis_schedule(rows, day, "영화관")["kobis:20250808"]
        self.assertEqual((day, "14:30", "영화관 1관"), (session.day, session.time.strftime("%H:%M"), session.venue))
        rows[0]["showTm"] = "1430, 1850, 2505"
        sunday = date(2027, 1, 3)
        sessions = parse_kobis_schedule(rows[:1], day, "영화관", (day, sunday))["kobis:20250808"]
        self.assertEqual([(day, "14:30"), (day, "18:50"), (sunday, "01:05")],
                         [(s.day, s.time.strftime("%H:%M")) for s in sessions])

    def test_open_ticket_window_and_kopis_guidance_must_agree(self):
        content = """<p>1차 티켓오픈 공연 기간 : 2026년 12월 3일 ~ 2027년 1월 10일</p>
            <p>공연 시간: 토, 일, 공휴일 14시, 19시ㅣ일 14시</p>
            <p>1/3 공연 취소</p><p>[연출] 김동연 [음악감독] 김문정</p>"""
        def respond(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            return httpx.Response(200, text=content)
        saturday, sunday = date(2027,1,2), date(2027,1,3)
        self.assertEqual({"14:00"}, {item.strftime("%H:%M") for item in
                         weekday_times("토, 일, 공휴일 14시, 19시ㅣ일 14시", sunday)})
        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            source = OfficialSchedules(client, [])
            result = source.musical("PF302677", (saturday, sunday), "GS아트센터",
                                    "토요일(14:00,19:00), 일요일(14:00)")
            self.assertEqual([(saturday, "14:00"), (saturday, "19:00")],
                             [(r.day, r.time.strftime("%H:%M")) for r in result["sessions"]])
            later = source.musical("PF302677", (date(2027,1,16), date(2027,1,17)), "GS아트센터",
                                   "토요일(14:00,19:00), 일요일(14:00)")
            self.assertEqual([], later["sessions"])

    def test_discord_embedded_images_are_delivery_evidence(self):
        message = {"attachments": [{"filename": "card-1.png"}], "embeds": [
            {"image": {"url": "https://cdn.discordapp.com/attachments/123/456/card-2.png?ex=example"}},
            {"image": {"url": "attachment://card-3.png"}},
        ]}
        self.assertEqual({"card-1.png", "card-2.png", "card-3.png"}, image_names(message))

    def test_quality_breakdown_overrides_inconsistent_reported_total(self):
        score = Score(quality=45, preference=7, reason="근거", evidence_ids=["a"], quality_breakdown={
            "theme_and_structure": 20, "direction_performance_music": 12, "originality": 5,
        })
        self.assertEqual(37, score.quality)

    def test_revival_and_preview(self):
        publisher = Mock()
        state = run(snapshot(), Model(), PromptSet(), publisher=publisher)
        self.assertEqual("ready", state["outcome"])
        self.assertEqual({"movie-0", "movie-1", "movie-3", "musical-0", "musical-1"},
                         set(state["approved"]))
        self.assertIn("재상영 근거", state["markdown"])
        publisher.assert_not_called()

    def test_one_retry_followed_by_replacement(self):
        model = Model()
        model.reject = True
        state = run(snapshot(), model, PromptSet())
        reviews = [row for row in state["review_log"] if row["id"] == "movie-0"]
        self.assertEqual(["rewrite", "excluded"], [row["decision"] for row in reviews])
        self.assertIn("movie-2", state["approved"])
        self.assertNotIn("movie-0", state["approved"])

    def test_review_accepts_a_citation_to_the_works_official_session(self):
        data = snapshot()
        work = data.candidates[0]
        work.sessions[0].evidence = Evidence(id="movie-0:session", url="https://example.org/schedule",
                                             field="공식 회차", text="12월 26일 15:00")

        class ModelWithSessionCitation(Model):
            def __call__(self, stage, prompt, data, schema):
                result = super().__call__(stage, prompt, data, schema)
                if stage == "summarize" and data["work"]["id"] == "movie-0":
                    result.recommendation_evidence.append("movie-0:session")
                return result

        state = run(data, ModelWithSessionCitation(), PromptSet())
        review = next(row for row in state["review_log"] if row["id"] == "movie-0")
        self.assertEqual("approved", review["decision"])
        self.assertIn("movie-0", state["approved"])

    def test_does_not_publish_when_movie_schedule_missing(self):
        data = snapshot()
        for work in data.candidates:
            if work.kind == "movie":
                work.sessions.clear()
        publisher = Mock()
        state = run(data, Model(), PromptSet(), mode="publish", publisher=publisher)
        self.assertEqual("held", state["outcome"])
        publisher.assert_not_called()

    def test_publish_success_is_external_result(self):
        publisher = Mock(return_value=("published", "https://example.org/post"))
        state = run(snapshot(), Model(), PromptSet(), mode="publish", publisher=publisher)
        publisher.assert_called_once()
        self.assertEqual("published", state["outcome"])

    def test_publish_heading_is_based_on_weekend_and_used_in_discord(self):
        state = run(snapshot(), Model(), PromptSet())
        record = next(call for call in state["trace"] if call["stage"] == "publish")
        self.assertEqual(["2026-12-26", "2026-12-27"], record["input"]["weekend"])
        issue = {"title": "12월 26~27일", "movies": 3, "musicals": 2,
                 "cards": [{"file": "card-1.png", "title": "작품"}], "heading": state["heading"]}
        content = webhook_payload(issue, "https://example.org/edition/")["content"]
        self.assertIn(state["heading"]["title"], content)
        self.assertIn(state["heading"]["introduction"], content)

    def test_compare_every_stage(self):
        for stage in STAGES:
            with self.subTest(stage=stage), TemporaryDirectory() as directory:
                out = Path(directory)
                variant = out / "variant.md"
                variant.write_text("variant", encoding="utf-8")
                changed = PromptSet(stage=stage, replacement=variant)
                baseline = PromptSet()
                result = compare(out, snapshot(), Model(), baseline, changed, stage, "", "")
                self.assertEqual(0, result)
                info = json.loads((out / "comparison.json").read_text(encoding="utf-8"))
                self.assertTrue(any(call["different"] for call in info["same_input_calls"]))
                self.assertEqual(0, info["publish_calls"])
                self.assertEqual(3, len(info["recommendations_before"]["movie"]))
                self.assertEqual(2, len(info["recommendations_before"]["musical"]))
                self.assertEqual({"movie", "musical"}, set(info["recommendation_changes"]))
                self.assertEqual([stage], [name for name in STAGES if baseline.versions[name] != changed.versions[name]])

    def test_kopis_only_accepts_dates_explicitly_confirmed(self):
        url = "https://example.org/detail"
        exact = Evidence(id="1", url=url, field="dtguidance", text="2026.12.26(토) 15:00")
        weekly = exact.model_copy(update={"text": "토요일(15:00)"})
        start, end = date(2026, 12, 26), date(2026, 12, 27)
        self.assertEqual(start, dated_performances(start, end, "공연장", [exact])[0].day)
        self.assertEqual([], dated_performances(start, end, "공연장", [weekly]))

    def test_source_adapters_read_api_shapes_without_recording_keys(self):
        def response(request):
            path = request.url.path
            if path.endswith("searchDailyBoxOfficeList.json"):
                return httpx.Response(200, json={"boxOfficeResult": {
                    "dailyBoxOfficeList": [{"movieCd": "movie1", "audiCnt": "10"}]}})
            if path.endswith("searchMovieInfo.json"):
                return httpx.Response(200, json={"movieInfoResult": {"movieInfo": {
                    "movieNm": "영화", "prdtYear": "2026",
                    "directors": [{"peopleNm": "감독"}], "actors": [{"peopleNm": "배우"}],
                }}})
            if path == "/3/search/movie":
                self.assertEqual("Bearer demo-tmdb", request.headers["authorization"])
                return httpx.Response(200, json={"results": [{"title": "영화", "release_date": "2026-01-01", "id": 42}]})
            if path == "/3/movie/42":
                return httpx.Response(200, json={"overview": "영화 줄거리",
                                                 "credits": {"crew": [{"job": "Director", "name": "감독"}]}})
            if path.endswith("/boxoffice"):
                return httpx.Response(200, text="<boxofs><boxof><mt20id>PF01</mt20id><rnum>2</rnum></boxof></boxofs>")
            if path.endswith("/pblprfr"):
                return httpx.Response(200, text="<dbs><db><mt20id>PF01</mt20id></db></dbs>")
            self.assertTrue(path.endswith("/pblprfr/PF01"))
            return httpx.Response(200, text=(
                "<dbs><db><prfnm>공연</prfnm><fcltynm>공연장</fcltynm>"
                "<prfcrew>연출: 창작자</prfcrew><prfcast>배우</prfcast><sty>공연 줄거리</sty>"
                "<dtguidance>12.26(토) 15:00</dtguidance></db></dbs>"))

        keys = {"KOBIS_API_KEY": "demo-kobis", "TMDB_READ_TOKEN": "demo-tmdb", "KOPIS_API_KEY": "demo-kopis"}
        with patch.dict("os.environ", keys), httpx.Client(transport=httpx.MockTransport(response)) as client:
            adapter = Sources(client)
            movie, = adapter.films(ISSUE, {})
            musical, = adapter.musicals(ISSUE)
        self.assertEqual(("영화 줄거리", 70), (movie.synopsis, movie.audience))
        self.assertEqual(("창작자", 5000), (musical.director, musical.audience))
        self.assertEqual(date(2026, 12, 26), musical.sessions[0].day)
        self.assertFalse(any(key in json.dumps(adapter.raw) for key in keys.values()))

    def test_velog_local_claim_is_retained_between_instances(self):
        with TemporaryDirectory() as directory, patch.dict("os.environ", {"GITHUB_ACTIONS": "false"}):
            self.assertTrue(Velog("editor", {}, {}, directory).claim(ISSUE.isoformat()))
            self.assertFalse(Velog("editor", {}, {}, directory).claim(ISSUE.isoformat()))

    def test_tmdb_v3_key_stays_out_of_snapshot(self):
        key = "1" * 32

        def response(request):
            self.assertEqual(key, request.url.params["api_key"])
            self.assertNotIn("Authorization", request.headers)
            return httpx.Response(200, json={"results": []})

        with patch.dict("os.environ", {"TMDB_READ_TOKEN": key}), httpx.Client(transport=httpx.MockTransport(response)) as client:
            adapter = Sources(client)
            adapter.tmdb("search/movie", query="Gloria!")
        self.assertNotIn(key, json.dumps(adapter.raw))
