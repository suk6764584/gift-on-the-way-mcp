"""가는 길 쿠폰 — 근거 조문·연장/환불 안내·할 일 확인 문구(입력만으로 계산, 상태 없음).

조문 원문: projects/bemyagent_2026/law/ftc_src/신유형상품권_표준약관_10073_20250911.txt
  공정위 누리집 표준약관 게시판 「[제10073호] 신유형 상품권 표준약관 ('25.9.11. 개정)」(2025-09-16 등록) 첨부 hwpx 전문.
  12-04 이 전문과 대조해 제5조 ②~⑤·제7조 ⑤ 를 전문 문구로 바꿈(전에는 보도참고자료 신·구조문과 korea.legal 발췌본)
카카오 선물하기 쪽:
  쿠폰 화면 아래 「유효기간 연장」「환불신청」 버튼 — 카카오 보도자료(2016-02-24 게시, 2014-09-02 정책)
  카카오 발행 교환권은 만료 30일 전부터 선물함에서 연장 신청, 미사용은 청약철회 기간 뒤 90% 현금 또는 100% 포인트 환불
    — 선물하기 상품 화면 「취소/환불 및 연장 안내」(gift.kakao.com/product/11201436, 12-04 확인)
  5만 원 초과 95%·쇼핑포인트 100% 약관 개정 2026-08-01 시행 — SBS Biz 2026-06-28 기사(카카오 원문 공지는 못 봄)
"""
from __future__ import annotations

import rules

FTC = "공정위 신유형 상품권 표준약관 제10073호(2025년 9월 개정)"
FTC_URL = "https://www.ftc.go.kr/www/selectBbsNttView.do?key=202&bordCd=201&nttSn=46431"
CHECKED = "공정위 표준약관 게시판 전문(2025.9.11. 개정본)"
KAKAO_PR_URL = "https://www.kakaocorp.com/page/detail/7579"
KAKAO_GIFT_URL = "https://gift.kakao.com/product/11201436"  # 상품 화면 「취소/환불 및 연장 안내」(12-04 확인)
KAKAO_2026_URL = "https://biz.sbs.co.kr/amp/article/20000319285"

