#!/usr/bin/env python3
"""push 전에 돌리는 점검. 사용법: python check.py  (문제가 있으면 종료 코드 1). 표준 라이브러리 + git, node(있으면)."""
import json, os, re, shutil, subprocess, sys, tempfile

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
errors = []
def bad(msg): errors.append(msg)
def read(p):
    with open(p, encoding='utf-8') as f: return f.read()
def load(p):
    try: return json.loads(read(p))
    except Exception as e: bad(f'{p}: 읽을 수 없음 ({e})'); return {}

def strings(o):
    if isinstance(o, dict):
        for k, v in o.items(): yield k; yield from strings(v)
    elif isinstance(o, list):
        for v in o: yield from strings(v)
    elif isinstance(o, str): yield o

menus, prices, manifest = load('menus.json'), load('prices.json'), load('manifest.json')

# 1. 메뉴 데이터
count = 0
for season, v in menus.get('seasons', {}).items():
    for wi, week in enumerate(v.get('weeks') or [v.get('days', [])]):
        if len(week) != 7: bad(f'{season} {wi+1}주차: 요일이 {len(week)}개')
        for day in week:
            if len(day['menus']) != 3: bad(f"{season} {wi+1}주차 {day['day']}: 메뉴가 {len(day['menus'])}개")
            for m in day['menus']:
                count += 1
                where = f"{season} {wi+1}주차 {day['day']} {m.get('name','?')}"
                for key in ('name', 'ing', 'amts', 'steps', 'warn', 'level', 'minutes', 'url'):
                    if not m.get(key): bad(f'{where}: {key} 없음')
                amt = {a[0] for a in m.get('amts', [])}
                for i in m.get('ing', []):
                    if i not in amt: bad(f'{where}: {i} 분량 없음')
                img = m.get('img')
                if img and not (re.fullmatch(r'images/[\w.-]+\.jpg', img) and os.path.isfile(img)):
                    bad(f'{where}: 사진 파일 없음 또는 잘못된 경로 ({img})')
                for key in ('url', 'vlink'):
                    if m.get(key) and not m[key].startswith('https://'): bad(f'{where}: {key}가 https 주소가 아님')
if not count: bad('menus.json: 메뉴가 없음')

# 2. 화면에서 지워지는 글자가 데이터에 있으면 내용이 달라지므로 알린다
for name, data in (('menus.json', menus), ('prices.json', prices)):
    for s in strings(data):
        if re.search(r'[<>"\'`\\]', s): bad(f'{name}: 사용할 수 없는 글자(< > 따옴표 역슬래시): {s[:60]}')

# 3. 가격
for k, v in prices.get('items', {}).items():
    if not (isinstance(v.get('won'), int) and v['won'] > 0 and v.get('unit')): bad(f'prices.json: {k} 값 이상')
if not prices.get('items'): bad('prices.json: 품목 없음')

# 4. 아이콘·저장 목록·보안 설정
for icon in manifest.get('icons', []):
    if not os.path.isfile(icon['src']): bad(f"manifest.json: 아이콘 없음 {icon['src']}")
page, sw = read('index.html'), read('sw.js')
for f in re.findall(r"'([\w./-]+\.(?:png|json))'", sw):
    if not os.path.isfile(f): bad(f'sw.js: 파일 없음 {f}')
for f in re.findall(r'href="([\w.-]+\.(?:png|json))"', page):
    if not os.path.isfile(f): bad(f'index.html: 파일 없음 {f}')
if 'Content-Security-Policy' not in page: bad('index.html: CSP 설정이 없음')
if 'j=clean(j)' not in page: bad('index.html: 데이터 걸러내기(clean)가 없음')

# 5. 문법
node = shutil.which('node')
if node:
    scripts = ['\n'.join(re.findall(r'<script>(.*?)</script>', page, re.S)), sw]
    for label, code in zip(('index.html', 'sw.js'), scripts):
        with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as t: t.write(code)
        r = subprocess.run([node, '--check', t.name], capture_output=True, text=True, errors='replace')
        os.unlink(t.name)
        if r.returncode: bad(f'{label}: 문법 오류\n{r.stderr[:400]}')
else:
    print('참고: node가 없어 문법 검사는 건너뜀')

# 6. 공개 저장소에 올라가면 안 되는 것
ls = subprocess.run(['git', 'ls-files', '--cached', '--others', '--exclude-standard'], capture_output=True, text=True, encoding='utf-8')
if ls.returncode: bad('git 파일 목록을 읽을 수 없음')
secret = re.compile(r'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,}|sk-[A-Za-z0-9_-]{30,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}'
                    r'|-----BEGIN [A-Z ]*PRIVATE KEY|(?i:api[_-]?key|serviceKey|password|secret)["\']?\s*[:=]\s*["\'][^"\']{8,}')
mail = re.compile(r'[\w.+-]+@[\w-]+\.[\w.]+')
for f in ls.stdout.split('\n'):
    if not f or not os.path.isfile(f): continue
    if re.search(r'\.(m4a|mp3|wav|xlsx|docx|csv|env|pem|key)$', f, re.I) or (f.startswith('images/') and not f.endswith('.jpg')):
        bad(f'올리면 안 되는 파일 형식: {f}')
    if re.search(r'\.(html|js|json|py|yml|md|txt|svg)$', f) or f == '.gitignore':
        text = read(f)
        if secret.search(text): bad(f'{f}: 비밀 키로 보이는 값이 있음')
        for m in mail.findall(text):
            if not m.endswith('@users.noreply.github.com'): bad(f'{f}: 이메일 주소가 있음')

if errors:
    print(f'점검 실패: {len(errors)}건')
    for e in errors[:30]: print(' -', e)
    sys.exit(1)
print(f'점검 통과: 메뉴 {count}칸, 가격 {len(prices["items"])}개')
