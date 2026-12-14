"""Public-only build. No database, local configuration, workbook or previous export as input."""
import argparse
import csv
import hashlib
import io
import re
import time

from requests.exceptions import ConnectionError as NetworkError, Timeout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import portable
from .acquisition import sources, tenders
from .acquisition.fetch import fetch
MARKETS = {sources.CC[iso]: name for iso, name in sources.ISO.items()}

POWER = ('https://raw.githubusercontent.com/wri/global-power-plant-database/'
         '7a91cfbb2a4e272597acbc00506d61fc1ec73b3d/output_database/global_power_plant_database.csv')
POWER_DIGEST = '4b1f93e0fd93664f18684d9b05d0a52ed9658c6a8cf0d21ff2520791379ba7fc'
POWER_SOURCE = 'https://www.wri.org/research/global-database-power-plants'
LNG = 'https://lngatlas.org/data/units.csv'
CALENDARS = (tenders.OMAN, tenders.OMAN + '&pageNo=2')
CARD_FIELDS = set(('id title country project sector product event_date published retrieved source_group url '
                   'fact publisher entities limits milestones relationship rights').split()) | {'primary', 'confidence', 'language', 'locator'}
PUBLIC = 'open-sources-v1'


def ident(*parts):
    return hashlib.sha256('\0'.join(parts).encode()).hexdigest()[:20]


def text(value, limit=240):
    value = ' '.join(value.split())
    if not value or len(value) > limit or re.search(r'[@<>]|://|(?:\+?\d[\s.-]*){10}', value):
        raise ValueError('Unexpected metadata')
    return value


def csv_rows(raw):
    return csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))


def power(raw, stamp):
    if hashlib.sha256(raw).hexdigest() != POWER_DIGEST:
        raise ValueError('Unexpected power dataset version')
    for r in csv_rows(raw):
        if r['country'] not in sources.CC:
            continue
        name = text(r['name'])
        year = r['commissioning_year'].split('.')[0]
        if not re.fullmatch(r'(19|20)\d\d', year) or year > '2021':
            year = ''
        owners = [text(n) for n in re.split(r'  +', r['owner'].strip()) if n.strip()]
        info = f"The 2021 inventory lists {float(r['capacity_mw']):,.1f} MW of {text(r['primary_fuel']).lower()} capacity."
        row = dict(id='wri-' + ident(r['gppd_idnr']), title=name, project=name, sector='Power',
                   country=sources.CC[r['country']], source_group='WRI', publisher='WRI · Global Power Plant Database v1.3.0',
                   fact=info, event_date=year, published='2021', retrieved=stamp, url=POWER_SOURCE,
                   entities=owners, locator=text(r['gppd_idnr']), rights='open-data',
                   limits='Historical inventory. Confirm ownership, operating status and procurement with the operator.')
        if year:
            row['milestones'] = [[year, 'Commissioning year in the 2021 inventory']]
        if len(owners) == 1:
            row['relationship'] = [owners[0], 'listed as owner of', name]
        yield row


def terminals(raw, stamp):
    for r in csv_rows(raw):
        country = r['country_iso']
        if country not in MARKETS:
            continue
        if not re.fullmatch('https://lngatlas.org/terminal/[a-z0-9-]+/', r['url']):
            raise ValueError('Unexpected asset URL')
        name, unit = text(r['terminal_name']), text(r['unit_name'] or 'Terminal')
        release = text(r['data_source']).split(', ')[-1]
        published = datetime.strptime(release, '%B %Y').strftime('%Y-%m')
        status = text(r['status'])
        dates = [[r[k], label] for k, label in [('fid_year', 'Investment decision'),
                 ('construction_year', 'Construction start'), ('start_year', 'Start of operations')]
                 if re.fullmatch(r'(19|20)\d\d', r[k]) and r[k] <= published[:4]]
        fact = f'{release} inventory status for {unit} at {name} was “{status}”.'
        yield dict(in_construction=status=='construction', id='lng-' + ident(name, unit), title=name + ' · ' + unit, project=name,
                   country=country, source_group='GEM', publisher='Global Energy Monitor via LNG Atlas',
                   fact=fact, sector='LNG', entities=[], published=published, retrieved=stamp,
                   locator=unit, url=r['url'], rights='open-data', milestones=dates,
                   limits='Historical status only. Check later milestones, delays and contract awards.')