CLAUSES = {
    "적용 범위": {
        "clause": "제3조 ①",
        "text": ("이 약관은 제2조 제1항 각 호의 형태로 발행되는 신유형 상품권에만 적용된다. 다만 다음 각 호의 경우에는 이 약관은 적용되지 않는다. "
                 "1. 발행자가 신유형 상품권을 고객에게 전액 무상 제공한 경우 ※ 무상제공인 경우 무상제공임을 표시하여야 함 "
                 "2. 버스, 기차 등 운송서비스 이용만을 목적으로 발행된 경우 "
                 "3. 전화카드 등 통신서비스 이용만을 목적으로 발행된 경우 "
                 "4. 특정 영화 또는 특정 공연을 관람하는 권리 등 특정 서비스 이용권의 매매를 증명하기 위해 발행된 경우"),
        "source": FTC_URL, "checked": CHECKED,
    },
    "유효기간": {
        "clause": "제5조 ②·③",
        "text": ("② 발행자는 제1항의 유효기간을 상품권을 구매한 날 또는 충전일로부터 1년 이상으로 정할 수 있다. "
                 "다만, 다음 각 호의 물품 및 용역 제공형 상품권의 경우 유효기간을 상품권을 구매한 날로부터 3개월 이상으로 정할 수 있다. "
                 "1. 가공 또는 건조되지 아니한 농․임․수․축산물로서 장기간 보관하는 경우 부패․변질 등으로 본래의 품질유지가 곤란한 물품을 대상으로 하는 상품권 "
                 "2. 기간을 정하여 일시적으로 생산․제공․판매되는 물품 또는 용역을 대상으로 하는 상품권 "
                 "③ 유효기간을 제2항의 경우보다 짧게 정한 경우, 제2항의 기간을 유효기간으로 본다."),
        "source": FTC_URL, "checked": CHECKED,
    },
    "연장": {
        "clause": "제5조 ④",
        "text": ("고객은 사업자에게 유효기간 내에는 유효기간의 연장을 요청할 수 있고, 요청을 받은 발행자는 특별한 사유가 없는 한 "
                 "유효기간을 3개월 단위로 연장한다. ※ 특별한 사유란 유효기간의 연장이 불가능한 경우로 약관에 명시한 경우에 한함"),
        "source": FTC_URL, "checked": CHECKED,
    },
    "알림": {
        "clause": "제5조 ⑤",
        "text": ("발행자는 유효기간이 도래하기 30일 전 통지를 포함하여 3회 이상 고객에게 유효기간의 도래, 유효기간의 연장 가능여부와 방법, "
                 "유효기간 경과 후 다음 각 호에 따라 잔액을 반환받을 수 있다는 내용 등을 이메일 또는 문자메세지 등의 방법으로 통지하여야 한다. "
                 "다만, 전자형 상품권인 경우에는 그러하지 아니한다. "
                 "1. 5만원 이하의 상품권의 경우 90% 2. 5만원 초과의 상품권의 경우 95% "
                 "3. 포인트, 마일리지 등 적립금 환불의 경우 100% (단, 적립금 제도를 운영하는 경우에 한정함)"),
        "source": FTC_URL, "checked": CHECKED,
    },
    "반환": {
        "clause": "제7조 ⑤",
        "text": ("유효기간 경과 후(제8조의 소멸시효가 완성되지 않은 경우에 한함), 구매일 또는 최종 충전일로부터 5년까지 고객은 발행자 등에게 "
                 "신유형 상품권의 미사용 부분에 대한 반환을 청구할 수 있으며, 발행자 등은 잔액(제2항의 기준에 따라 계산된 금액)의 90% 이상"
                 "(구체적인 비율은 제5조 제5항 각 호에 따름)을 반환해야 한다. 다만, 제3호의 적립금 반환은 고객이 요구하는 경우로 제한한다."),
        "rate_clause": "제5조 ⑤ 각 호(5만원 이하 90%, 5만원 초과 95%, 적립금 100%)",
        "rate_text": ("제5조 ⑤ 각 호: 1. 5만원 이하의 상품권의 경우 90% 2. 5만원 초과의 상품권의 경우 95% "
                      "3. 포인트, 마일리지 등 적립금 환불의 경우 100% (단, 적립금 제도를 운영하는 경우에 한정함)"),
        "source": FTC_URL, "checked": CHECKED,
    },
}
TOPICS = list(CLAUSES)
NOTE = "표준약관은 권장 약관이라 발행사 약관이 다르면 발행사 약관이 먼저예요."
KAKAO_NOTE = ("카카오톡 선물하기 약관도 2026년 8월 1일부터 유효기간 지난 5만 원 초과 상품권 95%, 쇼핑포인트로 받으면 100%로 바뀐다고 "
              "보도됐어요(SBS Biz 2026-06-28).")


def gift_rule(topic: str) -> dict:
    """근거 조문 원문. topic 은 유효기간·연장·알림·반환 가운데 하나."""
    c = CLAUSES.get((topic or "").strip())
    if c is None:
        raise rules.InputError(f"topic 은 {', '.join(TOPICS)} 가운데 하나")
    out = {"topic": topic, "law": FTC, **c, "note": NOTE}
    if topic in ("반환", "알림"):
        out["kakao"] = {"text": KAKAO_NOTE, "source": KAKAO_2026_URL}
    return out


