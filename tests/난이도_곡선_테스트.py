"""난이도 곡선 테스트: python tests/난이도_곡선_테스트.py
1) 곡선이 구간마다 커지고 최대치에서 멈추는지  2) 같은 차·같은 키 입력으로 뒤 구간이 더 흔들리고 더 많이 부딪히는지 (실제 키 입력 봇, N번 평균)
3) 레벨·돌파·핸들링이 높으면 쉬워지는지  4) game.json 값을 바꾸면 반영되는지  5) 1-1을 실제 키 입력 봇으로 완주할 수 있는지
측정한 숫자를 표로 출력해요 (보고서용)."""
import copy, json, os, socket, subprocess, sys, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8124
URL = f"http://localhost:{PORT}/index.html"
ARGS = ["--use-angle=d3d11", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"]
DKEY = "pokju-garage-draft"
DATA = json.load(open(os.path.join(ROOT, "data", "game.json"), encoding="utf-8"))
N = 3  # runs per measurement
fails = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        fails.append(what)


def server():
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            return None
    p = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    return p


def open_page(b, draft=None, save=None):
    page = b.new_context(viewport={"width": 1366, "height": 768}).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL + ("?draft=1" if draft else ""))
    page.evaluate("([d, k, s]) => { localStorage.clear(); if (d) localStorage.setItem('car-editor-draft', JSON.stringify(d)); if (s) localStorage.setItem(k, JSON.stringify(s)); }", [draft, DKEY, save])
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")
    ids = [s["id"] for s in page.evaluate("__game.all()")]
    key = page.evaluate("__game.key()")
    page.evaluate("([k, ids]) => { const s = JSON.parse(localStorage.getItem(k) || 'null') || {}; s.stars = Object.fromEntries(ids.map(i => [i, 1])); localStorage.setItem(k, JSON.stringify(s)); }", [key, ids])
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")
    return page, errors


def lab(weights):
    """Draft data: every region flat (no sand, grip 1) with 5 identical obstacle stages; 1-2 and 3-4 share the same seed."""
    d = copy.deepcopy(DATA)
    for r, R in enumerate(d["regions"]):
        R["terrain"] = {"sand": 0, "grip": 1}
        R["map"] = {"mode": "custom", "seed": [1000, 5000, 798][r] if r < 3 else 9000 + r,
                    "stages": [{"type": "obs", "len": 1300, "time": 60, "w": dict(weights), "sky": R["sky"], "ground": R["ground"]} for _ in range(5)]}
    return d


def idx(page, region, k):
    return next(i for i, s in enumerate(page.evaluate("__game.all()")) if s["region"] == region and s["id"] == f"{region}-{k}")


def run(page, i, pattern, secs=9.0):
    """Start stage i, hold ↑ and play a fixed steering pattern by game time; return wander / off-road / hits."""
    page.evaluate("__game.menu()"); page.evaluate(f"__game.intro({i})"); page.click("[data-act=go]")
    page.wait_for_function("__game.drive().count <= 0")
    page.keyboard.down("ArrowUp")
    hp0, s0 = page.evaluate("__game.info().hp"), page.evaluate("__game.drive().s")
    xs, held = [], None
    while True:
        page.wait_for_timeout(60)
        st = page.evaluate("__game.state")
        if st != "play": break
        x = page.evaluate("__game.drive()")
        if x["live"] >= secs: break
        xs.append(x["x"])
        want = pattern(x)
        if want != held:
            if held: page.keyboard.up(held)
            if want: page.keyboard.down(want)
            held = want
    if held: page.keyboard.up(held)
    page.keyboard.up("ArrowUp")
    info = page.evaluate("__game.info()")
    hp1 = info["hp"] if info["hp"] is not None else 0
    n, dist = max(1, len(xs)), max(1, (info["s"] or 0) - s0)
    return {"wander": sum(abs(v) for v in xs) / n, "max": max((abs(v) for v in xs), default=0), "off": sum(abs(v) > 6.2 for v in xs) / n, "hits": hp0 - hp1, "per100": (hp0 - hp1) / dist * 100}