def calendar(raw, url, stamp, today):
    for n in tenders.oman(raw.decode('utf-8')):
        if n['dates']['Submission'] < today or n['dates']['Submission'][:4] > str(int(today[:4])+2):
            continue
        # Display only procurement metadata. Leave terms and eligibility on the buyer site.
        title = text(n['title'], 280)
        buyer = text(n['buyer'], 160)
        yield dict(id=ident('OM', n['ref']), ref=text(n['ref']), buyer=buyer, title=title, country='OM',
                   dates=n['dates'], url=url, checked=stamp, stale=False, changed=None, caution=False)


def collect():
    now = datetime.now(timezone.utc)
    stamp = now.isoformat(timespec='seconds')
    today = now.astimezone(ZoneInfo('Asia/Muscat')).date().isoformat()
    urls = sources.routes((now.date() - timedelta(days=180)).isoformat())
    urls['wb'] = sources.routes('2016-01-01')['wb']
    cards, notices, missing = {}, {}, []

    def pull(label, url, parse):
        try:
            try:
                raw = fetch(url)
            except (NetworkError, Timeout):
                if url not in (LNG, POWER):
                    raise
                time.sleep(2)
                raw = fetch(url)
            rows = list(parse(raw))
            if len(rows) > 500:
                raise ValueError('Unexpected result size')
            return rows
        except Exception as error:
            print(label, 'unavailable', type(error).__name__, flush=True)
            missing.append(label)
            return []

    def add(rows):
        for row in rows:
            public = {k: row[k] for k in CARD_FIELDS if k in row}
            public.update(primary=False, confidence='medium', language='en')
            if not portable.source_url(public['url']):
                raise ValueError('Unexpected link')
            if public['country'] not in MARKETS or public['rights'] not in ('open-data', 'metadata-only'):
                raise ValueError('Unexpected record scope')
            if (not public['title'] or not public['fact'] or not public['publisher'] or not public['limits']
                    or public.get('published','') > stamp[:10] or public.get('event_date','') > stamp[:10]):
                raise ValueError('Incomplete or future source')
            if public['id'] in cards and cards[public['id']] != public:
                raise ValueError('Identity collision')
            cards[public['id']] = public

    for i, url in enumerate(CALENDARS):
        if i:
            time.sleep(2)
        rows = pull(f'Oman page {i+1}', url, lambda raw: calendar(raw, url, stamp, today))
        for n in rows:
            prior = notices.setdefault(n['id'], n)
            if prior['dates'] != n['dates']:
                prior['caution'] = True
        if not i and missing:
            missing.append('Oman page 2')
            break
    add(pull('Power inventory', POWER, lambda raw: power(raw, stamp)))
    inventory = pull('LNG inventory', LNG, lambda raw: terminals(raw, stamp))
    add(inventory)
    indicators = pull('World Bank', urls['wb'], lambda raw: sources.parse('wb', raw, urls['wb'], stamp))
    add(indicators)
    for country in MARKETS:
        url = urls[country]
        rows = pull('Crossref ' + country, url, lambda raw: sources.parse(country, raw, url, stamp))
        if 'Crossref ' + country in missing:
            missing[-1] = 'Crossref (partial)'
            break
        add(sorted((r for r in rows if r['published'] <= stamp[:10] and
                    not re.search(r'[@<>]|://', r['title'])), key=lambda r:r['published'], reverse=True)[:10])
        time.sleep(1)
    if not cards or not (indicators or notices or any(r['source_group']=='SPE / Crossref' for r in cards.values())):
        raise ValueError('No current collection succeeded. Keep the previous edition.')

    ordered = sorted(notices.values(), key=lambda n:(n['dates']['Documents'], n['ref']))
    brief, projects = [], []
    for row in indicators:
        # Compare only consecutive observations and show their actual years.
        (a, x), (b, y) = row['series'][-2:]
        if x <= 0 or int(b) != int(a) + 1:
            continue
        delta = (y / x - 1) * 100
        market = MARKETS[row['country']]
        cards[row['id']]['fact'] = f'{market} manufacturing value added was {x/1e9:.3f} billion in {a} and {y/1e9:.3f} billion in {b} (constant 2015 USD).'
        brief.append(dict(id='market-' + row['country'], title=f'{market} · manufacturing {delta:+.1f}% in {b}',
                          finding=f'World Bank figures show a change from {x/1e9:.2f} billion in {a} to {y/1e9:.2f} billion in {b}, in constant 2015 US dollars.',
                          check='Compare sector output with current buyer notices before prioritising this market.',
                          stop='A national trend cannot establish a buyer’s demand.', ids=[row['id']], issued=stamp[:10],
                          change=abs(delta), end=b))
    brief.sort(key=lambda b: (b['end'], b['change']), reverse=True)
    brief = brief[:2]
    for b in brief:
        del b['change'], b['end']
    papers = sorted((r for r in cards.values() if r['source_group']=='SPE / Crossref'),
                    key=lambda r:r['published'], reverse=True)
    if papers:
        r = papers[0]
        brief.insert(0, dict(id='paper-' + r['id'], title=r['title'], finding='Technical paper indexed for ' +
                   MARKETS[r['country']] + ' · ' + r['published'] + '.',
                   check='Check the paper’s operating conditions and reported results.',
                   stop='A publication alone does not show current purchasing intent.', ids=[r['id']], issued=stamp[:10]))
    for r in inventory:
        if r['in_construction']:
            projects.append(dict(id='asset-' + r['id'], project=r['title'], country=r['country'],
                            finding=r['fact'], limits=r['limits'], ids=[r['id']], issued=r['published']))
    if not brief and not ordered:
        raise ValueError('Missing briefing and calendars')
    return dict(edition=PUBLIC, date=stamp[:10], checked=stamp, missing=missing, cards=list(cards.values()),
                notices=ordered, brief=brief, events=projects)