def _nodate(action: str, t, price, balance, purchased, expired) -> dict:
    """유효기간 날짜를 모를 때(12-04 QA 「쿠폰 연장하는 법 알려줘」 「유효기간 안 지난 금액권 3만원 썼어, 수수료 있어?」).
    expired: 지났으면 True, 안 지났으면 False, 모르면 None."""
    where = "카카오톡 > 선물하기 > 선물함 > 받은 선물에서 그 쿠폰을 열어요"
    switched = None
    if action == "연장" and expired:
        action, switched = "환불", "유효기간이 지나 연장은 할 수 없어요. 연장은 유효기간 안에서만 돼요. 대신 반환을 청구할 수 있어요"
    if action == "연장":
        steps = [where, "쿠폰 화면 아래쪽 「유효기간 연장」 버튼을 눌러요",
                 "연장은 유효기간 마지막 날까지만 요청할 수 있어요. 표준약관 기준으로 3개월 단위로 늘어나요",
                 "카카오가 발행한 교환권은 유효기간 만료 30일 전부터 선물함에서 연장을 신청할 수 있어요",
                 "시즌·프로모션 상품처럼 발행사 약관에 연장 불가라고 적힌 상품은 연장되지 않을 수 있어요",
                 "유효기간 마지막 날을 알려 주면 언제까지 요청해야 하는지 날짜로 알려 드려요"]
        return {"action": "연장", "deadline": None, "steps": steps, "rule": gift_rule("연장")["clause"]}
    steps = [where, "쿠폰 화면 아래쪽 「취소/환불」 버튼을 눌러요"]
    r = rules.refund(int(price), balance) if price else None
    if expired is not True:   # 유효기간 안이거나 모름
        if price and balance is not None:
            used = round((int(price) - int(balance)) / int(price) * 100)
            steps.append(f"유효기간 안이라면 카카오가 발행한 금액권은 {used}%를 썼으니 " + (
                "잔액 환불 수수료가 없어요" if used >= 60 else "60%를 넘게 쓰지 않아 잔액 환불 수수료 10%가 붙어요"))
        steps.append("유효기간 안이라면 카카오가 발행한 교환권은 청약철회 기간이 지난 뒤 90% 현금 환불이나 100% 포인트 환불을 고를 수 있어요")
        steps.append("유효기간 안 환불 조건은 발행사 약관을 따라요")
    if expired is not False:  # 지났거나 모름
        steps.append(("유효기간이 지났다면 " if expired is None else "")
                     + (r["text"] if r else "구매일로부터 5년까지 반환을 청구할 수 있어요. 상품권 금액을 알려 주면 받을 금액을 계산해요"))
    if expired is not False:
        steps.append("반환 청구는 구매일로부터 5년까지예요. 구매일을 알려 주면 날짜로 알려 드려요")
    steps.append("유효기간 마지막 날을 알려 주면 기한을 날짜로 알려 드려요")
    if switched:
        steps.insert(0, switched)
    return {"action": "환불", "deadline": None, "refund": r if expired else None,
            "refund_after_expiry": r if expired is not True else None, "steps": steps, "rule": gift_rule("반환")["clause"]}


