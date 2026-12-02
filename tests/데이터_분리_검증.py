"""데이터 분리 전후 비교: python tests/데이터_분리_검증.py
처음 버전(커밋 d71c534, 수치가 코드 안에 있던 게임)과 지금 게임(data/game.json을 읽는 게임)을
같은 조건에서 돌려 능력치·카드·구간 배치·저장 데이터가 똑같은지 확인합니다."""
import json, os, socket, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD_COMMIT = "d71c534"
ARGS = ["--use-angle=d3d11", "--enable-webgl", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader"]
fails = []


def check(ok, what):
    print(("  ok   " if ok else "  FAIL ") + what)
    if not ok:
        fails.append(what)


def serve(port, cwd):
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", port)) == 0:
            return None
    p = subprocess.Popen([sys.executable, "-m", "http.server", str(port)], cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    return p


def old_copy():
    """The original game with the same test hooks the new one has (added only to this temp copy)."""
    src = subprocess.check_output(["git", "show", f"{OLD_COMMIT}:index.html"], cwd=ROOT).decode("utf-8")
    hook = ("window.__game = { key: () => KEY, stats: () => stats(), cardList: () => CARDS.map(c => ({ r: c.r, ic: c.ic, nm: c.nm, ds: c.ds })),"
            " applyCard: k => { CARDS[k].f(G.run.m, G.run); G.run.hp = Math.min(G.run.hp, stats().maxHp); },"
            " stage: () => G.stage && { L: G.stage.L, time: G.stage.time, obs: G.stage.obs.map(o => [o.type, +o.s.toFixed(3), +o.x.toFixed(3), o.dmg]), racers: G.stage.racers.map(r => +r.top.toFixed(4)) },")
    assert src.count("window.__game = {") == 1
    src = src.replace("window.__game = {", hook).replace("hp: G.run && G.run.hp,", "hp: G.run && G.run.hp, shield: G.run && G.run.shield,")
    d = tempfile.mkdtemp()
    open(os.path.join(d, "index.html"), "w", encoding="utf-8").write(src)
    return d


def same(a, b, tol=1e-9):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k], tol) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y, tol) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) <= tol * max(1, abs(a), abs(b))
    return a == b


SAVES = {
    "빈 저장": None,
    "깨진 저장": "{broken",
    "많이 진행한 저장": json.dumps({"parts": 321, "up": {"eng": 3, "body": 5, "tire": 1, "nitro": 2}, "best": 12, "skin": "gold",
                                 "skins": ["red", "blue", "taxi"], "items": ["steel", "turbo", "spike", "tuned"],
                                 "equip": {"front": "steel", "engine": "tuned", "wheel": "spike"}, "boss": [True, True, False]}),
    "장비 다른 조합": json.dumps({"parts": 5, "up": {"eng": 5, "body": 0, "tire": 5, "nitro": 5}, "best": 3, "skin": "frost",
                              "skins": ["red", "blue"], "items": ["ram", "magwheel", "turbo"],
                              "equip": {"front": "ram", "engine": "turbo", "wheel": "magwheel"}, "boss": [False, False, True]}),
}


def collect(page, url, save):
    page.goto(url)
    page.evaluate("s => { localStorage.clear(); if (s !== null) localStorage.setItem('pokju-garage-v1', s); }", save)
    page.reload(); page.wait_for_function("window.__game && window.__game.state === 'title'")
    g = lambda js: page.evaluate("window.__game." + js)
    out = {"key": g("key()"), "save": g("info()")["save"], "cards": g("cardList()"), "plans": {}, "stats": [], "stages": []}
    for seed in (1, 42, 777777):
        g(f"start({seed})"); out["plans"][seed] = g("info()")["plan"]
    for k in range(len(out["cards"])):
        g("start(1)"); g(f"applyCard({k})"); i = g("info()")
        out["stats"].append({"card": k, "stats": g("stats()"), "hp": i["hp"], "shield": i["shield"]})
    g("start(99)")
    for i in range(15):
        g(f"jump({i})"); out["stages"].append(g("stage()"))
    return out


if __name__ == "__main__":
    old_dir = old_copy()
    srv_new, srv_old = serve(8123, ROOT), serve(8124, old_dir)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(channel="chrome", args=ARGS)
            page = b.new_context(viewport={"width": 1366, "height": 768}).new_page()
            for name, save in SAVES.items():
                print(f"[{name}]")
                old = collect(page, "http://localhost:8124/index.html", save)
                new = collect(page, "http://localhost:8123/index.html", save)
                check(old["key"] == new["key"] == "pokju-garage-v1", "저장 키 같음 (pokju-garage-v1)")
                check(old["save"] == new["save"], "불러온 저장 데이터 같음")
                check(old["cards"] == new["cards"], f"카드 목록 같음 ({len(new['cards'])}장)")
                check(old["plans"] == new["plans"], "같은 씨앗이면 15구간 순서 같음")
                check(same(old["stats"], new["stats"]), "카드마다 적용 후 능력치·HP·방어막 같음")
                check(same(old["stages"], new["stages"]), "15구간 길이·제한시간·장애물 배치·경쟁차 속도 같음")
            b.close()
    finally:
        for s in (srv_new, srv_old):
            if s: s.terminate()
    print("\nFAILED: " + "; ".join(fails) if fails else "\nALL PASSED")
    sys.exit(1 if fails else 0)