STRAIGHT = lambda x: None
TAPS = lambda x: ("ArrowLeft" if (x["live"] % 3) < 0.35 else "ArrowRight" if 1.5 <= (x["live"] % 3) < 1.85 else None)  # short taps both ways
CENTER = lambda x: "ArrowLeft" if x["x"] > 1.2 else "ArrowRight" if x["x"] < -1.2 else None  # keeps to the middle, never dodges


def avg(page, i, pattern, secs=9.0):
    rs = [run(page, i, pattern, secs) for _ in range(N)]
    return {k: sum(r[k] for r in rs) / N for k in rs[0]}


def curve(page):
    print("[1] 곡선: 구간마다 커지고 최대치에서 멈춤")
    f = page.evaluate("__game.diff()")
    check(f == DATA["rules"]["difficulty"], "난이도 수치가 game.json rules.difficulty에서 옴")
    lv = [page.evaluate(f"__game.level({s['region']}, {int(s['id'].split('-')[1])})") for s in page.evaluate("__game.all()")]
    check(all(b >= a for a, b in zip(lv, lv[1:])) and lv[-1] > lv[0], f"구간 순서대로 난이도가 줄지 않고 커짐 ({lv[0]:.2f} → {lv[-1]:.2f})")
    check(page.evaluate("__game.level(50, 50)") == f["max"], f"아주 뒤 구간도 최대치 {f['max']}에서 멈춤")
    print("\n  구간  난이도  조작(핸들×미끄럼)  피해  장애물수  제한시간  보스공격  별기준")
    for s, d in zip(page.evaluate("__game.all()"), lv):
        print(f"  {s['region'] + 1}-{int(s['id'].split('-')[1]) + 1}   {d:.2f}    ×{(1 + f['steer'] * d) * (1 + f['slide'] * d):.2f}            ×{1 + f['hit'] * d:.2f}  ×{1 + f['obs'] * d:.2f}     ×{1 - min(0.5, f['time'] * d):.2f}     ×{1 + f['boss'] * d:.2f}     ×{1 + f['stars'] * d:.2f}")
    return lv


