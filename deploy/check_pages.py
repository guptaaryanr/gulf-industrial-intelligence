"""Reject unexpected output, private fields, incomplete evidence and off-list links."""
import base64
import hashlib
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit


def require(condition):
    if not condition:
        raise ValueError('Unsafe or incomplete public build')


def check(directory):
    file = directory / 'index.html'
    require(not directory.is_symlink() and list(directory.iterdir()) == [file] and file.is_file()
            and not file.is_symlink() and file.stat().st_size < 3_000_000)
    page = file.read_text(encoding='utf-8')
    return checked_payload(page)


def checked_payload(page):
    require(len(page.encode('utf-8')) < 3_000_000)
    require('<body class="briefing" data-pages>' in page and "connect-src 'none'" in page)
    require(page.count('<script') == 2 and '<script src' not in page)
    match = re.search(r'<script type="application/json" id="edition-data">(.*?)</script><script>(.*?)</script>', page, re.S)
    require(match)
    digest = base64.b64encode(hashlib.sha256(match[2].encode()).digest()).decode()
    require("script-src 'sha256-" + digest + "'" in page)
    payload = json.loads(match[1])
    require(payload.keys() == set('edition date checked missing cards notices brief events'.split()))
    require(payload['edition'] == 'open-sources-v1' and
            datetime.fromisoformat(payload['checked']).date() == date.fromisoformat(payload['date']))
    require(all(re.fullmatch(r'Oman page [12]|Power inventory|LNG inventory|World Bank|Crossref \(partial\)', v)
                for v in payload['missing']))
    require(payload['cards'] and (payload['brief'] or payload['notices']))
    ids = set()
    for r in payload['cards']:
        require(r.keys() <= set(('id title country project sector event_date published retrieved source_group url product fact '
                'publisher entities limits milestones relationship rights primary language confidence locator').split()))
        require(r['rights'] in {'open-data','metadata-only'} and re.fullmatch(r'[a-zA-Z0-9_-]{2,80}',r['id']))
        require(r['id'] not in ids)
        if r['retrieved'] != payload['checked']:
            inventories = {'GEM':'LNG inventory','WRI':'Power inventory','WDI':'World Bank'}
            require((r['source_group'] == 'SPE / Crossref' and r['rights'] == 'metadata-only')
                    or inventories.get(r['source_group']) in payload['missing'])
            require(datetime.fromisoformat(r['retrieved']) < datetime.fromisoformat(payload['checked']))
        ids.add(r['id'])
        u = urlsplit(r['url'])
        require(u.scheme == 'https' and u.netloc == {'WRI':'www.wri.org', 'GEM':'lngatlas.org',
                'SPE / Crossref':'doi.org', 'WDI':'api.worldbank.org'}[r['source_group']])
        require(not u.fragment and (not u.query or
                r['source_group']=='WDI' and re.fullmatch(r'source=2&date=2016%3A\d{4}&format=json&per_page=1000',u.query)))
        require(all(isinstance(item, str) for item in r['entities']+r.get('relationship', [])))
        require(all(isinstance(pair, list) and len(pair)==2 and all(isinstance(v,str) for v in pair)
                    for pair in r.get('milestones', [])))
    for section, fields in [('brief','id title finding check stop ids issued'),('events','id project country finding limits ids issued')]:
        for b in payload[section]:
            require(b.keys()==set(fields.split()) and b['ids'] and set(b['ids'])<=ids)
    for n in payload['notices']:
        require(n.keys()==set('id ref buyer title country dates url checked stale changed caution'.split()))
        require(n['country']=='OM' and n['dates'].keys()=={'Documents','Submission'} and n['checked']==payload['checked'])
        require(n['url'] in ['https://etendering.tenderboard.gov.om/product/publicDash?CTRL_STRDIRECTION=LTR&viewFlag=NewTenders'+suffix
                              for suffix in ('','&pageNo=2')])
    raw = json.dumps(payload, ensure_ascii=False)
    require(not re.search(r'(?i)@|-----BEGIN |github_pat_|gh[pousr]_|trycloudflare\.com|GII_\w+_KEY|/home/|/mnt/|\.sqlite',raw))
    print('Checked single-page output and all source links.')
    return payload


if __name__ == '__main__':
    check(Path(sys.argv[1]))