def guide(action: str, expires: str | None, today: str | None, price: int | None = None, balance: int | None = None,
          purchased: str | None = None, kind: str | None = None, expired: bool | None = None) -> dict:
    """선물함에서 연장·환불을 직접 하는 순서와 기한. 대신 처리하지 않는다. kind 가 표준약관 적용 밖이면 비율·단위를 말하지 않는다.
    expires 를 모르면 순서만(expired 로 지났는지 안 지났는지를 받음)."""
    t = rules._d(today) if today else rules.datetime.now(rules.KST).date()
    action = (action or "").strip()
    if action not in ("연장", "환불"):
        raise rules.InputError("action 은 연장 또는 환불")
    if not expires and not rules.excluded({"kind": kind}):
        out = _nodate(action, t, price, balance, purchased, expired)
        out["text"] = " ".join(x.rstrip(".") + "." for x in out["steps"])
        out["note"] = "연장·환불은 본인 확인이 필요해 선물함에서 직접 신청해요. 버튼 이름은 앱 버전에 따라 다를 수 있어요. " + NOTE
        out["source"] = [KAKAO_GIFT_URL, KAKAO_PR_URL, FTC_URL]
        return out
    exp = rules._d(expires, t) if expires else t
    left = (exp - t).days
    action = (action or "").strip()
    if action not in ("연장", "환불"):
        raise rules.InputError("action 은 연장 또는 환불")
    where = "카카오톡 > 선물하기 > 선물함 > 받은 선물에서 그 쿠폰을 열어요"
    ex = rules.excluded({"kind": kind})
    if ex:
        steps = [where, "쿠폰 화면의 유의사항에서 연장과 환불 조건을 확인해요",
                 f"이 쿠폰은 {rules.EXCLUDED[ex]}이라 표준약관이 적용되지 않아요. 연장과 환불은 발행사 약관을 따라요"]
        if action == "연장" and left >= 0 and expires:
            steps.append(f"연장을 받아 준다면 {exp.month}월 {exp.day}일 유효기간 마지막 날 안에 요청해야 해요")
        out = {"action": action, "d_day": left, "excluded": ex, "refund": None, "steps": steps,
               "rule": gift_rule("적용 범위")["clause"]}
        out["text"] = " ".join(x.rstrip(".") + "." for x in steps)
        out["note"] = "연장·환불은 본인 확인이 필요해 선물함에서 직접 신청해요. 버튼 이름은 앱 버전에 따라 다를 수 있어요."
        out["source"] = [KAKAO_GIFT_URL, FTC_URL]
        return out
    if action == "연장" and left < 0:
        action, switched = "환불", f"유효기간이 {-left}일 지나 연장은 할 수 없어요. 연장은 유효기간 안에서만 돼요. 대신 반환을 청구할 수 있어요"
    else:
        switched = None
    if action == "연장":
        steps = [where, "쿠폰 화면 아래쪽 「유효기간 연장」 버튼을 눌러요",
                 f"{exp.month}월 {exp.day}일 유효기간 마지막 날까지 요청해야 해요. 표준약관 기준으로 3개월 단위로 늘어나요",
                 "카카오가 발행한 교환권은 유효기간 만료 30일 전부터 선물함에서 연장을 신청할 수 있어요",
                 "시즌·프로모션 상품처럼 발행사 약관에 연장 불가라고 적힌 상품은 연장되지 않을 수 있어요"]
        if left > 30:
            opens = exp - rules.timedelta(days=30)
            steps.insert(1, f"카카오 발행 교환권이면 {opens.month}월 {opens.day}일부터 연장 버튼이 열려요")
        out = {"action": "연장", "deadline": exp.isoformat(), "d_day": left, "steps": steps,
               "rule": gift_rule("연장")["clause"]}
    else:
        steps = [where, "쿠폰 화면 아래쪽 「취소/환불」 버튼을 눌러요"]
        r = rules.refund(int(price), balance) if price is not None else None
        if left >= 0:   # 유효기간 안 환불 조건은 발행사 약관마다 달라 금액을 계산하지 않는다
            steps.insert(0, f"아직 {exp.month}월 {exp.day}일까지 유효기간 안이에요. 쓰거나 연장하는 편이 손해가 없어요")
            if price and balance is not None:   # 카카오 발행 금액권 잔액 환불 수수료(선물하기 상품 화면, 12-04)
                used = round((int(price) - int(balance)) / int(price) * 100)
                steps.append(f"카카오가 발행한 금액권이면 {used}%를 썼으니 " + (
                    "잔액 환불 수수료가 없어요" if used >= 60 else "60%를 넘게 쓰지 않아 잔액 환불 수수료 10%가 붙어요"))
            else:
                steps.append("카카오가 발행한 교환권이면 청약철회 기간이 지난 뒤 선물함에서 90% 현금 환불이나 100% 포인트 환불을 고를 수 있어요")
            steps.append("유효기간 안 환불 조건은 발행사 약관을 따라요. 아래 금액은 유효기간이 지난 뒤 반환 청구 기준이에요")
        steps.append(r["text"] if r else "상품권 금액을 알려 주면 받을 금액을 계산해요")
        if purchased:
            b = rules._d(purchased, t, past=True)
            try:
                until = b.replace(year=b.year + 5)
            except ValueError:
                until = b.replace(year=b.year + 5, day=28)
            if t > until:
                steps, r = [f"구매일 {b.isoformat()}부터 5년이 지나 반환을 청구할 수 없어요"], None
            else:
                steps.append(f"반환 청구는 구매일로부터 5년인 {until.year}년 {until.month}월 {until.day}일까지예요")
        else:
            steps.append("반환 청구는 구매일로부터 5년까지예요. 구매일을 알려 주면 날짜로 알려 드려요")
        out = {"action": "환불", "d_day": left, "refund": r if left < 0 else None,
               "refund_after_expiry": r if left >= 0 else None, "steps": steps, "rule": gift_rule("반환")["clause"]}
    if switched:
        out["switched"] = switched
    out["text"] = " ".join(x.rstrip(".") + "." for x in ([switched] if switched else []) + out["steps"])
    out["note"] = "연장·환불은 본인 확인이 필요해 선물함에서 직접 신청해요. 버튼 이름은 앱 버전에 따라 다를 수 있어요. " + NOTE
    out["source"] = [KAKAO_GIFT_URL, KAKAO_PR_URL, FTC_URL]
    return out


