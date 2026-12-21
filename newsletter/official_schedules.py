"""Read official dated schedules. Missing or ambiguous rows never become sessions."""
from collections import defaultdict
from datetime import date, time, timedelta
import re
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup
import httpx

from .models import Evidence, Screening


AGENT = "WeekendNewsletter/1.0"
KOBIS_BASE = "https://kobis.or.kr/kobis/business/mast/thea/"
KOBIS_SCHEDULE = KOBIS_BASE + "findTheaterSchedule.do"
CHICAGO = "https://www.lgart.com/product/performance/252983"
DOUBTFIRE = "https://www.ticketlink.co.kr/help/notice/66049"
THEATERS = {
    "001088": "CGV 용산아이파크몰",
    "001224": "롯데시네마 월드타워",
    "001158": "CGV 영등포",
    "001003": "메가박스 코엑스",
    "001083": "씨네큐브 광화문",
    "001148": "아트하우스모모",
    "001193": "인디스페이스",
    "001282": "라이카시네마",
}


class ScheduleError(RuntimeError):
    pass


def official_json(response):
    response.raise_for_status()
    try:
        body = response.json()
    except ValueError:
        raise ScheduleError("공식 일정 응답을 해석할 수 없습니다.") from None
    if not isinstance(body, dict):
        raise ScheduleError("공식 일정 응답 형식이 변경되었습니다.")
    return body


def screening(work_id, day, clock, venue, url, text):
    return Screening(day=day, time=clock, venue=venue, region="서울특별시",
                     evidence=Evidence(id=f"{work_id}:session:{day}:{clock:%H%M}:{venue}",
                                       url=url, field="공식 회차", text=text))


