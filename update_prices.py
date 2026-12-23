#!/usr/bin/env python3
"""KAMIS 소매가격(전국 평균)을 읽어 prices.json을 갱신한다. 표준 라이브러리만 사용."""
import json, os, re, sys, time, urllib.parse, urllib.request
from datetime import date, timedelta

# 재료: (카테고리, 품목코드, 종류코드, 표시 규격)
ITEMS = {
 '무':('200','231','','무/전체/상품'), '배추':('200','211','','배추/전체/상품'),
 '양파':('200','245','','양파/전체/상품'), '대파':('200','246','','파/대파/상품'),
 '브로콜리':('200','280','','브로콜리(국산)/상품'), '당근':('200','232','','당근/무세척(국산)/상품'),
 '시금치':('200','213','','시금치/상품'), '고등어':('600','611','05','고등어/국산(냉장)/大'),
 '굴':('600','644','','굴/국산(냉장)'), '꼬막':('600','665','','꼬막/국산(새꼬막)'),
 '마늘':('200','258','','깐마늘(국산)/상품'), '미나리':('200','252','','미나리/상품'),
 '삼치':('600','616','','삼치/국산(냉장)/大'), '새송이':('300','317','','새송이버섯/상품'),
 '애호박':('200','224','','호박/애호박/상품'), '오이':('200','223','','오이/가시계통/상품'),
 '파프리카':('200','256','','파프리카/상품'),
 '양배추':('200','212','','양배추/전체/상품'), '마른미역':('600','642','','마른미역'),
 '느타리버섯':('300','315','','느타리버섯'), '전어':('600','663','','전어'), '고구마':('100','151','','고구마'),
 '열무':('200','233','','열무'), '레몬':('400','424','','레몬'),
}
URL = ("https://www.kamis.or.kr/customer/price/retail/item.do?action=priceinfo&regday={d}"
       "&itemcategorycode={c}&itemcode={i}&kindcode={k}&productrankcode=0&convert_kg_yn=N")
TAG = re.compile(r'<[^>]+>')
def clean(s): return re.sub(r'\s+', ' ', TAG.sub(' ', s)).strip()

def fetch(c, i, k, d):
    req = urllib.request.Request(URL.format(d=d, c=c, i=i, k=k), headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode('utf-8', 'ignore')

def parse(html):
    text = clean(html)
    unit = re.search(r'\(소매가격 - 품목별\).*?단위 : (\S+)', text)
    # 헤더의 날짜: "3일전 12/18 4일전 12/17 ..."
    dates = re.findall(r'(\d+)일전 (\d{1,2}/\d{1,2})', text)
    m = re.search(r'<tr[^>]*>\s*<t[hd][^>]*>\s*평균\s*</t[hd]>(.*?)</tr>', html, re.S)
    if not (unit and m and dates): return None
    vals = [clean(x) for x in re.findall(r'<td[^>]*>(.*?)</td>', m.group(1), re.S)]
    for v, (_, dt) in zip(vals, dates):
        n = re.sub(r'[^\d]', '', v)
        if n: return unit.group(1), int(n), dt
    return None

# 축산물: KAMIS 공식 Open API(자료는 축산물품질평가원). 인증키는 환경변수로만 받고 출력하지 않는다.
# 재료: (품목코드, 품종코드, 등급 우선순위, 표시 규격). 우둔·안심은 조사 품목에 없어 우둔만 가까운 설도로 대신한다.
MEAT = {
 '달걀':('9903','23',('일반','등급'),'계란/특란30구'),
 '닭':('9901','03',(),'닭/육계10호'),
 '닭가슴살':('9901','06',(),'닭/가슴살'),
 '소고기 우둔':('4301','36',('1등급','1+'),'소/설도(우둔 대신)'),
}
API = 'https://www.kamis.or.kr/service/price/xml.do?'

def parse_api(payload, today):
    """dailyPriceByCategoryList(json) 응답 → {재료: {unit, won, src, date}}"""
    data = payload.get('data')
    rows = data.get('item') if isinstance(data, dict) else None
    out = {}
    if not isinstance(rows, list): return out
    for name, (item, kind, ranks, spec) in MEAT.items():
        found = [r for r in rows if isinstance(r, dict)
                 and str(r.get('item_code', r.get('itemcode'))) == item
                 and str(r.get('kind_code', r.get('kindcode'))) == kind]
        order = lambda r: next((n for n, k in enumerate(ranks) if str(r.get('rank', '')).startswith(k)), len(ranks))
        for r in sorted(found, key=order):
            got = None
            for n in range(1, 5):  # 당일, 1일전, 1주일전, 2주일전
                won = re.sub(r'[^\d]', '', str(r.get(f'dpr{n}', '')))
                day = re.search(r'\d{1,2}/\d{1,2}', str(r.get(f'day{n}', '')))
                if won and int(won) > 0: got = (int(won), day.group(0) if day else f'{today.month}/{today.day}'); break
            unit = re.sub(r'\s', '', str(r.get('unit', ''))).replace('구', '개')
            if got and re.fullmatch(r'\d+(kg|g|개|마리)', unit):
                out[name] = {'unit': unit, 'won': got[0], 'src': spec, 'date': got[1]}
                break
    return out

def meat_prices(today):
    key, cid = os.environ.get('KAMIS_CERT_KEY'), os.environ.get('KAMIS_CERT_ID')
    if not (key and cid):
        print('meat: KAMIS 인증키 없음, 건너뜀'); return {}
    q = urllib.parse.urlencode({'action': 'dailyPriceByCategoryList', 'p_product_cls_code': '01',
        'p_item_category_code': '500', 'p_regday': today.isoformat(), 'p_convert_kg_yn': 'N',
        'p_cert_key': key, 'p_cert_id': cid, 'p_returntype': 'json'})
    try:
        with urllib.request.urlopen(API + q, timeout=40) as r:
            payload = json.loads(r.read().decode('utf-8', 'ignore'))
        got = parse_api(payload, today)
    except Exception as e:  # 주소에 키가 들어 있어 오류 종류만 남긴다
        print('meat: 조회 실패', type(e).__name__, file=sys.stderr); return {}
    if not got:
        data = payload.get('data')
        code = data.get('error_code') if isinstance(data, dict) else data
        print('meat: 가져온 품목 없음, 응답 코드', str(code)[:40], file=sys.stderr)
    else:
        print('meat:', len(got), '/', len(MEAT), '품목')
    return got

def main():
    today = date.today()
    items, dts = {}, []
    for name, (c, i, k, spec) in ITEMS.items():
        got = None
        for attempt in range(3):
            try:
                got = parse(fetch(c, i, k, today.isoformat())); break
            except Exception as e:
                print('retry', name, e, file=sys.stderr); time.sleep(3)
        if not got: print('SKIP', name, file=sys.stderr); continue
        unit, won, dt = got
        items[name] = {'unit': unit, 'won': won, 'src': spec, 'date': dt}
        dts.append(dt)
        time.sleep(1)
    if len(items) < len(ITEMS) // 2:
        print('too few items, keeping old file', file=sys.stderr); sys.exit(1)
    items.update(meat_prices(today))
    mm, dd = max(map(lambda s: tuple(map(int, s.split('/'))), dts))
    year = today.year if (mm, dd) <= (today.month, today.day) else today.year - 1
    out = {'priceDate': f'{year}-{mm:02d}-{dd:02d}', 'fetched': today.isoformat(), 'items': items}
    json.dump(out, open('prices.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('updated', len(items), 'items, date', out['priceDate'])

if __name__ == '__main__': main()