def carry_forward(data, prior):
    """Only the previously checked public edition may supply history. Never revive old deadlines."""
    if datetime.fromisoformat(prior['checked']) > datetime.fromisoformat(data['checked']):
        raise ValueError('Previous edition is newer')
    seen = {r['id'] for r in data['cards']}
    inventories = {'GEM':'LNG inventory','WRI':'Power inventory','WDI':'World Bank'}
    for r in prior['cards']:
        if r['id'] not in seen and inventories.get(r['source_group']) in data['missing']:
            data['cards'].append(r)  # preserve original check and publication dates
    older = [r for r in prior['cards'] if r['source_group'] == 'SPE / Crossref'
             and r['rights'] == 'metadata-only' and r['id'] not in seen]
    older.sort(key=lambda r: (r['published'], r['retrieved']), reverse=True)
    data['cards'].extend(older[:1000])
    previous = {n['id']: n for n in prior['notices']}
    for notice in data['notices']:
        last = previous.get(notice['id'])
        if last:
            notice['changed'] = data['date'] if last['dates'] != notice['dates'] else last['changed']


def build(directory, previous_pages=False):
    data = collect()
    if previous_pages:
        from deploy.check_pages import checked_payload
        previous = fetch('https://guptaaryanr.github.io/gulf-industrial-intelligence/')
        carry_forward(data, checked_payload(previous.decode('utf8')))
    page = portable.standalone(data)
    directory.mkdir(parents=True, exist_ok=False)
    (directory/'index.html').write_text(page, encoding='utf8')
    print('Public edition',data['date'],len(data['cards']),'sources',len(data['notices']),'notices',
          len(data['missing']),'unavailable routes')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path)
    cli.add_argument('--previous-pages', action='store_true')
    args = cli.parse_args()
    build(args.directory, args.previous_pages)
