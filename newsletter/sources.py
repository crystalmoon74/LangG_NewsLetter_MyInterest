import os
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, time as clock_time, timedelta
from zoneinfo import ZoneInfo

import httpx

from .models import Candidate, Evidence, Screening, Snapshot, weekend
from .official_schedules import OfficialSchedules


class SourceError(RuntimeError):
    pass


class SourceConnectionError(SourceError):
    pass


def normalized(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def names(text):
    return [name.strip() for name in re.split(r"[,，]", text) if name.strip()]


def sample_evidence(work_id, url, fields):
    return [
        Evidence(id=f"{work_id}:{field}", url=url, field=field, text=str(value))
        for field, value in fields.items()
        if value
    ]


class Sources:
    def __init__(self, client):
        self.client = client
        self.raw = []
        self.kobis_host = "www.kobis.or.kr"

    def get(self, source, url, params, *, bearer=None, xml_root=None):
        headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
        for attempt in range(3):
            try:
                response = self.client.get(url, params=params, headers=headers)
                response.raise_for_status()
                body = response.text if xml_root else response.json()
                parsed = ET.fromstring(body) if xml_root else body
            except httpx.HTTPStatusError as error:
                if error.response.status_code not in (429, 500, 502, 503, 504):
                    raise SourceError(f"{source}: HTTP {error.response.status_code}") from None
                status = f"HTTP {error.response.status_code}"
            except httpx.RequestError as error:
                status = type(error).__name__
            except (ValueError, ET.ParseError):
                raise SourceError(f"{source}: invalid response") from None
            else:
                if (xml_root and parsed.tag != xml_root) or (
                    not xml_root and (not isinstance(parsed, dict) or parsed.get("faultInfo") or parsed.get("success") is False)
                ):
                    raise SourceError(f"{source}: API rejected the request")
                self.raw.append({
                    "source": source,
                    "url": url,
                    "params": {key: value for key, value in params.items() if key not in {"key", "service", "api_key"}},
                    "body": body,
                })
                return parsed
            if attempt < 2:
                time.sleep(attempt + 1)
        error_type = SourceConnectionError if status in {"ConnectError", "ConnectTimeout"} else SourceError
        raise error_type(f"{source}: {status}")

    def kobis(self, endpoint, **params):
        request = {"key": os.environ["KOBIS_API_KEY"], **params}
        path = f"/kobisopenapi/webservice/rest/{endpoint}.json"
        try:
            return self.get("KOBIS", f"https://{self.kobis_host}{path}", request)
        except SourceConnectionError:
            if self.kobis_host != "www.kobis.or.kr":
                raise
            result = self.get("KOBIS", f"https://kobis.or.kr{path}", request)
            self.kobis_host = "kobis.or.kr"
            return result

    def tmdb(self, endpoint, **params):
        credential = re.sub(r"^Bearer\s+", "", os.environ["TMDB_READ_TOKEN"].strip(), flags=re.I)
        url = f"https://api.themoviedb.org/3/{endpoint}"
        if re.fullmatch(r"[0-9a-fA-F]{32}", credential):
            return self.get("TMDB", url, {**params, "api_key": credential})
        return self.get("TMDB", url, params, bearer=credential)

    def kopis(self, endpoint, **params):
        return self.get("KOPIS", f"https://kopis.or.kr/openApi/restful/{endpoint}",
                        {"service": os.environ["KOPIS_API_KEY"], **params},
                        xml_root="boxofs" if endpoint == "boxoffice" else "dbs")

    def films(self, issue, supplement, schedules=None):
        counts = {}
        last_complete_day = min(issue, datetime.now(ZoneInfo("Asia/Seoul")).date())
        for offset in range(1, 8):
            day = last_complete_day - timedelta(days=offset)
            rows = self.kobis("boxoffice/searchDailyBoxOfficeList", targetDt=day.strftime("%Y%m%d"))
            for row in rows["boxOfficeResult"]["dailyBoxOfficeList"]:
                code = row["movieCd"]
                counts[code] = counts.get(code, 0) + int(row["audiCnt"])
        for work_id in supplement:
            if work_id.startswith("kobis:"):
                counts.setdefault(work_id.split(":", 1)[1], None)
        schedules = schedules or {}
        for work_id in schedules:
            counts.setdefault(work_id.split(":", 1)[1], None)

        for code, viewers in counts.items():
            item = self.kobis("movie/searchMovieInfo", movieCd=code)["movieInfoResult"]["movieInfo"]
            title = item["movieNm"]
            director = ", ".join(p["peopleNm"] for p in item.get("directors", []))
            cast = [p["peopleNm"] for p in item.get("actors", [])[:8]]
            work_id = f"kobis:{code}"
            kobis_url = "https://www.kobis.or.kr/kobis/business/mast/mvie/searchMovieList.do"
            evidence = sample_evidence(work_id, kobis_url, {"movieNm": title, "directors": director, "actors": cast, "audiCnt": viewers})
            synopsis = ""
            poster_path = None
            year = item.get("prdtYear", "")
            english = item.get("movieNmEn", "")
            override = supplement.get(work_id, {}).get("tmdb_id")
            tmdb_id = override
            allow_year_mismatch = False
            if not tmdb_id:
                results = self.tmdb("search/movie", query=title.strip(), language="ko-KR").get("results", [])
                matches = []
                exact = []
                wanted = {normalized(title), normalized(english)} - {""}
                for hit in results:
                    hit_year = (hit.get("release_date") or "")[:4]
                    titles = {normalized(hit.get(key) or "") for key in ("title", "original_title")}
                    if titles & wanted:
                        exact.append(hit["id"])
                        if year and hit_year == year:
                            matches.append(hit["id"])
                if not exact and english and normalized(english) != normalized(title):
                    results = self.tmdb("search/movie", query=english, language="ko-KR").get("results", [])
                    exact = [hit["id"] for hit in results if wanted.intersection(
                        normalized(hit.get(key) or "") for key in ("title", "original_title"))]
                    matches = [hit["id"] for hit in results if hit["id"] in exact
                               and year and (hit.get("release_date") or "")[:4] == year]
                if len(matches) == 1:
                    tmdb_id = matches[0]
                elif not matches and len(exact) == 1:
                    tmdb_id = exact[0]
                    allow_year_mismatch = True
            if tmdb_id:
                tmdb = self.tmdb(f"movie/{int(tmdb_id)}", language="ko-KR", append_to_response="credits")
                credits = tmdb.get("credits", {})
                tmdb_directors = [p["name"] for p in credits.get("crew", []) if p.get("job") == "Director"]
                known_directors = {normalized(p.get(key) or "") for p in item.get("directors", [])
                                   for key in ("peopleNmEn", "peopleNm")} - {""}
                found_directors = {normalized(p.get(key) or "") for p in credits.get("crew", [])
                                   if p.get("job") == "Director" for key in ("name", "original_name")} - {""}
                if override or known_directors & found_directors or (not known_directors and not allow_year_mismatch):
                    synopsis = tmdb.get("overview") or ""
                    if not synopsis:
                        synopsis = self.tmdb(f"movie/{int(tmdb_id)}", language="en-US").get("overview") or ""
                    poster_path = tmdb.get("poster_path")
                    director = director or ", ".join(tmdb_directors)
                    cast = cast or [p["name"] for p in credits.get("cast", [])[:8]]
                    evidence.extend(sample_evidence(work_id, f"https://www.themoviedb.org/movie/{tmdb_id}", {
                        "overview": synopsis, "crew": tmdb_directors, "cast": cast,
                        "vote_average": tmdb.get("vote_average"), "vote_count": tmdb.get("vote_count"),
                    }))
            yield Candidate(id=work_id, kind="movie", title=title, synopsis=synopsis,
                            director=director, cast=cast, audience=viewers, evidence=evidence,
                            poster_path=poster_path, sessions=schedules.get(work_id, []))

    def musicals(self, issue, official=None):
        start, end = weekend(issue)
        f = lambda day: day.strftime("%Y%m%d")
        filters = {"shcate": "GGGA", "signgucode": "11"}
        sales_end = min(issue, datetime.now(ZoneInfo("Asia/Seoul")).date())
        sales = self.kopis("boxoffice", stdate=f(sales_end - timedelta(days=7)),
                           eddate=f(sales_end - timedelta(days=1)), catecode="GGGA", area="11")
        audience = {}
        for row in sales.findall("boxof"):
            rank = row.findtext("rnum", "")
            code = row.findtext("mt20id", "")
            if code and rank.isdigit() and int(rank) > 0:
                audience[code] = round(10000 / int(rank))
        seen = set()
        for page in range(1, 21):
            rows = self.kopis("pblprfr", stdate=f(start), eddate=f(end), cpage=page, rows=100, **filters)
            for row in rows.findall("db"):
                code = row.findtext("mt20id")
                if not code or code in seen:
                    continue
                seen.add(code)
                item = self.kopis(f"pblprfr/{code}").find("db")
                if item is None:
                    continue
                if item.findtext("prfstate", "").strip() in {"공연취소", "취소", "공연중지"}:
                    continue
                work_id = f"kopis:{code}"
                url = f"https://www.kopis.or.kr/por/db/pblprfr/pblprfrView.do?menuId=MNU_00020&mt20Id={code}"
                title = item.findtext("prfnm", "").strip()
                synopsis = item.findtext("sty", "").strip()
                crew = item.findtext("prfcrew", "").strip()
                cast = item.findtext("prfcast", "").strip()
                director = re.search(r"(?:^|[,;/\n])\s*(?:연출|감독)\s*[:：]?\s*([^,;/\n]+)", crew)
                schedule = item.findtext("dtguidance", "").strip()
                evidence = sample_evidence(work_id, url, {
                    "prfnm": title, "sty": synopsis, "prfcrew": crew, "prfcast": cast,
                    "dtguidance": schedule,
                    "boxoffice_rank_proxy": (
                        f"예매상황판 역순위 지표 {audience[code]} (10000 / 순위, 예매수 아님)"
                        if code in audience else None
                    ),
                })
                venue = item.findtext("fcltynm", "").strip()
                sessions = dated_performances(start, end, venue, evidence)
                source = official.musical(code, (start, end), venue, schedule) if official and venue else {}
                sessions = source.get("sessions", sessions)
                evidence.extend(source.get("evidence", []))
                yield Candidate(id=work_id, kind="musical", title=title, synopsis=source.get("synopsis", synopsis),
                                director=source.get("director", director.group(1).strip() if director else ""),
                                cast=names(cast), audience=audience.get(code), evidence=evidence,
                                sessions=sessions)
            if len(rows.findall("db")) < 100:
                return
        raise SourceError("KOPIS: pagination limit exceeded")


def dated_performances(start, end, venue, evidence):
    guidance = next((entry for entry in evidence if entry.field == "dtguidance"), None)
    if not guidance or not venue or re.search(r"휴연|변경|제외|취소|미정", guidance.text):
        return []
    sessions = []
    for day in (start, end):
        month, number = day.month, day.day
        # Accept dates named explicitly. A recurring weekday pattern can have holiday exceptions.
        pattern = rf"(?<![\d./-])(?:(?P<year>\d{{4}})[./-])?0?{month}[./-]0?{number}(?!\d)\s*(?:\([토일]\))?\s*[:：]?\s*((?:[01]\d|2[0-3]):[0-5]\d)"
        for match in re.finditer(pattern, guidance.text):
            if match["year"] and int(match["year"]) != day.year:
                continue
            sessions.append(Screening(day=day, time=clock_time.fromisoformat(match[2]),
                                      venue=venue, region="서울특별시", evidence=guidance))
    return sessions


def collect_snapshot(issue, supplement):
    required = ("KOBIS_API_KEY", "TMDB_READ_TOKEN", "KOPIS_API_KEY")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise SourceError("환경 변수 필요: " + ", ".join(missing))
    source_status = dict.fromkeys(("KOBIS", "TMDB", "KOPIS"), "ok")
    with httpx.Client(timeout=15) as client:
        adapter = Sources(client)
        official = OfficialSchedules(client, adapter.raw)
        films = list(adapter.films(issue, supplement, official.films(weekend(issue))))
        shows = list(adapter.musicals(issue, official))
        for source in ("KOBIS", "TMDB", "KOPIS"):
            if not any(entry["source"] == source for entry in adapter.raw):
                source_status[source] = "no_response"
        for item in films + shows:
            fields = supplement.get(item.id, {})
            if "sessions" in fields:
                item.sessions = [Screening.model_validate(row) for row in fields["sessions"]]
            item.evidence.extend(Evidence.model_validate(row) for row in fields.get("evidence", []))
            if fields.get("revival"):
                item.revival = Evidence.model_validate(fields["revival"])
                item.evidence.append(item.revival)
            for name in ("synopsis", "director", "cast"):
                if name in fields:
                    setattr(item, name, fields[name])
        return Snapshot(issue=issue, collected_at=datetime.now(ZoneInfo("Asia/Seoul")).isoformat(),
                        sources=source_status, candidates=films + shows, raw=adapter.raw)
