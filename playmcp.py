"""카카오 공식 MCP(PlayMCP 게이트웨이)의 선물함·톡캘린더를 읽기만 하는 클라이언트(12-06).

빌더 「외부 MCP 연결」은 머리에 넣은 액세스 토큰을 갱신하지 않고, 그 토큰은 12시간만 간다(12-06 교환해 봄).
그래서 서버가 refresh 토큰(빌더 시크릿 PLAYMCP_REFRESH_TOKEN, 90일)을 들고 스스로 갱신한다.
- refresh 토큰은 쓸 때마다 새것으로 바뀌고 옛것은 바로 못 쓴다(12-06 시험: 옛것 400 invalid_grant, 새것 200).
  → 최신 refresh 토큰을 상태 파일(PLAYMCP_STATE, 기본 /tmp)에 두고, 시크릿이 바뀌면 시크릿부터 쓴다.
- 갱신은 선물함·일정을 실제로 읽을 때만 한다(빌드·검수 때 tools/list 만 부르면 토큰을 건드리지 않음).
- 여러 요청이 한꺼번에 와도 갱신은 한 번(잠금). 게이트웨이가 401 이면 한 번 갱신하고 다시 부른다.
- 토큰 값·선물함·일정은 로그에 남기지 않는다. 읽기 실패는 오류 대신 connected False 로 돌려 말로 받는 길로 넘긴다.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

GATEWAY = os.environ.get("PLAYMCP_GATEWAY", "https://playmcp.kakao.com/mcp")
TOKEN_URL = os.environ.get("PLAYMCP_TOKEN_URL", "https://playauth.kakao.com/playmcp/oauth2/token")
CLIENT_ID = "HElMUWdVoroTsrXxezeTSemg8gXzzCKWARb5MJux8gY"  # PlayMCP 연결 가이드의 공개 client_id(비밀값 없음)
TIMEOUT = 8.0
GIFT_TOOL = "KakaotalkGift-CheckGiftBox"
EVENT_TOOL = "KakaotalkCal-GetEvent"
SEARCH_TOOL = "KakaotalkGift-SearchGift"
CATEGORIES = ("received", "expiringSoon", "refundPending")
_LOCK = threading.Lock()
_MEM: dict = {}


class Unavailable(Exception):
    """선물함·일정을 읽을 수 없음(설정 없음·토큰 끊김·게이트웨이 오류). 말로 받는 길로 넘어간다."""


_START = time.time()


def enabled() -> bool:
    """refresh 토큰이 있고 서버가 뜬 지 PLAYMCP_WARMUP_MIN 분(기본 30)이 지났을 때만.
    12-09: 릴리즈에는 설정이 함께 저장되고 검수 때 컨테이너가 떠 도구를 부른다 → 검수 중에 refresh 토큰을 쓰면 새것으로 바뀌어
    배포한 서버의 토큰이 죽는다. 검수 컨테이너는 짧게 떠 있다가 내려가므로 뜬 직후에는 토큰을 쓰지 않는다."""
    if not os.environ.get("PLAYMCP_REFRESH_TOKEN"):
        return False
    try:
        warm = float(os.environ.get("PLAYMCP_WARMUP_MIN", "30"))
    except ValueError:
        warm = 30.0
    return time.time() - _START >= warm * 60


def _state_path() -> Path:
    return Path(os.environ.get("PLAYMCP_STATE", "/tmp/playmcp_state.json"))


def _seed() -> str:
    return hashlib.sha256(os.environ.get("PLAYMCP_REFRESH_TOKEN", "").encode()).hexdigest()[:16]


def _load() -> dict:
    if _MEM.get("seed") == _seed():
        return _MEM
    try:
        st = json.loads(_state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if st.get("seed") != _seed():   # 시크릿을 새로 넣었으면 그것부터
        st = {"seed": _seed(), "refresh": os.environ.get("PLAYMCP_REFRESH_TOKEN", "")}
    _MEM.clear()
    _MEM.update(st)
    return _MEM


def _save(st: dict) -> None:
    try:
        p = _state_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(st), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass   # 파일을 못 써도 메모리로 이어 감


def _post(url: str, data: bytes, head: dict) -> tuple[int, str, dict]:
    req = urllib.request.Request(url, data, head, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, r.read().decode("utf-8", "replace"), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), dict(e.headers)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise Unavailable(f"연결 실패({type(e).__name__})")


def _access(force: bool = False) -> str:
    """쓸 수 있는 액세스 토큰. 만료 5분 전이거나 force 면 refresh 토큰으로 새로 받는다."""
    if not enabled():
        raise Unavailable("선물함 연결이 설정되지 않았어요")
    with _LOCK:
        st = _load()
        if st.get("dead"):
            raise Unavailable("선물함 연결이 끊겼어요")
        if not force and st.get("access") and st.get("until", 0) - time.time() > 300:
            return st["access"]
        form = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": st.get("refresh", ""),
                                       "client_id": CLIENT_ID}).encode()
        code, body, _ = _post(TOKEN_URL, form, {"Content-Type": "application/x-www-form-urlencoded",
                                                "Accept": "application/json"})
        if code != 200:
            if code in (400, 401):   # invalid_grant: 이 refresh 토큰은 다시 못 씀
                st["dead"] = True
                _save(dict(st))
            raise Unavailable(f"선물함 연결 갱신 실패({code})")
        d = json.loads(body)
        st.update(access=d["access_token"], until=time.time() + int(d.get("expires_in", 3600)),
                  refresh=d.get("refresh_token") or st.get("refresh"), renewed=dt.datetime.now(dt.timezone.utc).isoformat())
        _save(dict(st))
        return st["access"]


_SESSION: dict = {}   # 액세스 토큰 하나에 MCP 연결 한 번(12-07 요청마다 initialize 를 하다 게이트웨이 429 를 받음)
_CACHE: dict = {}     # (도구, 인자) → (시각, 결과). 읽기만 잠깐 기억(같은 대화에서 다시 읽어도 게이트웨이를 덜 부름)
_TTL = {GIFT_TOOL: 60, EVENT_TOOL: 60, "KakaotalkCal-GetTask": 60, "KakaotalkGift-SearchGift": 600}


def _send(head: dict, msg: dict) -> tuple[int, dict, dict]:
    """한 메시지를 보내고 (코드, 이 id 의 응답, 머리). 429 는 잠깐 쉬고 두 번까지 다시."""
    for wait in (0, 1.5, 3.0):
        if wait:
            time.sleep(wait)
        code, body, h = _post(GATEWAY, json.dumps(msg, ensure_ascii=False).encode("utf-8"), head)
        if code != 429:
            break
    d = {}
    if code < 400 and body.strip():
        if body.lstrip().startswith("{"):
            d = json.loads(body)
        else:
            for ln in body.splitlines():
                if ln.startswith("data:"):
                    x = json.loads(ln[5:].strip())
                    if x.get("id") == msg.get("id"):
                        d = x
    return code, d, h


def _rpc_all(token: str, name: str, args: dict) -> tuple[int, dict]:
    head = {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18"}
    call_msg = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": name, "arguments": args}}
    for attempt in (0, 1):
        with _LOCK:
            fresh = _SESSION.get("token") != token or attempt
            if fresh:
                code, d, h = _send(head, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                          "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                     "clientInfo": {"name": "gift-on-the-way", "version": "0.9"}}})
                if code == 401:
                    return 401, {}
                if code >= 400 or "error" in d:
                    raise Unavailable(f"게이트웨이 오류({code})")
                sid = h.get("Mcp-Session-Id") or h.get("mcp-session-id")
                _SESSION.clear()
                _SESSION.update(token=token, sid=sid)
                if sid:
                    head["Mcp-Session-Id"] = sid
                _send(head, {"jsonrpc": "2.0", "method": "notifications/initialized"})
            elif _SESSION.get("sid"):
                head["Mcp-Session-Id"] = _SESSION["sid"]
        code, d, _ = _send(head, call_msg)
        if code == 401:
            return 401, {}
        if code in (400, 404) and not attempt:   # 연결이 끝났으면 한 번 다시 initialize
            continue
        if code >= 400:
            raise Unavailable(f"게이트웨이 오류({code})")
        if "error" in d:
            raise Unavailable(f"게이트웨이 오류({d['error'].get('code')})")
        return 200, d.get("result", {})
    raise Unavailable("게이트웨이 연결 실패")


def call(name: str, args: dict) -> dict:
    key = (name, json.dumps(args, sort_keys=True, ensure_ascii=False))
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < _TTL.get(name, 0):
        return json.loads(json.dumps(hit[1]))   # 복사본(받은 쪽이 고쳐도 기억은 그대로)
    out = _call(name, args)
    if name in _TTL:
        _CACHE[key] = (time.time(), out)
    elif name.startswith("KakaotalkCal-Create"):   # 일정·할 일을 넣었으면 읽은 기억을 버림
        for k in [k for k in _CACHE if k[0].startswith("KakaotalkCal-")]:
            _CACHE.pop(k, None)
    return json.loads(json.dumps(out))


def _call(name: str, args: dict) -> dict:
    code, res = _rpc_all(_access(), name, args)
    if code == 401:
        code, res = _rpc_all(_access(force=True), name, args)
        if code == 401:
            raise Unavailable("선물함 연결이 거절됐어요(401)")
    if res.get("isError"):
        import rules
        raise Unavailable("카카오 도구가 오류를 돌려줬어요: " + rules.clean(" ".join(c.get("text", "") for c in res.get("content", [])), 120))
    if isinstance(res.get("structuredContent"), dict):
        return res["structuredContent"]
    text = " ".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text").strip()
    try:
        return json.loads(text)
    except ValueError:
        return {"text": text}


# ---- 응답 칸을 우리 쿠폰·일정 꼴로
# 12-07 실제 선물 한 장(나에게 선물한 편의점 상품): {senderName:"나", itemName:"농심)츄파춥스",
#   statusDescription:"유효기간: 2027년 12월 8일", itemImageUrl, link:"https://gift-talk.kakao.com/?trade_no=…"}
#   → 사용처(브랜드)·금액 칸이 없다. 「농심)」은 제조사라 사용처가 아니다. 상품 검색(SearchGift)은 금액만 줌.
#   그래서 이름 앞머리가 우리가 아는 매장 브랜드일 때만 브랜드로 쓰고, 아니면 비워 사용처를 묻는다.
#   다른 꼴(brandName·expiredAt 등)은 실제로 못 봤지만 받아 둔다.

def _pick(d: dict, *keys):
    low = {k.lower(): v for k, v in d.items()}
    for k in keys:
        if low.get(k.lower()) not in (None, ""):
            return low[k.lower()]
    for k in keys:   # 이름 일부만 같아도
        for lk, v in low.items():
            if k.lower() in lk and "sender" not in lk and v not in (None, "") and not isinstance(v, (dict, list, bool)):
                return v
    return None


def _date(v) -> str | None:
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)) or str(v).isdigit():
        n = float(v)
        if n > 1e9:
            return dt.datetime.fromtimestamp(n / 1000 if n > 1e12 else n, dt.timezone(dt.timedelta(hours=9))).date().isoformat()
        s = str(int(n))
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 else None
    m = re.search(r"(\d{4})[.\-/년 ]+(\d{1,2})[.\-/월 ]+(\d{1,2})", str(v))
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else None


def _won(v) -> int | None:
    if isinstance(v, (int, float)):
        return int(v)
    m = re.sub(r"[^\d]", "", str(v or ""))
    return int(m) if m else None


def _store_brand(name: str) -> str | None:
    """상품 이름에서 매장 브랜드(사용처)를 찾는다. 「스타벅스) 아메리카노」·「[CU] 바나나우유」처럼 우리가 아는 브랜드일 때만."""
    import rules   # 서버와 같은 폴더(순환 import 를 피해 여기서)
    n = str(name or "").strip()
    m = re.match(r"^[\[(（]?\s*([^)\]）]{1,15})\s*[)\]）]", n)
    heads = [m.group(1)] if m else []
    heads.append(n.split()[0] if n.split() else "")
    known = [x for grp in rules.ALIASES for x in grp] + list(rules.ONLINE)
    for h in heads:
        if h and any(rules._norm(h) == rules._norm(k) for k in known):
            return rules.canonical(h)
    for k in sorted(known, key=len, reverse=True):   # 이름 앞이 브랜드로 시작(「스타벅스아메리카노」)
        if len(rules._norm(k)) >= 2 and rules._norm(n).startswith(rules._norm(k)):
            return rules.canonical(k)
    return None


def to_gift(item: dict, i: int) -> dict:
    brand = _pick(item, "brandName", "brand", "shopName", "storeName")
    if isinstance(item.get("brand"), dict):
        brand = _pick(item["brand"], "name", "brandName")
    name = _pick(item, "itemName", "productName", "goodsName", "name", "title")
    if isinstance(item.get("product"), dict):
        name = name or _pick(item["product"], "name", "productName")
        brand = brand or _pick(item["product"], "brandName", "brand")
    status = str(item.get("statusDescription") or "")
    exp = _date(status) if "유효기간" in status else None
    exp = exp or _date(_pick(item, "expiredAt", "expireAt", "expiresAt", "expirationDate", "validUntil", "validTo",
                             "expiryDate", "expire"))
    link = item.get("link") if str(item.get("link") or "").startswith("https://gift-talk.kakao.com/") else None
    tid = re.search(r"trade_no=(\w+)", link or "")
    g = {"id": str(_pick(item, "id", "giftId", "orderId") or (tid.group(1) if tid else i + 1))}
    import rules   # 카카오에서 읽은 글도 정제(12-09 검수 반려)
    name = rules.clean(name, 60) if name else None
    brand = rules.clean(brand, 30) if brand else None
    brand = brand or (_store_brand(name) if name else None)
    if brand:
        g["brand"] = str(brand)
    if name:
        g["name"] = str(name)
    if exp:
        g["expires"] = exp
    price = _won(_pick(item, "price", "amount", "faceValue", "salePrice"))
    if price:
        g["price"] = price
    bal = _won(_pick(item, "balance", "remainAmount", "remainingAmount"))
    if bal is not None:
        g["balance"] = bal
    sender = str(item.get("senderName") or "").strip()
    if sender == "나":   # 나에게 선물 = 내가 산 것(7일 청약철회 돈이 나에게)
        g["self_bought"] = True
    elif sender:
        g["from"] = rules.clean(sender, 20)   # 보낸 사람(다 쓰면 감사 한마디, 12-07 사용자 선택)
    if link:
        g["gift_link"] = link   # 선물함에서 그 쿠폰을 여는 링크(사용처·바코드는 거기서 사용자가 봄)
    return g


def sale_price(name: str) -> int | None:
    """선물하기 상품 검색에서 이름이 똑같은 상품의 지금 판매가(산 값과 다를 수 있음). 못 찾으면 None."""
    try:
        r = call(SEARCH_TOOL, {"query": name})
    except Unavailable:
        return None
    items = next((v for v in r.values() if isinstance(v, list)), []) if isinstance(r, dict) else []
    hit = [it for it in items if isinstance(it, dict) and str(it.get("itemName", "")).strip() == name.strip()]
    return _won(hit[0].get("price")) if len(hit) == 1 else None


def gift_box(category: str = "received") -> dict:
    if category not in CATEGORIES:
        category = "received"
    raw = call(GIFT_TOOL, {"category": category})
    items = raw.get("recentGifts") or []
    gifts = [to_gift(it, i) for i, it in enumerate(items) if isinstance(it, dict)]
    need = [g for g in gifts if g.get("name") and not g.get("price")][:5]
    if need:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=len(need)) as ex:
            for g, p in zip(need, ex.map(lambda g: sale_price(g["name"]), need)):
                if p:
                    g["price"], g["price_note"] = p, "선물하기 지금 판매가(산 값과 다를 수 있음)"
    return {"count": raw.get("unusedGiftCount"), "gifts": gifts, "raw_fields": sorted({k for it in items if isinstance(it, dict) for k in it}),
            "kakao_text": _clean(raw.get("description")), "giftbox_link": raw.get("link") if str(raw.get("link") or "").startswith("https://gift-talk.kakao.com/") else None}


def to_event(item: dict) -> dict | None:
    start = _pick(item, "startAt", "start", "startTime", "from")
    if isinstance(start, dict):
        start = _pick(start, "dateTime", "date", "startAt")
    if isinstance(item.get("time"), dict):
        start = start or _pick(item["time"], "startAt", "start")
    s = str(start or "")
    date = _date(s)
    if not date:
        return None
    ev = {"date": date, "title": str(_pick(item, "title", "summary", "name") or "일정")}
    m = re.search(r"T(\d{2}):(\d{2})", s)
    all_day = bool(_pick(item, "allDay", "isAllDay"))
    if m and not all_day:
        ev["time"] = f"{m.group(1)}:{m.group(2)}"
    loc = item.get("location")
    place = _pick(loc, "name", "address") if isinstance(loc, dict) else loc
    if place:
        ev["place"] = str(place)
    return ev


def _clean(x, n: int = 80):
    import rules
    return rules.clean(x, n) if x else x


def refund_pending() -> int | None:
    """환불 대기 중인 쿠폰 수(돈이 돌아오는 중). 못 읽으면 None."""
    try:
        raw = call(GIFT_TOOL, {"category": "refundPending"})
    except Unavailable:
        return None
    n = raw.get("refundableGiftCount", raw.get("unusedGiftCount"))
    return int(n) if isinstance(n, (int, float)) else len(raw.get("recentGifts") or [])


# ---- 톡캘린더에 쓰기(12-07 사용자 선택 「톡캘린더에 직접 등록」). 공식 도구 설명대로 사용자 확인을 받은 뒤에만 부른다.
TASK_TOOL = "KakaotalkCal-CreateTask"
NEW_EVENT_TOOL = "KakaotalkCal-CreateEvent"
GET_TASK_TOOL = "KakaotalkCal-GetTask"


def _said(res) -> str:
    return res.get("text") if isinstance(res, dict) and isinstance(res.get("text"), str) else json.dumps(res, ensure_ascii=False)


def task_exists(day: str, content: str) -> bool:
    """같은 날 같은 내용의 할 일이 이미 있는지(심사에서 같은 문장을 여러 번 넣어도 겹치지 않게). 못 읽으면 False."""
    try:
        res = call(GET_TASK_TOOL, {"from": day.replace("-", ""), "to": day.replace("-", "")})
    except Unavailable:
        return False
    return content.strip() in _said(res)


def event_exists(day: str, title: str) -> bool:
    try:
        res = call(EVENT_TOOL, {"from": day, "to": day})
    except Unavailable:
        return False
    return title.strip() in _said(res)


def create_task(content: str, due: str, alarm: str = "09:00") -> str:
    res = call(TASK_TOOL, {"content": content, "confirmed": True, "dueInfo": {"dueDate": due, "alarmTime": alarm}})
    return _said(res)


def create_event(title: str, start: str, end: str, place: str | None = None, memo: str | None = None) -> str:
    args = {"title": title[:50], "time": {"startAt": start, "endAt": end}, "reminders": [10]}
    if place:
        args["location"] = {"name": place[:100]}
    if memo:
        args["description"] = memo[:5000]
    return _said(call(NEW_EVENT_TOOL, args))


_PLACE_KEYS = ("장소", "위치", "장소 이름", "location", "Location", "주소")


def md_events(text: str) -> list[dict]:
    """톡캘린더 GetEvent 는 JSON 이 아니라 마크다운 글을 준다(12-07 실제):
    「## 조회하신 기간의 일정목록입니다. ### 일정: test - 이벤트 타입: USER - 반복 여부: false
      - 기간:(음력) 2026-12-11 20:00:00~2026-12-11 21:00:00 - All Day: false」
    12-09 확인: 장소(location)를 넣어 만든 일정도 GetEvent 글에는 장소 줄이 없다 → 일정 장소는 읽을 수 없음.
    장소 줄이 생길 때를 대비해 이름 몇 개는 받아 둔다. 「(음력)」 표시는 양력 기간 조회에 잡혀 날짜를 그대로 쓴다."""
    out = []
    for blk in re.split(r"^#{2,4}\s*일정\s*:\s*", text or "", flags=re.M)[1:]:
        lines = blk.splitlines()
        title = lines[0].strip() if lines else ""
        f = {}
        for ln in lines[1:]:
            m = re.match(r"\s*[-*]\s*([^:]{1,20}?)\s*:\s*(.*)$", ln)
            if m:
                f.setdefault(m.group(1).strip(), m.group(2).strip())
        kind = f.get("이벤트 타입", "").upper()
        if "HOLIDAY" in kind or "BIRTHDAY" in kind:
            continue
        m = re.search(r"(\d{4}-\d{2}-\d{2})(?:[ T](\d{2}):(\d{2}))?", f.get("기간", ""))
        if not m:
            continue
        import rules
        ev = {"date": m.group(1), "title": rules.clean(title, 50) or "일정"}
        if m.group(2) and f.get("All Day", "").lower() != "true":
            ev["time"] = f"{m.group(2)}:{m.group(3)}"
        place = next((f[k] for k in _PLACE_KEYS if f.get(k)), None)
        if place:
            ev["place"] = place
        if f.get("반복 여부", "").lower() == "true":
            ev["repeat"] = True
        out.append(ev)
    return out


def events(start: str, end: str) -> dict:
    raw = call(EVENT_TOOL, {"from": start, "to": end})
    if isinstance(raw, dict) and isinstance(raw.get("text"), str):   # 실제 꼴(마크다운)
        out = md_events(raw["text"])
        return {"events": out, "raw_fields": ["text(마크다운)"],
                "kakao_text": None if out else _clean(raw["text"].lstrip("# ").strip())}
    items = raw if isinstance(raw, list) else None
    for k in ("events", "items", "data", "list", "result"):
        if items is None and isinstance(raw.get(k), list):
            items = raw[k]
    raw = raw if isinstance(raw, dict) else {}
    out = [e for e in (to_event(it) for it in (items or []) if isinstance(it, dict)) if e]
    return {"events": out, "raw_fields": sorted({k for it in (items or []) if isinstance(it, dict) for k in it}),
            "kakao_text": raw.get("text") if not items else None}
