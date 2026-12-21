# 주말 영화·서울 뮤지컬 뉴스레터

[공개 뉴스레터 보기 (GitHub Pages)](https://crystalmoon74.github.io/LangG_NewsLetter_MyInterest/)

KOBIS, TMDB, KOPIS 자료를 수집해 영화 3편과 서울 뮤지컬 2편을 선별하는 LangGraph 프로젝트입니다. 공유 상태, 작품별 `Send` 작성, 재검수 1회, 차순위 대체, 미리보기와 발행 분기를 사용합니다. [설계](PRD.md) · [제출 보고서](REPORT.md)

## 제출 파일

경로는 저장소 루트 기준입니다.

| 과제 예시 | 이 저장소의 경로 |
| --- | --- |
| `newsletter.py` · 에이전트 전체 코드 | [newsletter/](newsletter/) 패키지. 실행 진입점은 [newsletter/\_\_main\_\_.py](newsletter/__main__.py), LangGraph 정의는 [newsletter/graph.py](newsletter/graph.py)입니다. |
| `requirements.txt` · 의존성 목록 | [requirements.txt](requirements.txt). 웹 화면과 카드 이미지를 생성할 때 쓰는 별도 의존성은 [requirements-publish.txt](requirements-publish.txt)에 있습니다. |
| `REPORT.md` · 프로젝트 보고서 | [REPORT.md](REPORT.md) |

## 수집 소스

| 소스 | 간단 설명 | 뉴스레터에서 쓰는 자료 |
| --- | --- | --- |
| 영화관입장권통합전산망 (KOBIS) | 영화진흥위원회가 운영하는 국내 영화 관객·매출 및 상영 정보 시스템 | 영화 후보·관객 지표와 서울 극장 8곳의 날짜별 상영 회차. [KOBIS Open API](https://www.kobis.or.kr/kobisopenapi/homepg/main/main.do) |
| 더 무비 데이터베이스 (TMDB) | 이용자 참여형 영화 데이터베이스. 줄거리, 제작진, 평점과 포스터를 제공 | 영화 줄거리·감독·출연진과 포스터. [TMDB API](https://developer.themoviedb.org/docs/getting-started) |
| 공연예술통합전산망 (KOPIS) | 예술경영지원센터가 운영하는 공연 정보·예매 통계 시스템 | 서울 뮤지컬 후보·공연 상세와 예매 지표. [공연예술통합전산망 소개](https://www.gokams.or.kr/12_policy/policy01.aspx) |
| LG아트센터 | 공연장 공식 사이트 | 《시카고》의 날짜별 예매 회차. [공연 안내](https://www.lgart.com/product/performance/252983) |
| 티켓링크 | 공연 티켓 예매 서비스 | 《미세스 다웃파이어》의 판매 기간과 공식 회차 공지. [예매 공지](https://www.ticketlink.co.kr/help/notice/66049) |

## 데이터 수집 확인 결과

| 항목 | 확인 결과 | 현재 동작 |
| --- | --- | --- |
| 주말 영화 | 2027년 1월 2~3일 회차를 공식 상영스케줄에서 확인했습니다. | 서울 극장 8곳의 날짜별 회차를 자동 수집합니다. [KOBIS 상영스케줄](https://kobis.or.kr/kobis/business/mast/thea/findTheaterSchedule.do) |
| 서울 뮤지컬 | 2027년 1월 2~3일 《시카고》와 《미세스 다웃파이어》의 회차를 확인했습니다. | KOPIS의 날짜별 회차, 연동한 공연장의 예매 달력 또는 판매 기간이 있는 예매처 공지를 사용합니다. [LG아트센터](https://www.lgart.com/product/performance/252983) · [티켓링크](https://www.ticketlink.co.kr/help/notice/66049) |

## 로컬 실행

Python 3.12 이상에서 `python -m pip install -r requirements.txt`를 실행합니다. 수집에 `KOBIS_API_KEY`, `TMDB_READ_TOKEN`, `KOPIS_API_KEY`, 생성·검수에 `OPENAI_API_KEY` 환경 변수를 사용합니다. 관심사는 `--preferences`, 영화 지역은 `--movie-region`으로 지정할 수 있습니다. 모델은 `NEWSLETTER_MODEL` 환경 변수 또는 `--model`로 지정합니다.

프로젝트 폴더에 [예제](.env.example)를 복사해 `.env`로 저장하고 값을 직접 채웁니다. 현재 환경 변수에 이미 등록한 키는 그대로 사용됩니다. `.env`는 Git에서 제외됩니다. KOBIS의 키 발급/관리, TMDB 계정의 API Read Access Token 또는 v3 API 키, KOPIS의 Open API 서비스키를 각각 입력합니다. [KOBIS](https://www.kobis.or.kr/kobisopenapi/homepg/main/main.do) · [TMDB 인증 가이드](https://developer.themoviedb.org/v4/docs/authentication-application) · [KOPIS](https://www.kopis.or.kr/por/cs/openapi/openApiInfo.do)

```powershell
python -m newsletter preview --issue 2026-12-28 --out artifacts/preview
python -m unittest discover -s tests -v
```

공식 회차는 자동으로 수집합니다. 일정이나 작품 정보를 추가로 확인한 경우 `--schedule schedules/YYYY-MM-DD.json`으로 보강할 수 있습니다. 파일명은 발행호 월요일 날짜입니다. 아래는 입력 예시입니다.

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

`prompts/`의 원본 파일은 기본 지침입니다. 한 단계만 실험하려면 해당 파일을 `variants/`로 복사해 수정한 뒤 `--stage`와 `--variant`를 지정합니다.

| `--stage` | 기본 프롬프트 | 비교할 항목 |
| --- | --- | --- |
| `collect` | [collect.md](prompts/collect.md) | 수집한 근거 중 선별에 전달할 관찰 사항. API와 회차 파서는 코드에서 관리합니다. |
| `select` | [select.md](prompts/select.md) | 작품성·취향 점수, 선정 이유, 추천 순위와 예비 후보 |
| `summarize` | [summarize.md](prompts/summarize.md) | 줄거리와 추천 이유, 문장별 근거 ID |
| `verify` | [verify.md](prompts/verify.md) | 통과 여부, 원문과 다른 부분, 재작성·제외 결과 |
| `publish` | [publish.md](prompts/publish.md) | Markdown, Pages 발행호, Discord 메시지에 표시할 제목과 도입부 |

아래 명령은 앞선 미리보기와 같은 스냅샷을 쓰고 선별 프롬프트만 바꿉니다.

```powershell
python -m newsletter compare --snapshot artifacts/preview/snapshot.json --baseline-run artifacts/preview/run.json --stage select --variant variants/select-general.md --out artifacts/compare-select
```

`--baseline-run`으로 모델 응답을 재사용합니다. 스냅샷, 기본 프롬프트, 모델, 취향 및 지역 설정은 기준 실행과 일치해야 합니다. 설정을 변경했다면 현재 버전으로 미리보기를 먼저 실행하세요. 비교는 수집 API를 다시 호출하거나 공개 게시하지 않습니다.

현재 기본 선별은 작품성을 주제·구성 25점, 연출·연기·음악 25점, 독창성 10점으로 평가합니다. `variants/select-general.md`를 지정하면 이전 선별 기준과 비교합니다.

- `comparison.json`에서 같은 노드 입력에 대한 점수·사유 차이와 최종 추천의 작품명, 추가·제외·순위 변경을 확인합니다.
- `baseline/run.json`과 `changed/run.json`에서 순위, 검수 분기, 프롬프트 해시와 근거를 확인합니다.
- `newsletter.diff`에서 최종 Markdown 변화를 봅니다. 최소 발행 조건을 만족한 쪽에만 Markdown이 만들어집니다. 해당 단계에 도달하지 않으면 종료 코드 2와 이유를 기록합니다.

GitHub에서도 **Run workflow**에서 `compare_select=true`를 켜 일반 선별과 비교할 수 있습니다. 실험한 프롬프트를 운영에 적용하려면 해당 `prompts/` 파일을 바꾸고 `main`에 반영합니다.

## GitHub Pages와 Discord 발행

워크플로는 GitHub 호스팅 러너에서 매주 월요일 오전 7시(KST)에 실행합니다. 검수한 작품을 발행호별로 `docs/editions/YYYY-MM-DD/`에 저장하고, 최신호와 지난 호 목록을 갱신합니다. `YYYY-MM-DD`는 발행 기준 월요일입니다. 웹의 작품 카드 요소를 PNG로 캡처해 동일한 이미지를 Discord에 첨부합니다.

`DISCORD_WEBHOOK_URL`과 수집·모델 API 키는 저장소의 Actions Secrets에 등록합니다. 수동 실행에서 `publish`는 기본적으로 꺼져 있습니다. `compare_select`는 두 프롬프트를 비교하는 미리보기 모드입니다. 공개 발행을 선택하면 Pages 배포 후 검증된 발행호 링크와 카드 이미지를 Discord에 한 번 보냅니다. GitHub 태그가 해당 회차의 중복 전송을 방지합니다.

공식 회차는 매회 자동 수집합니다. 영화는 KOBIS 상영스케줄에 공개된 서울 주요 8개 극장의 날짜별 시각을 사용합니다. 뮤지컬은 KOPIS 상세의 날짜가 명시된 회차, LG아트센터의 날짜별 예매 달력, 예매 기간이 명시된 티켓링크 공지와 KOPIS 시간이 일치하는 회차를 사용합니다. 공연장별 연동은 코드의 지원 범위에 따릅니다. `schedules/YYYY-MM-DD.json`은 선택 보강용입니다. 두 부문에 검수 통과작이 각각 있고 합계가 3편 이상이면 확인된 작품만 발행합니다. 포스터는 일치가 확인된 TMDB 영화에 한해 사용합니다.

**Run workflow**에서 `issue=2026-12-28`과 `render_preview=true`를 지정하면 1월 2~3일호의 웹 미리보기, 카드 PNG, Discord 전송 형식 JSON을 Actions 산출물로 받습니다. 이 실행은 공개 Pages 배포와 Discord 호출을 건너뜁니다. 발행일 전에 실행한 미리보기의 관객·예매 점수는 수집일 이전에 공개된 자료를 사용합니다.

[GitHub Pages 사이트](https://crystalmoon74.github.io/LangG_NewsLetter_MyInterest/) · [Discord 웹훅 문서](https://docs.discord.com/developers/resources/webhook#execute-webhook)
