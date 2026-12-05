"""구글 로그인·클라우드 저장: 진짜 파이어베이스 대신 가짜 모듈로 동기화 규칙만 확인."""
import json, threading, functools, http.server, os, sys
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT = os.path.join(os.environ['LOCALAPPDATA'], 'Temp', 'playwright-mcp', 'car-roguelike', '로그인')
os.makedirs(SHOT, exist_ok=True)

FAKE = {
    'app': 'export const initializeApp = () => ({});',
    'auth': '''let cb; const A = {};
export const getAuth = () => A;
export class GoogleAuthProvider {}
export const onAuthStateChanged = (a, f) => { cb = f; f(null); };
export const signInWithPopup = async () => { if (!localStorage.getItem('no-popup')) cb({ uid: 'u1' }); };
export const signOut = async () => cb(null);''',
    'firestore-lite': '''const get = () => JSON.parse(localStorage.getItem('fake-cloud') || 'null');
export const getFirestore = () => ({});
export const doc = (db, ...p) => p.join('/');
export const getDoc = async () => ({ exists: () => !!get(), data: get });
export const setDoc = async (r, v) => localStorage.setItem(r.startsWith('ranks') ? 'fake-rank' : 'fake-cloud', JSON.stringify(v));
export const collection = () => 0; export const orderBy = () => 0; export const limit = () => 0; export const query = () => 0;
export const getDocs = async () => ({ docs: [{ id: 'u2', data: () => ({ name: '<img src=x onerror=window.xss=1>', t: 31.5 }) }] });''',
}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/'
n = 0


def check(ok, name):
    global n
    assert ok, name
    n += 1


with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', args=['--use-angle=d3d11', '--enable-webgl', '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader'])
    pg = b.new_page(viewport={'width': 844, 'height': 390})
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.route('https://www.gstatic.com/firebasejs/**', lambda r: r.fulfill(
        content_type='text/javascript', headers={'Access-Control-Allow-Origin': '*'},
        body=FAKE[r.request.url.split('firebase-')[-1][:-3]]))
    login = pg.locator('[data-act="login"]')
    ls = lambda k: json.loads(pg.evaluate(f"localStorage.getItem('{k}')") or 'null')

    def open_():
        pg.goto(URL + '?gate')
        pg.wait_for_function("window.__game && window.__game.state === 'title'")
        pg.wait_for_timeout(800)

    open_()
    check(login.inner_text() == '구글 로그인', '타이틀에 로그인 버튼')
    pg.screenshot(path=os.path.join(SHOT, '타이틀.png'))
    check(ls('fake-cloud') is None, '로그인 전에는 업로드 없음')
    pg.evaluate("localStorage.setItem('no-popup', '1')")
    pg.click('[data-act="menu"]')
    pg.wait_for_timeout(500)
    check(pg.evaluate("window.__game.state") == 'title', '로그인 전에는 시작 불가')
    pg.evaluate("localStorage.removeItem('no-popup')")
    login.click()
    pg.wait_for_timeout(800)
    check(ls('fake-cloud') is not None and ls('pokju-cloud-v1')['uid'] == 'u1', '첫 로그인: 이 기기 기록 업로드')
    check('로그아웃' in login.inner_text(), '버튼이 로그아웃으로 바뀜')
    pg.click('[data-act="menu"]')
    pg.wait_for_timeout(2800)  # 매일 보상 저장 -> 2초 뒤 업로드
    check(json.loads(ls('fake-cloud')['save'])['coins'] == ls('pokju-garage-v2')['coins'], '저장하면 계정에도 반영')
    pg.screenshot(path=os.path.join(SHOT, '메뉴.png'))

    login.click()  # 로그아웃
    pg.wait_for_timeout(600)
    check(pg.evaluate("window.__game.state") == 'title', '로그아웃하면 타이틀로')

    login.click()  # 다시 로그인해서 순위표 확인
    pg.wait_for_timeout(800)
    pg.click('[data-act="menu"]')
    pg.click('[data-act="rank"]')
    pg.wait_for_timeout(500)
    check('31.50초' in pg.inner_text('[data-rank]'), '순위표 표시')
    check(pg.evaluate("!window.xss && !document.querySelector('[data-rank] img')"), '남의 별명은 글자로만 표시')

    # 새 기기: 기록 없는 기기에서 로그인하면 계정 기록을 가져온다
    cloud = ls('fake-cloud')
    s = json.loads(cloud['save'])
    s['coins'] = 4321
    s['stars'] = {'0-0': 3}
    cloud = {'save': json.dumps(s), 'updated': cloud['updated'] + 1}
    pg.evaluate("c => { localStorage.clear(); localStorage.setItem('fake-cloud', c) }", json.dumps(cloud))
    open_()
    login.click()
    pg.wait_for_timeout(800)
    check(ls('pokju-garage-v2')['coins'] == 4321, '새 기기: 계정 기록 불러오기')

    # 둘 다 진행 기록이 있으면 물어보고, 취소하면 이 기기 기록으로 덮어쓴다
    local = dict(s, coins=777)
    pg.evaluate("v => { localStorage.setItem('pokju-garage-v2', v); localStorage.removeItem('pokju-cloud-v1') }", json.dumps(local))
    asked = []
    pg.on('dialog', lambda d: (asked.append(d.message), d.dismiss()))
    open_()
    login.click()
    pg.wait_for_timeout(800)
    check(len(asked) == 1 and json.loads(ls('fake-cloud')['save'])['coins'] == 777, '충돌: 물어보고 취소=덮어쓰기')

    # 계정 데이터가 깨졌으면 기기 기록을 지키고 업로드하지 않는다
    pg.evaluate("() => { localStorage.setItem('fake-cloud', JSON.stringify({save: '{oops', updated: 1})) }")
    open_()
    login.click()
    pg.wait_for_timeout(800)
    check(ls('pokju-garage-v2')['coins'] == 777 and ls('fake-cloud')['save'] == '{oops', '깨진 계정 데이터: 아무것도 덮어쓰지 않음')
    check(not errs, f'페이지 오류 없음 {errs}')
    b.close()
srv.shutdown()
print(f'로그인 시험 {n}개 통과')