def main():
    srv = server()
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(channel="chrome", args=ARGS)
            page, errors = open_page(b)
            curve(page)

            print("\n[2] 같은 차(시작 차 Lv1)·같은 키 입력: 1-2 vs 3-4 (지형 같게, 같은 배치 씨앗)")
            flat, _ = open_page(b, lab({"cone": 0, "barrel": 0, "pothole": 0, "rock": 0, "car": 0, "oil": 0, "ice": 0}))
            e, l = idx(flat, 0, 1), idx(flat, 2, 3)
            flat.evaluate(f"__game.intro({e})"); de = flat.evaluate("__game.stageDiff()")
            flat.evaluate(f"__game.intro({l})"); dl = flat.evaluate("__game.stageDiff()")
            res = {}
            for nm, pat in [("직진", STRAIGHT), ("좌우 톡톡", TAPS)]:
                a, z = avg(flat, e, pat), avg(flat, l, pat)
                res[nm] = (a, z)
                print(f"  {nm}: 평균 옆 흔들림 {a['wander']:.2f} → {z['wander']:.2f}, 최대 {a['max']:.2f} → {z['max']:.2f}, 도로 밖 비율 {a['off']:.0%} → {z['off']:.0%}")
            check(res["직진"][1]["wander"] > res["직진"][0]["wander"] * 2 + 0.3, "직진만 해도 뒤 구간이 훨씬 더 옆으로 밀림")
            check(res["좌우 톡톡"][1]["max"] > res["좌우 톡톡"][0]["max"] * 1.3, "같은 좌우 입력에도 뒤 구간이 더 크게 휘청임")
            check(res["직진"][0]["off"] == 0, "1-2는 직진만 해도 도로 밖으로 안 나감")
            obs, _ = open_page(b, lab({"cone": 1, "barrel": 1, "pothole": 1, "rock": 0, "car": 0, "oil": 0, "ice": 0}))
            obs.evaluate(f"__game.intro({e})"); ne = obs.evaluate("__game.stageDiff()")["nObs"]
            obs.evaluate(f"__game.intro({l})"); nl = obs.evaluate("__game.stageDiff()")["nObs"]
            a, z = avg(obs, e, CENTER, 14), avg(obs, l, CENTER, 14)
            print(f"  장애물(같은 씨앗): 개수 {ne} → {nl}, 가운데로만 달리는 봇이 100m마다 잃은 HP {a['per100']:.2f} → {z['per100']:.2f} (14초 동안 {a['hits']:.1f} → {z['hits']:.1f})")
            check(nl > ne, "뒤 구간 장애물이 더 촘촘함")
            check(z["per100"] > a["per100"] * 1.3, "같은 봇으로 뒤 구간에서 같은 거리에 HP를 더 많이 잃음")
            check(de["time0"] > dl["time0"], f"뒤 구간 제한시간이 짧음 ({de['time0']} → {dl['time0']}초)")

            print("\n[3] 레벨·돌파·핸들링이 높으면 쉬워짐 (3-4)")
            maxed, _ = open_page(b, lab({"cone": 0, "barrel": 0, "pothole": 0, "rock": 0, "car": 0, "oil": 0, "ice": 0}),
                                {"coins": 0, "cars": [{"id": DATA["economy"]["startCar"], "lv": DATA["growth"]["maxLevel"], "star": 5, "shards": 0}], "sel": DATA["economy"]["startCar"]})
            maxed.evaluate(f"__game.intro({l})"); dm = maxed.evaluate("__game.stageDiff()")
            zm = avg(maxed, l, STRAIGHT)
            print(f"  조작 난이도(dh): Lv1 {dl['dh']:.2f} → Lv{DATA['growth']['maxLevel']}★5 {dm['dh']:.2f}, 직진 흔들림 {res['직진'][1]['wander']:.2f} → {zm['wander']:.2f}")
            check(dm["dh"] < dl["dh"] and dm["d"] == dl["d"], "다 키운 차는 같은 구간에서 조작 난이도가 낮음")
            check(zm["wander"] < res["직진"][1]["wander"], "다 키운 차는 덜 흔들림")
            best = max(DATA["cars"], key=lambda c: c["st"]["grip"])
            hand, _ = open_page(b, lab({"cone": 0, "barrel": 0, "pothole": 0, "rock": 0, "car": 0, "oil": 0, "ice": 0}),
                               {"coins": 0, "cars": [{"id": best["id"], "lv": 1, "star": 1, "shards": 0}], "sel": best["id"]})
            hand.evaluate(f"__game.intro({l})"); dg = hand.evaluate("__game.stageDiff()")
            check(dg["dh"] < dl["dh"], f"핸들링 좋은 차({best['nm']}, {round(best['st']['grip'] * 100)})는 Lv1이어도 조작 난이도가 낮음 ({dg['dh']:.2f})")

            print("\n[4] game.json 값을 바꾸면 반영됨")
            zero = copy.deepcopy(DATA); zero["rules"]["difficulty"].update(base=0, perRegion=0, perStage=0)
            zp, _ = open_page(b, zero)
            check(all(zp.evaluate(f"__game.level({r}, {k})") == 0 for r in range(3) for k in range(5)), "곡선을 0으로 하면 모든 구간 난이도 0 (예전과 같음)")
            cut = copy.deepcopy(DATA); cut["rules"]["difficulty"].update(max=0.3, steer=1.2)
            cp, _ = open_page(b, cut)
            check(cp.evaluate("__game.level(2, 4)") == 0.3 and cp.evaluate("__game.diff().steer") == 1.2, "최대치·핸들 예민함을 바꾸면 그대로 적용")
            old = copy.deepcopy(DATA); del old["rules"]["difficulty"]
            op, oerr = open_page(b, old)
            check(op.evaluate("__game.diff()") == DATA["rules"]["difficulty"] and not oerr, "difficulty 칸이 없는 예전 파일도 기본값으로 동작")
            o2 = copy.deepcopy(DATA); o2["rules"]["difficulty"] = {"perRegion": 1}
            p2, _ = open_page(b, o2)
            check(p2.evaluate("__game.diff().perRegion") == 1 and p2.evaluate("__game.diff().steer") == DATA["rules"]["difficulty"]["steer"], "일부 칸만 있어도 나머지는 기본값")

            print("\n[5] 1-1을 실제 키 입력 봇으로 완주 (↑ 누르고 도로 가운데 유지, 니트로 사용)")
            page.evaluate("__game.menu()"); page.evaluate("__game.intro(0)")
            d0 = page.evaluate("__game.stageDiff()")
            page.click("[data-act=go]"); page.wait_for_function("__game.drive().count <= 0")
            page.keyboard.down("ArrowUp")
            held, t0 = None, time.time()
            while page.evaluate("__game.state") == "play" and time.time() - t0 < 150:
                page.wait_for_timeout(50)
                x = page.evaluate("__game.drive()")
                if not x: break
                want = "ArrowLeft" if x["x"] > 1.2 else "ArrowRight" if x["x"] < -1.2 else None
                if want != held:
                    if held: page.keyboard.up(held)
                    if want: page.keyboard.down(want)
                    held = want
                page.keyboard.down("Space") if x["n"] > 30 else page.keyboard.up("Space")
            for k in ["ArrowUp", "Space", "ArrowLeft", "ArrowRight"]: page.keyboard.up(k)
            page.wait_for_function("__game.last()", timeout=20000)
            last = page.evaluate("__game.last()")
            print(f"  1-1 난이도 {d0['d']:.2f} (조작 {d0['dh']:.2f}) → 결과 {'통과' if last['ok'] else '실패'} ★{last['stars']}")
            check(last["ok"], "1-1은 간단한 봇도 완주(통과)")
            check(not errors, f"오류 없음 {errors[:2]}")

            print("\n[6] 편집기: 난이도 곡선 카드와 미리 보기 표")
            ed = b.new_context(viewport={"width": 1366, "height": 900}).new_page()
            eerr = []; ed.on("pageerror", lambda e: eerr.append(str(e)))
            ed.goto(f"http://localhost:{PORT}/editor/"); ed.wait_for_selector("#view .card, #view .cgrid")
            ed.evaluate("localStorage.removeItem('car-editor-draft')"); ed.reload(); ed.wait_for_selector("#view .card, #view .cgrid")
            ed.click('[data-a=tab][data-p="price"]')
            rows = ed.locator("#diffTbl tbody tr").count()
            check(ed.is_visible("text=난이도 곡선") and rows == len(page.evaluate("__game.all()")), f"레벨업·돌파 탭에 난이도 곡선 카드 + 구간별 표 ({rows}줄)")
            last0 = ed.inner_text("#diffTbl tbody tr:last-child")
            ed.fill('input[type=number][data-p="rules.difficulty.perRegion"]', "100")  # allowed range is 0~3
            dr = ed.evaluate("JSON.parse(localStorage.getItem('car-editor-draft'))")
            check(dr["rules"]["difficulty"]["perRegion"] == 100 and ed.inner_text("#diffTbl tbody tr:last-child") != last0, "값을 바꾸면 초안에 저장되고 표가 바로 바뀜")
            ed.click('[data-a=tab][data-p="publish"]')
            check("난이도 곡선" in ed.inner_text("#view"), "범위를 넘는 값은 게시 전 검사에서 막힘")
            check(not eerr, f"편집기 오류 없음 {eerr[:2]}")
            b.close()
    finally:
        if srv: srv.terminate()
    print(f"\n{'모두 통과' if not fails else f'실패 {len(fails)}개'}")
    sys.exit(1 if fails else 0)


main()
