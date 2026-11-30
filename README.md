# 크림 통합 관제 대시보드

크림 · 콩(@gimung35) · 웅님이 운영하는 블로그·웹앱·SNS **23개 채널**의
HTTP 상태와 발행 현황을 한 화면에서 보는 정적 대시보드입니다.
빌드 도구 없이 파일만 열면 동작하고, 홈 화면에 추가하면 PWA로 실행됩니다.

## 폴더 구성

| 파일 | 역할 |
| --- | --- |
| `index.html` | 화면 골격 (KPI · 필터 · 채널 카드 · 타임라인) |
| `style.css` | 에디토리얼 라이트 / 다크 테마 |
| `app.js` | `data.json` 렌더링, 필터·검색·펼치기, 테마 기억 |
| `data.json` | `update.py`가 만든 실데이터 (수집 시각·채널·타임라인) |
| `update.py` | 채널별 공개 피드·사이트맵·HTTP 상태를 실제 조회해 `data.json` 갱신 |
| `manifest.json`, `sw.js`, `icon-192.png`, `icon-512.png` | PWA(홈 화면 추가) |
| `verify.py` | 로컬 서버를 띄워 콘솔 오류·레이아웃을 검수하고 스크린샷을 저장 |

## 사용법

```bash
# 1) 데이터 갱신 — 실제 HTTP 조회 (약 3초)
python3 update.py

# 2) 화면 열기 — fetch 를 쓰므로 정적 서버가 필요합니다
python3 -m http.server 8765
#   http://127.0.0.1:8765/index.html

# 3) 검수(+스크린샷) — Playwright 설치 환경에서
python3 verify.py        # shots/ 에 pc_light, pc_dark, mobile_light 등 저장
```

`update.py` 옵션: `--out 경로`, `--timeout 초`, `--per-channel-posts N`, `--quiet`
(요약 표 생략). 요약 표는 채널별 상태·글 수·최근 발행·HTTP 코드를 터미널에 출력합니다.

## 수집 방식

| 플랫폼 | 엔드포인트 | 글 수 기준 | 최신 글 |
| --- | --- | --- | --- |
| 티스토리 | `/sitemap.xml`, `/rss` | 사이트맵의 공개 글 URL 수 (`/category` 표시 수와 일치) | RSS 최근 20건 |
| 블로그스팟 | `/feeds/posts/default?alt=json&max-results=20` | `openSearch:totalResults` | 피드 최근 20건 |
| 워드프레스 | `/wp-json/wp/v2/posts?per_page=10` | 응답 헤더 `X-WP-Total` | REST 최근 10건 |
| 네이버 블로그 | `rss.blog.naver.com/<id>.xml`, 글 목록 `totalCount` | `totalCount` | RSS 최근 10건 |
| 웹앱·SNS | 사이트 루트 HTTP GET | 세지 않음 | 없음 (응답 상태만) |

- 제목의 HTML 엔티티는 **이중 인코딩까지** 디코딩합니다 (`&amp;mdash;` → `—`).
- 모든 시각은 Asia/Seoul(KST)로 정규화하고, 상대 시간(“3시간 전”)은
  기기 시계가 아니라 `data.json`의 수집 시각을 기준으로 계산합니다.
- 기사 예약 발행은 공개 피드에 나타나기 전까지 집계되지 않습니다.
- 인스타그램은 외부에서 로그인 페이지로 리다이렉트되어 `확인 필요`로 표시됩니다.

## 채널 (23곳)

**크림 6** — 사자구닷컴 · 119폐차 · 폐차대장(폐차보스) · 데스크툴즈 블로그 · PaperJoy Printables · 폐차마켓 워드프레스

**콩 12** — 삼한시귀감 선독 · 사료의 뒤편 · 종이 위의 백년 · 한 점의 시선 · 지도 위의 이름 · 붓끝의 안부 · 부엌의 오래된 기록 · 돌에 새긴 문장 · 약방의 오래된 기록 · 카트픽 · 사자구 인스타 · 사자구 스레드

**웅님 5** — desktools.run · pechamarket.com · 하루놀이(네이버) · 폐차마켓 네이버 · 케이의 다락방

## 운영 메모 수정

카드에 보이는 운영 메모는 `update.py` 의 `CHANNELS` 목록 `memo` 값을 고치고
`python3 update.py` 를 다시 실행하면 반영됩니다. 채널을 추가할 때도 같은 목록에
`kind`(`tistory`/`blogger`/`wordpress`/`naver`/`site`/`sns`)와 주소를 넣으면 됩니다.