def todo_links(tasks: list[dict]) -> dict:
    """할 일 목록 글과 항목마다 구글 캘린더 「일정 추가」 링크(하루 일정). 누르면 추가 화면만 열리고 저장은 사용자가 한다."""
    from urllib.parse import urlencode
    if not tasks:
        raise rules.InputError("tasks 가 비었어요. PlanGiftUse 결과의 task 를 넣어 주세요")
    items = []
    for tk in tasks:
        content, d = str(tk["content"]).strip(), rules._d(tk["due"])
        nxt = d + rules.timedelta(days=1)
        details = "가는 길 쿠폰이 만든 할 일이에요. 저장을 눌러야 캘린더에 들어가요."
        if tk.get("link"):
            details += f" 길찾기: {tk['link']}"
        tm, end = str(tk.get("time") or "").strip(), str(tk.get("end") or "").strip()
        if tm:   # 시각이 있으면 그 시각 일정(휴대폰 캘린더 알림이 뜸). 끝 시각이 없으면 30분
            h, m = map(int, tm.split(":"))
            if end:
                eh, em = map(int, end.split(":"))
            else:
                eh, em = divmod(h * 60 + m + 30, 60)
            dates = f"{d:%Y%m%d}T{h:02d}{m:02d}00/{d:%Y%m%d}T{eh:02d}{em:02d}00"
        else:
            dates = f"{d:%Y%m%d}/{nxt:%Y%m%d}"
        p = {"action": "TEMPLATE", "text": content, "dates": dates, "details": details}
        if tm:
            p["ctz"] = "Asia/Seoul"
        if tk.get("place"):
            p["location"] = str(tk["place"]).strip()
        items.append({"content": content, "due": d.isoformat(), "time": tm or None,
                      "calendar_link": "https://calendar.google.com/calendar/render?" + urlencode(p, safe="/")})
    lines = [f"{d.month}월 {d.day}일 {(it['time'] + ' ') if it.get('time') else ''}{it['content']}"
             for it, d in ((it, rules._d(it["due"])) for it in items)]
    return {"todos": items, "count": len(items),
            "text": f"할 일 {len(items)}개예요. " + ". ".join(lines) + ".",
            "note": "링크를 누르면 캘린더의 일정 추가 화면이 열려요. 저장은 직접 눌러야 등록돼요"}
