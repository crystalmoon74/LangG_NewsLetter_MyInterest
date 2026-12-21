# 주말 영화·서울 뮤지컬 뉴스레터

KOBIS, TMDB, KOPIS 자료를 수집해 영화 3편과 서울 뮤지컬 2편을 선별하는 LangGraph 프로젝트입니다. 공유 상태, 작품별 `Send` 작성, 재검수 1회, 차순위 대체, 미리보기와 발행 분기를 사용합니다. [설계](PRD.md) · [제출 보고서](REPORT.md)

## 데이터 수집 확인 결과

| 항목 | 확인 결과 | 현재 동작 |
| --- | --- | --- |
| 주말 영화 | 월요일을 기준으로 2026-12-26의 상영작과 시각이 한국영상자료원 공식 일정에 공개된 사례를 확인했습니다. CGV는 극장별 공개 시점이 다르다고 안내합니다. 매주 월요일 오전 10시 영화 3편을 보장할 자료는 확인되지 않았습니다. [한국영상자료원 일정](https://www.koreafilm.or.kr/cinematheque/schedule) · [CGV 안내](https://cgv.co.kr/evt/eventDetail?evntNo=202609079910) | KOBIS는 후보와 흥행 지표에 씁니다. 영화 회차는 공식 일정에서 확인한 날짜별 보강 파일을 입력으로 사용합니다. 재상영작도 같은 파일에서 후보에 추가할 수 있습니다. |
| 서울 뮤지컬 | 세종문화회관에서 뮤지컬 《크리스마스 캐럴》의 12/26과 12/27 회차를 확인했습니다. KOPIS 공연 상세는 공연시간을 제공하지만 요일 단위 안내도 반환합니다. [세종문화회관 공연표](https://www.sejongpac.or.kr/portal/performance/performance/performTicket.do?edate=2026-12-31&menuNo=200320&pageIndex=1&performIdx=36793&sdate=2026-12-01&searchCnd=1&searchPlaceCdStr=&searchSort=1) · [KOPIS 공연 상세 명세](https://kopis.or.kr/upload/openApi/%EA%B3%B5%EC%97%B0%EC%98%88%EC%88%A0%ED%86%B5%ED%95%A9%EC%A0%84%EC%82%B0%EB%A7%9DOpenAPI%EA%B0%9C%EB%B0%9C%EA%B0%80%EC%9D%B4%EB%93%9C.pdf#page=5) | KOPIS 공연시간에 대상 날짜와 시각이 명시되면 후보에 적용합니다. 반복 요일이나 예외가 섞인 일정은 공식 회차를 보강해야 합니다. |

## 로컬 실행

Python 3.12 이상에서 `python -m pip install -r requirements.txt`를 실행합니다. 수집에 `KOBIS_API_KEY`, `TMDB_READ_TOKEN`, `KOPIS_API_KEY`, 생성·검수에 `OPENAI_API_KEY` 환경 변수를 사용합니다. 관심사는 `--preferences`, 영화 지역은 `--movie-region`으로 지정할 수 있습니다. 모델은 `NEWSLETTER_MODEL` 환경 변수 또는 `--model`로 지정합니다.

프로젝트 폴더에 [예제](.env.example)를 복사해 `.env`로 저장하고 값을 직접 채웁니다. 현재 환경 변수에 이미 등록한 키는 그대로 사용됩니다. `.env`는 Git에서 제외됩니다. KOBIS의 키 발급/관리, TMDB 계정의 API Read Access Token 또는 v3 API 키, KOPIS의 Open API 서비스키를 각각 입력합니다. [KOBIS](https://www.kobis.or.kr/kobisopenapi/homepg/main/main.do) · [TMDB 인증 가이드](https://developer.themoviedb.org/v4/docs/authentication-application) · [KOPIS](https://www.kopis.or.kr/por/cs/openapi/openApiInfo.do)

```powershell
python -m newsletter preview --issue 2026-12-21 --schedule schedules/2026-12-21.json --out artifacts/preview
python -m unittest discover -s tests -v
```

위 미리보기 명령의 일정 파일은 해당 주에 확인한 공식 회차로 준비합니다. 보강 파일이 아직 없다면 `--schedule`을 생략해 후보와 보류 이유를 확인할 수 있습니다. 파일명은 발행호 월요일 날짜입니다. 다음 형식은 가상의 입력 예시입니다.

```json
{
  "issue": "2026-12-21",
  "works": {
    "kobis:EXAMPLE": {
      "sessions": [
        {
          "day": "2026-12-26",
          "time": "15:00",
          "venue": "상영관 이름",
          "region": "서울특별시",
          "evidence": {
            "id": "EXAMPLE:showtime",
            "url": "https://example.org/official-calendar",
            "field": "2026-12-26 회차",
            "text": "공식 공지에서 확인한 작품명, 날짜와 시각"
          }
        }
      ]
    }
  }
}
```

KOBIS 영화는 `kobis:영화코드`, KOPIS 뮤지컬은 `kopis:공연ID`를 키로 사용합니다. `works`에 근거를 검토한 `tmdb_id`, `synopsis`, `director`, `cast`, `evidence` 목록, 재상영을 확인한 `revival` 근거도 넣을 수 있습니다. 줄거리·감독·출연진을 보강할 때 해당 사실이 있는 공식 `evidence`를 함께 넣습니다. KOPIS 예매상황판 순위는 역순위 지표로 환산하며 예매 건수로 표시하지 않습니다.

## 단계별 프롬프트 비교

`prompts/`의 다섯 파일 중 하나를 복사해 변경합니다. `--stage`에 `collect`, `select`, `summarize`, `verify`, `publish`를 지정할 수 있습니다. 아래 명령은 앞선 미리보기에서 저장한 스냅샷을 재사용합니다.

```powershell
python -m newsletter compare --snapshot artifacts/preview/snapshot.json --stage select --variant variants/select-general.md --out artifacts/compare-select
```

앞서 본 미리보기를 비교의 기준으로 그대로 쓰려면 `--baseline-run artifacts/preview/run.json`을 추가합니다. 동일한 모델 요청은 재사용하고, 선별 프롬프트나 이전 단계의 출력이 바꾼 입력에 대해서만 새로 모델을 호출합니다.

현재 기본 선별은 작품성을 주제·구성 25점, 연출·연기·음악 25점, 독창성 10점으로 평가합니다. `variants/select-general.md`를 지정하면 이전 선별 기준과 비교합니다.

- `comparison.json`에서 같은 노드 입력에 대한 점수·사유 차이와 최종 추천의 작품명, 추가·제외·순위 변경을 확인합니다.
- `baseline/run.json`과 `changed/run.json`에서 순위, 검수 분기, 프롬프트 해시와 근거를 확인합니다.
- `newsletter.diff`에서 최종 Markdown 변화를 봅니다. 최소 발행 조건을 만족한 쪽에만 Markdown이 만들어집니다. 해당 단계에 도달하지 않으면 종료 코드 2와 이유를 기록합니다.

## GitHub Pages와 Discord 발행

워크플로는 GitHub 호스팅 러너에서 매주 월요일 오전 7시(KST)에 실행합니다. 검수한 작품을 발행호별로 `docs/editions/YYYY-MM-DD/`에 저장하고, 최신호와 지난 호 목록을 갱신합니다. `YYYY-MM-DD`는 발행 기준 월요일입니다. 웹의 작품 카드 요소를 PNG로 캡처해 동일한 이미지를 Discord에 첨부합니다.

`DISCORD_WEBHOOK_URL`과 수집·모델 API 키는 저장소의 Actions Secrets에 등록합니다. 수동 실행에서 `publish`는 기본적으로 꺼져 있습니다. `compare_select`는 두 프롬프트를 비교하는 미리보기 모드입니다. 공개 발행을 선택하면 Pages 배포 후 검증된 발행호 링크와 카드 이미지를 Discord에 한 번 보냅니다. GitHub 태그가 해당 회차의 중복 전송을 방지합니다.

공식 회차는 매회 자동 수집합니다. 영화는 KOBIS 상영스케줄에 공개된 서울 주요 8개 극장의 날짜별 시각을 사용합니다. 뮤지컬은 KOPIS 상세의 날짜가 명시된 회차, LG아트센터의 날짜별 예매 달력, 예매 기간이 명시된 티켓링크 공지와 KOPIS 시간이 일치하는 회차를 사용합니다. 공연장별 연동은 코드의 지원 범위에 따릅니다. `schedules/YYYY-MM-DD.json`은 선택 보강용입니다. 확인된 회차와 검수 통과작이 부족하면 발행을 보류합니다. 포스터는 일치가 확인된 TMDB 영화에 한해 사용합니다.

**Run workflow**에서 `issue=2026-12-28`과 `render_preview=true`를 지정하면 1월 2~3일호의 웹 미리보기, 카드 PNG, Discord 전송 형식 JSON을 Actions 산출물로 받습니다. 이 실행은 공개 Pages 배포와 Discord 호출을 건너뜁니다. 발행일 전에 실행한 미리보기의 관객·예매 점수는 수집일 이전에 공개된 자료를 사용합니다.

[GitHub Pages 사이트](https://crystalmoon74.github.io/LangG_NewsLetter_MyInterest/) · [Discord 웹훅 문서](https://docs.discord.com/developers/resources/webhook#execute-webhook)
