# job-search

공개 채용 목록을 모아 후속 검증에 쓸 후보를 만듭니다. Python 3.11 이상, 표준 라이브러리만 사용합니다.

## 운영

[Actions](../../actions/workflows/daily.yml)에서 Public job digest → Run workflow → main으로 수동 실행할 수 있습니다. 매일 23:17 UTC(다음 날 한국 08:17)와 main의 수집 코드·테스트·워크플로 변경 시에도 실행합니다. GitHub 실행 대기열에 따라 지연될 수 있습니다.

1. 테스트 통과 후 공개 목록을 조회합니다.
2. 금융투자협회, 한국벤처캐피탈협회, 고려대 경영대 CDC, KrFinJobPostings 공개 미리보기를 각각 최대 4쪽 조회합니다. Greenhouse의 fusionworldwide, casetify, coupang, tenstorrent 공개 보드에서 국내 근무지 후보도 찾습니다. 보드 변경이나 접근 제한은 출처별로 확인해야 합니다.
3. 기본 제공 GitHub 토큰으로 아래 공개 파일만 main에 커밋합니다. 별도 키는 필요 없습니다. 브랜치 정책이 봇의 쓰기를 막으면 마지막 단계가 실패합니다.

| 경로 | 내용 |
|---|---|
| data/status.json | 생성 시각, 출처별 페이지 수, 링크 수와 상태 |
| data/latest.json | 한국시간 오늘과 직전 이틀의 공고 및 날짜 검토 후보 |
| data/history.json | 정규화 URL별 최초·최근 확인일과 출처 이력 |

listed는 목록에 날짜가 있는 후보, verify는 게시일을 확인해야 하는 후보입니다. signal은 채널 게시일 또는 수정 시각이며 first와 last는 관측일입니다. 마감일을 알 수 없거나 본문이 바뀌는 경우가 있으므로 지원 전에 원문을 확인하세요. URL이 다른 같은 공고는 후속 검토가 필요합니다.

일부 출처가 실패해도 나머지를 기록합니다. repeated_page는 페이지 반복, page_limit은 조회 한도, ValueError는 빈 목록 또는 형식 변경 가능성을 뜻합니다. 전체 수집 결과가 비면 진단 파일을 기록하고 실패로 종료합니다. 과거 이력에서 넘어온 후보가 있으므로 generated와 sources를 같이 확인하세요.

## 로컬 실행

    python -m unittest -v
    python collector.py

테스트는 예시 입력으로 실행합니다. 수집기에는 외부 네트워크가 필요합니다. 공개 저장소이므로 인증 정보·개인 계정 데이터·비공개 게시물을 추가하지 마세요. 개인별 추천, 이메일 검색, 캘린더 기록은 여기서 수행하지 않습니다.