def parse_kobis_schedule(rows, day, theater, allowed_days=None):
    allowed_days = allowed_days or (day,)
    entries = defaultdict(list)
    for row in rows:
        if not isinstance(row, dict):
            continue
        code, stamp = row.get("movieCd", ""), row.get("showTm", "")
        if not re.fullmatch(r"[0-9A-Z]{8}", str(code)):
            continue
        if str(row.get("showDt") or day.strftime("%Y%m%d")) not in {day.strftime("%Y%m%d"), day.isoformat()}:
            continue
        room = str(row.get("scrnNm") or "").strip()
        title = str(row.get("movieNm") or "").strip()
        if not room or not title or re.search(r"취소|휴관", title):
            continue
        venue = f"{theater} {room}"
        for value in map(str.strip, str(stamp).split(",")):
            if not re.fullmatch(r"(?:[01]\d|2[0-9]|3[0-5])[0-5]\d", value):
                continue
            hour, minute = int(value[:2]), int(value[2:])
            actual_day = day + timedelta(days=hour // 24)
            if actual_day not in allowed_days:
                continue
            clock = time(hour % 24, minute)
            entries[f"kobis:{code}"].append(screening(f"kobis:{code}", actual_day, clock, venue, KOBIS_SCHEDULE,
                f"KOBIS 상영스케줄 · {actual_day} {clock:%H:%M} · {venue} · {title} (영화 코드 {code})"))
    return entries


def weekday_times(text, day):
    """Extract only the target weekday. Dates and exceptions are checked by the caller."""
    target = "월화수목금토일"[day.weekday()]
    segments = [segment.strip() for segment in re.split(r"[|ㅣ┃]", text)]
    exact, grouped = set(), set()
    for segment in segments:
        pattern = r"(?<!\d)([01]?\d|2[0-3])(?:\s*[:：]\s*([0-5]\d)|\s*시(?:\s*([0-5]?\d)\s*분)?)"
        matches = list(re.finditer(pattern, segment))
        if not matches:
            continue
        label = segment[:matches[0].start()].replace("요일", "").strip()
        if target not in label:
            continue
        hours = {time(int(match[1]), int(match[2] or match[3] or 0)) for match in matches}
        (exact if label == target else grouped).update(hours)
    return exact or grouped


def kopis_weekend_times(guidance, day):
    day_name = "토요일" if day.weekday() == 5 else "일요일"
    matching = re.findall(r"([^(),]+)\(([^()]*)\)", guidance)
    times = set()
    for label, values in matching:
        if day_name in label or ("토요일" in label and "일요일" in label):
            for match in re.findall(r"\b(?:[01]\d|2[0-3]):[0-5]\d\b", values):
                times.add(time.fromisoformat(match))
    return times


class OfficialSchedules:
    def __init__(self, client, raw):
        self.client = client
        self.raw = raw
        self.policies = {}

    def allowed(self, url):
        target = httpx.URL(url)
        host = f"{target.scheme}://{target.host}"
        if host not in self.policies:
            response = self.client.get(host + "/robots.txt", headers={"User-Agent": AGENT}, follow_redirects=True)
            if response.status_code in (404, 410):
                self.policies[host] = None
            else:
                response.raise_for_status()
                parser = RobotFileParser()
                parser.parse(response.text.splitlines())
                self.policies[host] = parser
        parser = self.policies[host]
        return parser is None or parser.can_fetch(AGENT, str(target))

    def get(self, url):
        if not self.allowed(url):
            raise ScheduleError("공식 사이트가 이 경로의 자동 조회를 허용하지 않습니다.")
        response = self.client.get(url, headers={"User-Agent": AGENT})
        response.raise_for_status()
        return response

    def films(self, days):
        entries = defaultdict(list)
        failures = 0
        try:
            page = self.get(KOBIS_SCHEDULE)
            token = re.search(r'findSchedule\.do\?CSRFToken=([^"\'&]+)', page.text)
            if not token or not self.allowed(KOBIS_BASE + "findSchedule.do"):
                raise ScheduleError("KOBIS 상영스케줄 화면이 변경되었습니다.")
        except (httpx.HTTPError, ScheduleError) as error:
            self.raw.append({"source": "KOBIS 회차", "url": KOBIS_SCHEDULE, "params": {},
                             "body": {"status": type(error).__name__}})
            return {}
        for theater_id, theater in THEATERS.items():
            for day in days:
                payload = {"theaCd": theater_id, "showDt": day.strftime("%Y%m%d")}
                try:
                    result = official_json(self.client.post(KOBIS_BASE + "findSchedule.do",
                        params={"CSRFToken": token[1]}, data=payload,
                        headers={"Referer": KOBIS_SCHEDULE, "X-Requested-With": "XMLHttpRequest",
                                 "User-Agent": AGENT}, timeout=5))
                    rows = result.get("schedule")
                    if rows is None:
                        raise ScheduleError("KOBIS 상영 회차 필드 누락")
                    self.raw.append({"source": "KOBIS 회차", "url": KOBIS_SCHEDULE,
                                     "params": payload, "body": {"schedule": rows}})
                    for work, sessions in parse_kobis_schedule(rows, day, theater, days).items():
                        entries[work].extend(sessions)
                except (httpx.HTTPError, ScheduleError) as error:
                    self.raw.append({"source": "KOBIS 회차", "url": KOBIS_SCHEDULE, "params": payload,
                                     "body": {"status": type(error).__name__}})
                    failures += 1
                    if failures >= 3 and not entries:
                        return dict(entries)
        # Keep up to two distinct theaters per day in the public card.
        selected = {}
        for work, sessions in entries.items():
            by_place = {}
            for session in sorted(sessions, key=lambda row: (row.day, row.time, row.venue)):
                theater = next(name for name in THEATERS.values() if session.venue.startswith(name))
                by_place.setdefault((session.day, theater), session)
            selected[work] = [row for day in days
                              for row in [s for s in by_place.values() if s.day == day][:2]]
        return selected

    def musical(self, code, days, venue, guidance):
        work = f"kopis:{code}"
        try:
            if code == "PF302015":
                return self.chicago(work, days, venue)
            if code == "PF302677":
                return self.doubtfire(work, days, venue, guidance)
        except (httpx.HTTPError, ScheduleError) as error:
            self.raw.append({"source": "공식 공연 회차", "url": CHICAGO if code == "PF302015" else DOUBTFIRE,
                             "params": {"work": work}, "body": {"status": type(error).__name__}})
        return {}

    def chicago(self, work, days, venue):
        sessions = []
        for year, month in sorted({(day.year, day.month) for day in days}):
            url = f"https://www.lgart.com/product/ko/performance/252983/calendar/{year}/{month}"
            calendar = official_json(self.get(url))
            if (calendar.get("Year"), calendar.get("Month")) != (year, month):
                raise ScheduleError("LG아트센터 달력 월 불일치")
            self.raw.append({"source": "LG아트센터 회차", "url": url, "params": {}, "body": calendar})
            for week in calendar.get("Weeks", []):
                for row in week:
                    if not row or not row.get("IsPlayDay"):
                        continue
                    day = next((day for day in days if row.get("Date", "").startswith(day.isoformat())), None)
                    if not day:
                        continue
                    for slot in row.get("Times", []):
                        if not slot.get("IsBookable") or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", slot.get("PlayTime", "")):
                            continue
                        clock = time.fromisoformat(slot["PlayTime"])
                        sessions.append(screening(work, day, clock, venue, CHICAGO,
                            f"LG아트센터 공식 예매 달력 · {day} {clock:%H:%M} · {venue} · 회차 {slot.get('TimeID')}"))
        return {
            "sessions": sessions,
            "director": "김태훈(국내 협력 연출)",
            "synopsis": "1920년대 시카고에서 살인 혐의로 수감된 록시 하트와 벨마 켈리가 대중의 관심을 두고 경쟁한다. 변호사 빌리 플린은 재판과 언론을 쇼처럼 연출한다.",
            "evidence": [
                Evidence(id=f"{work}:story", url="https://www.yna.co.kr/view/AKR20261212046200005",
                         field="공연 소개", text="록시와 벨마, 변호사 빌리가 언론과 재판을 이용하는 이야기를 통해 범죄자를 스타로 만드는 세태를 풍자한다."),
                Evidence(id=f"{work}:direction", url="https://www.xportsnews.com/article/2227808",
                         field="2026~2027 시즌 국내 협력 연출", text="국내 협력 연출 김태훈. 빌리가 록시를 복화술 인형처럼 다루는 넘버가 언론 조작을 무대화한다."),
            ],
        }

    def doubtfire(self, work, days, venue, guidance):
        soup = BeautifulSoup(self.get(DOUBTFIRE).text, "html.parser")
        paragraphs = [node.get_text(" ", strip=True) for node in soup.select("p") if node.get_text(strip=True)]
        window = next((line for line in paragraphs if "티켓오픈 공연 기간" in line), "")
        schedule = next((line for line in paragraphs if line.startswith("공연 시간")), "")
        limits = re.findall(r"(20\d{2})년\s*(\d{1,2})월\s*(\d{1,2})일", window)
        director = next((re.search(r"\[연출\]\s*([^\[]+)", line) for line in paragraphs if "[연출]" in line), None)
        if len(limits) != 2 or not schedule or director is None:
            raise ScheduleError("티켓링크 공지의 예매 기간·공연시간·연출을 확인할 수 없습니다.")
        first, last = [date(*map(int, date_parts)) for date_parts in limits]
        sessions = []
        for day in days:
            if not first <= day <= last:
                continue
            exception = re.compile(rf"(?<!\d)0?{day.month}[./월]\s*0?{day.day}(?!\d)")
            if any(exception.search(line) and re.search(r"휴연|변경|취소|제외|마감", line) for line in paragraphs):
                continue
            agreed = weekday_times(schedule, day) & kopis_weekend_times(guidance, day)
            for clock in sorted(agreed):
                sessions.append(screening(work, day, clock, venue, DOUBTFIRE,
                    f"티켓링크의 {first}~{last} 티켓오픈 공지와 KOPIS 공연시간이 일치 · {day} {clock:%H:%M} · {venue}"))
        synopsis = "자녀를 자주 만나기 힘들어진 다니엘은 유모 미세스 다웃파이어로 변장해 아이들을 만난다. 두 역할을 오가는 소동 속에서 가족과 다시 관계를 맺는다."
        detail = Evidence(id=f"{work}:producer", url=DOUBTFIRE, field="시놉시스와 제작진",
                          text=f"{synopsis} {director[1].strip()} 연출. 퀵체인지와 디스코, 탭댄스, 플라멩코를 무대에서 선보인다.")
        self.raw.append({"source": "티켓링크 공연 회차", "url": DOUBTFIRE, "params": {},
                         "body": {"window": window, "schedule": schedule, "kopis_guidance": guidance}})
        return {"sessions": sessions, "director": director[1].strip(), "synopsis": synopsis, "evidence": [detail]}
