# 내가 관심 있는 주제의 뉴스레터 · 프로젝트 보고서

[공개 뉴스레터 보기 (GitHub Pages)](https://crystalmoon74.github.io/LangG_NewsLetter_MyInterest/)

## 1. 분야와 독자

주말에 극장 영화와 서울 뮤지컬을 고를 때 작품 정보, 평점, 상영 및 공연 회차를 여러 사이트에서 대조해야 한다. 주말 문화생활을 계획하는 나와 구독자가 작품의 매력을 비교하고 실제 관람할 회차까지 찾을 수 있도록 이 주제를 골랐다. 매주 월요일 오전 7시(한국 시간)에 영화 3편과 뮤지컬 2편을 목표로 GitHub Pages와 Discord에 발행한다.

## 2. 소스 채택표

| 소스 | 간단 설명 | 결정 | 사용한 자료와 이유 |
| --- | --- | --- | --- |
| 영화관입장권통합전산망 (KOBIS) | 영화진흥위원회가 운영하는 국내 영화 관객·매출 및 상영 정보 시스템 | 채택 | 박스오피스와 영화 상세의 영화 코드·관객 지표를 이용한다. 공식 상영스케줄에서 서울 극장 8곳의 대상 날짜·시각·상영관을 확인한다. [공식 상영스케줄](https://kobis.or.kr/kobis/business/mast/thea/findTheaterSchedule.do) |
| 더 무비 데이터베이스 (TMDB) | 이용자 참여형 영화 데이터베이스. 줄거리, 제작진, 평점과 포스터를 제공 | 채택 | KOBIS 영화와 일치하는 상세 응답의 줄거리·감독·출연진·포스터로 영화 정보를 보강한다. 제목과 개봉일을 대조하고, 날짜가 다른 경우 제목 후보가 유일하고 감독이 일치할 때만 채택한다. [TMDB](https://www.themoviedb.org/) |
| 공연예술통합전산망 (KOPIS) | 예술경영지원센터가 운영하는 공연 정보·예매 통계 시스템 | 채택 | 공연 상세에서 서울 공연장·출연진과 공연시간을 확인한다. 예매상황판 순위는 상대 지표로 환산한다. 날짜가 명시된 회차를 증빙으로 쓴다. [KOPIS](https://www.kopis.or.kr/por/cs/openapi/openApiInfo.do) |
| 공연장과 예매처 | LG아트센터는 공연장 공식 예매 달력을, 티켓링크는 공연 티켓 판매 공지를 제공 | 조건부 채택 | 《시카고》는 LG아트센터의 날짜별 예매 달력에서 확인한다. 《미세스 다웃파이어》는 티켓링크가 명시한 티켓 판매 기간 안에서 KOPIS의 요일별 시각과 일치하는 회차만 채택한다. [LG아트센터](https://www.lgart.com/product/performance/252983) · [티켓링크](https://www.ticketlink.co.kr/help/notice/66049) |
| 블로그·커뮤니티의 재인용 일정 | 공식 시간표를 이용자가 옮겨 적거나 다시 공유한 일정 | 제외 | 원래 게시처, 변경 공지, 대상 날짜를 함께 확인하기 어렵다. 예매 기간이 없는 반복 요일 시간표도 회차 근거에서 제외한다. |

줄거리와 제작진은 API 상세 응답과 출처가 분명한 작품 소개를 사용한다. 일정은 공식 원문에서 날짜와 시각을 확인한다. 모델이 작성하는 요약과 추천 이유에는 근거 ID를 연결해 검수 단계에서 실제 자료와 대조할 수 있게 했다.

## 3. 선별 방법

대상 주말 공식 회차, 줄거리, 감독 또는 연출, 출연진, 근거가 모두 있는 작품을 점수화한다. 작품성은 주제·구성 25점, 연출·연기·음악 25점, 독창성 10점으로 평가한다. 여기에 장르별 상대 관객·예매 지표 최대 25점과 독자 취향 최대 15점을 더한다. 관객·예매 지표가 없는 경우 누락으로 표시한다. 재상영 근거와 대상 주말 회차가 확인되고 작품성이 45점 이상인 영화가 있으면 해당 재상영작 중 점수가 가장 높은 작품을 우선 편입한다.

### 12월 26~27일호 갱신 발행본

공식 회차를 다시 수집한 스냅샷에는 영화 57편과 뮤지컬 98편이 있었다. 주말 회차가 확인되지 않은 105편과 필수 정보가 부족한 13편을 제외했다. 점수 평가에서 유효하지 않은 근거를 인용한 5편을 추가로 제외해 32편에 순위를 부여했다. 아래 다섯 작품은 작품성 중심 기본 프롬프트로 선별했고, 수정된 검수 로직에서 모두 첫 검수를 통과했다.

| 부문·순위 | 추천작 | 작품성 | 관객·예매 | 취향 | 총점 |
| --- | --- | ---: | ---: | ---: | ---: |
| 영화 1위 | 어벤져스: 둠스데이 | 49 | 25 | 7 | **81** |
| 영화 2위 | 듄: 파트 3 | 60 | 5 | 7 | **72** |
| 영화 3위 | 소매치기 | 60 | 0 | 7 | **67** |
| 서울 뮤지컬 1위 | 시카고 | 60 | 25 | 7 | **92** |
| 서울 뮤지컬 2위 | 미세스 다웃파이어 | 60 | 8 | 7 | **75** |

### 프롬프트 비교 기록

1월 2~3일호의 GitHub Actions 스냅샷에는 영화 19편, 뮤지컬 68편이 들어 있었다. 회차 미확인 80편과 필수 정보 부족 1편을 제외하고 다음 6편을 점수화했다. 두 프롬프트를 같은 스냅샷으로 실행했을 때 점수는 달라졌고 최종 추천과 순위는 같았다.

| 부문·순위 | 작품 | 작품성 / 관객·예매 / 취향 | 운영 프롬프트 총점 | 일반 프롬프트 총점 | 결과 |
| --- | --- | --- | ---: | ---: | --- |
| 영화 1위 | 어벤져스: 둠스데이 | 55 / 25 / 7 | 87 | 82 | 추천 |
| 영화 2위 | 듄: 파트 3 | 60 / 5 / 7 | 72 | 64 | 추천 |
| 영화 3위 | 와일드우드 | 60 / 0 / 7 | 67 | 55 | 추천 |
| 영화 4위 | 실연당한 사람들을 위한 일곱 시 조찬모임 | 53 / 0 / 7 | 60 | 52 | 예비 후보 |
| 뮤지컬 1위 | 시카고 | 60 / 25 / 7 | 92 | 82 | 추천 |
| 뮤지컬 2위 | 미세스 다웃파이어 | 55 / 8 / 7 | 70 | 59 | 추천 |

12월 26~27일호 초기 발행에 사용한 수동 일정 스냅샷의 프롬프트 비교에서는 《글로리아!》가 일반 기준 영화 3위(52점)에서 작품성 기준 1위(67점)로 올랐다. 1월호 미리보기에서 《와일드우드》의 추천 문구는 숲속 모험을 가족애와 성장이라는 소재로 연결해, 그런 이야기를 좋아하는 관객이 작품을 고르는 데 쓰도록 했다. [1월호 실행 결과와 산출물](https://github.com/crystalmoon74/LangG_NewsLetter_MyInterest/actions/runs/50738193816)

## 4. 전체 구조도

```mermaid
flowchart TD
    APIs["KOBIS · TMDB · KOPIS · 공식 회차"] --> Snapshot["스냅샷 · 후보와 출처"]
    subgraph Graph["LangGraph"]
        Collect["collect · 근거 정리"] -->|"필수 소스 정상"| Select["select · 적격 확인과 순위"]
        Select -->|"작품별 Send"| Summarize["summarize · 줄거리와 추천 이유"]
        Select -->|"적격 후보 없음"| Finish["finish · 제목, 도입부, 본문 조립"]
        Summarize --> Verify["verify · 초안과 원문 대조"]
        Verify -->|"첫 실패 · 피드백 전달"| Summarize
        Verify -->|"재작성 대기 없음"| Replace["replace · 비어 있는 추천 자리 확인"]
        Replace -->|"대체 후보를 배정하면 작품별 Send"| Summarize
        Replace -->|"추천 완료 또는 후보 소진"| Finish
        State[("공유 State · 실행 입력, 후보·순위, 초안·검수, 발행 결과·로그")]
        State -.->|"snapshot · issue · mode"| Collect
        Collect -.->|"candidates · notes"| State
        Select -.->|"ranked · selection_log · pending"| State
        Summarize -.->|"drafts 누적"| State
        Verify -.->|"approved · review_log · pending · tried"| State
        Replace -.->|"pending 갱신"| State
        Finish -.->|"heading · title · markdown · outcome · reason"| State
    end
    Snapshot -->|"실행 입력"| State
    Collect -->|"필수 소스 장애"| Hold["발행 보류"]
    Finish -->|"총 3편 미만 또는 한 부문 누락"| Hold
    Finish -->|"미리보기·비교"| Artifacts["실행 기록 · HTML, PNG, Discord JSON 미리보기"]
    Finish -->|"예약 발행 · 검수 통과"| Pages["GitHub Actions · Pages 배포와 지난 호 갱신"]
    Pages -->|"Discord 전송을 포함한 발행"| Discord["공개 확인 후 Discord 카드 전송"]
```

실선은 실행 흐름이고 점선은 각 노드가 공유 State에서 읽거나 기록하는 대표 필드다. 모델 호출 기록은 `trace`에 쌓이고, 병렬 요약에서 반환한 초안은 `drafts`에 합쳐진다. [State 정의](newsletter/graph.py)

실제 배포는 GitHub Actions에서 실행한다. LangGraph의 다섯 프롬프트는 `prompts/`에서 각각 관리한다. 발행 프롬프트가 만든 제목과 도입부는 뉴스레터 Markdown, 발행호 웹 화면, Discord 메시지에 들어간다. [프롬프트를 바꿔 비교하는 방법](README.md#단계별-프롬프트-비교)

## 5. 실행 기록

**실제 발행 · 갱신된 12월 26~27일호.** 수정된 로직을 통과한 영화 3편과 뮤지컬 2편으로 기존 URL의 발행본을 갱신했다. GitHub Actions의 Pages 배포는 성공했고 Discord 작업은 생략했다. 아래는 배포 후 공개 페이지에서 카드 5장을 확인하고 촬영한 화면이다. [실제 공개 발행호](https://crystalmoon74.github.io/LangG_NewsLetter_MyInterest/editions/2026-12-21/) · [Pages 전용 배포 기록](https://github.com/crystalmoon74/LangG_NewsLetter_MyInterest/actions/runs/50755063904)

![갱신된 2026년 12월 26~27일호 GitHub Pages 공개 화면](report-assets/published-pages-2026-12-21.png)

**초기 누락 원인.** 《어벤져스: 둠스데이》와 《듄: 파트 3》는 초기 수집 후보에 있었지만, 공식 회차 자동 수집이 도입되기 전 사용한 수동 일정 파일에 두 영화의 회차가 빠져 있었다. 당시 선별 로그에는 `weekend_unconfirmed`가 기록됐고 채점 전에 제외됐다. 현재 수집기로 조회하자 두 영화 모두 12월 26일과 27일의 공식 회차가 확인됐다. [KOBIS 공식 상영스케줄](https://kobis.or.kr/kobis/business/mast/thea/findTheaterSchedule.do)

**회차 근거 검수 오류와 수정.** 공식 일정을 포함한 첫 재실행에서 《듄: 파트 3》는 선별 2위였지만, 추천 사유가 인용한 공식 회차 근거 ID를 검수기가 `unknown_evidence_id`로 판정했다. 당시 검수기는 작품 정보의 `work.evidence`만 허용하고 회차의 `work.sessions[*].evidence`를 빠뜨렸다. 작품 정보와 해당 작품의 회차 근거를 함께 검사하도록 수정했다. 동일 스냅샷과 기존 채점 결과로 재검수한 결과, 《어벤져스: 둠스데이》와 《듄: 파트 3》 모두 첫 검수를 통과했다. 공식 회차 인용을 확인하는 회귀 테스트를 포함해 테스트 15개가 통과했다. [검수 수정과 회귀 테스트](https://github.com/crystalmoon74/LangG_NewsLetter_MyInterest/commit/aef198e356851a99a87a50774c516d3eb71c8ca5)

**공식 회차 자동 수집 · 1월 2~3일호 미리보기.** 수동 일정 파일 없이 수집해 영화 3편과 뮤지컬 2편이 첫 검수를 통과했다. Pages HTML, 포스터 3장, 작품 카드 PNG 5장, 같은 PNG를 첨부하는 Discord 미리보기 JSON을 생성했다. 공개 Pages 배포와 Discord 발송은 미리보기 설정으로 건너뛰었다. [미리보기 실행 기록](https://github.com/crystalmoon74/LangG_NewsLetter_MyInterest/actions/runs/50738193816) · [산출물 다운로드](https://github.com/crystalmoon74/LangG_NewsLetter_MyInterest/actions/runs/50738193816/artifacts/17411034066)

**검수 실패 처리 · 재현 테스트.** 가상 후보 `movie-0`이 ‘원문에 없는 날짜’로 1차 검수에 탈락하면 사유를 전달해 한 번 다시 쓴다. 2차 검수에도 실패해 해당 후보를 제외했고 차순위 `movie-2`가 승인되면서 발행 가능한 상태로 진행했다. 감독·연출과 출연은 원자료 구조화 필드를 그대로 사용하고, 생성한 줄거리와 추천 사유는 출처 ID와 문장 내용을 검수한다. 두 부문 중 하나가 비거나 검수 통과작이 총 3편 미만이면 발행을 보류한다. [검수·재작성 재현 테스트](tests/test_newsletter.py)

## 6. 회고

가장 공들인 부분은 작품이 상영 또는 공연 중이라는 정보와 해당 주말에 관람 가능한 정확한 회차를 구분하는 일이었다. 영화는 KOBIS의 날짜별 극장 회차까지 내려가야 했고, 뮤지컬은 반복 요일 안내를 날짜별 달력이나 정해진 티켓 판매 기간과 대조해야 했다. 1월호에서 수집된 87편 중 81편이 자격 검사를 통과하지 못했다. 수집 건수보다 근거가 있는 관람 정보를 우선한 결과다.

공연장 및 예매처 연동 범위가 제한적이어서, 날짜별 회차를 공개하는 공연장을 추가하면 후보 누락을 줄일 수 있다. 발행 직전 일정 변경이나 매진은 원문에서 확인할 수 있도록 카드에 공식 일정 링크를 제공한다.

## 제출 파일

경로는 저장소 루트 기준이다.

| 과제 예시 | 이 저장소의 경로 |
| --- | --- |
| `newsletter.py` · 에이전트 전체 코드 | [newsletter/](newsletter/) 패키지. 실행 진입점은 [newsletter/\_\_main\_\_.py](newsletter/__main__.py), LangGraph 정의는 [newsletter/graph.py](newsletter/graph.py)다. |
| `requirements.txt` · 의존성 목록 | [requirements.txt](requirements.txt). 웹 화면과 카드 이미지를 생성할 때 쓰는 별도 의존성은 [requirements-publish.txt](requirements-publish.txt)에 있다. |
| `REPORT.md` · 프로젝트 보고서 | [REPORT.md](REPORT.md) |

[제출용 GitHub 저장소](https://github.com/crystalmoon74/LangG_NewsLetter_MyInterest) · [보고서 작성과 제출 가이드](https://github.com/crystalmoon74/TSummary_2/blob/70dcca06786ee1e1020de3563b4fbc0411dac345/%EC%97%90%EC%9D%B4%EC%A0%84%ED%8A%B8%20%ED%8C%80%20%EA%BE%B8%EB%A6%AC%EA%B8%B0/%EB%89%B4%EC%8A%A4%EB%A0%88%ED%84%B0%20%EC%97%90%EC%9D%B4%EC%A0%84%ED%8A%B8%20%EB%A7%8C%EB%93%A4%EA%B8%B0/%EB%89%B4%EC%8A%A4%EB%A0%88%ED%84%B0%20%EC%97%90%EC%9D%B4%EC%A0%84%ED%8A%B8%20%EB%A7%8C%EB%93%A4%EA%B8%B0%20%5B%ED%94%84%EB%A1%9C%EC%A0%9D%ED%8A%B8%5D.ipynb)
