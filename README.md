# 가는 길 쿠폰 MCP 서버

2026 비 마이 에이전트 공모전 출품작 「가는 길 쿠폰」의 MCP 서버입니다.
모바일 쿠폰을 지금 있는 동네와 이번 주 일정의 동네에 짝지어 쓸 날을 정하고, 못 쓰는 쿠폰은 공정위 신유형 상품권 표준약관(2025년 9월 개정) 기준으로 연장과 반환을 안내합니다.

- MCP Streamable HTTP, 파이썬 표준 라이브러리만 씁니다.
- 받은 쿠폰과 일정은 저장하지 않습니다.
- 도구 7개: PlanGiftUse, GiftsUsableHere, CalcExpiredGiftRefund, GuideExtendOrRefund, GetGiftRule, FindNearbyStores, MakeTodoLinks
- 카카오 로컬 검색으로 찾은 매장마다 주소, 카카오맵 지도 링크와 길찾기 링크, 거리와 걸어서 몇 분을 붙입니다.

## 실행

    python -I server.py --host 0.0.0.0 --port 8000      # POST /mcp (또는 /)
    python -I server.py --listing                       # 이름과 설명, 시작 문장

환경 변수 `KAKAO_REST_API_KEY` 가 있으면 서버가 카카오 로컬 키워드 검색으로 「동네 + 브랜드」 매장을 직접 찾습니다. 없으면 매장 검색 낱말을 돌려줍니다.

## Docker

    docker build -t gift-on-the-way .
    docker run -p 8000:8000 -e KAKAO_REST_API_KEY=... gift-on-the-way
