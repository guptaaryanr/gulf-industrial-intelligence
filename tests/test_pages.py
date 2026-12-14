"""Synthetic public feeds and the static briefing."""
import hashlib
import json
import os
import sqlite3

import pytest

from deploy.check_pages import check
from gii import pages, portable
import shutil


@pytest.fixture(scope='module')
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True, executable_path=shutil.which('chromium'))
        yield b
        b.close()


@pytest.fixture
def feeds(monkeypatch):
    inventory = (b'country,name,commissioning_year,owner,primary_fuel,capacity_mw,gppd_idnr,extra\n'
                 b'OMN,Example Power Plant,2007.0,Sample Utility,Gas,120,TEST100,NEVER_COPY\n')
    lng = (b'country_iso,terminal_name,unit_name,status,fid_year,construction_year,start_year,url,data_source\n'
           b'QA,Example LNG,Train 2,construction,2021,2023,,https://lngatlas.org/terminal/example/,'
           b'"Data: Test, September 2025"\n')
    wb = json.dumps([{'total':2},[{'countryiso3code':'OMN','value':12e9,'date':'2022'},
                                   {'countryiso3code':'OMN','value':13e9,'date':'2023'}]]).encode()
    oman = (b"""<tr><td>1</td><td>000/TEST</td><td onmouseover="Tip('Example solar project')">Test</td>"""
            b'<td>Example Agency</td><td>All</td><td>Open</td>'
            b'<td>Sales EndDate:12-01-2020-Bid Closing Date:20-01-2020</td></tr>')
    def fixed(url):
        if url == pages.POWER:
            return inventory
        if url == pages.LNG:
            return lng
        if url in pages.CALENDARS:
            return oman
        if url.startswith('https://api.worldbank.org/'):
            return wb
        if url.startswith('https://api.crossref.org/works?'):
            return b'{"message":{"items":[]}}'
        pytest.fail('Unexpected public source')
    monkeypatch.setattr(pages, 'fetch', fixed)
    monkeypatch.setattr(pages, 'POWER_DIGEST', hashlib.sha256(inventory).hexdigest())
    monkeypatch.setattr(pages.time, 'sleep', lambda _: None)
    return fixed


def test_public_only_build(tmp_path, feeds, monkeypatch):
    def forbidden(*a, **kw):
        pytest.fail('Attempted to use the local database or configuration')
    monkeypatch.setattr(sqlite3, 'connect', forbidden)
    monkeypatch.setenv('GII_DB', 'NEVER_COPY')
    monkeypatch.setenv('GII_OPENAI_KEY', 'NEVER_COPY')
    location = tmp_path/'site'
    pages.build(location)
    check(location)
    page = (location/'index.html').read_text()
    assert 'NEVER_COPY' not in page and 'Example Power Plant' in page
    assert 'Example solar project' not in page  # closed in 2020
    with pytest.raises(FileExistsError):
        pages.build(location)
    (location/'forbidden.txt').write_text('private')
    with pytest.raises(ValueError):
        check(location)


@pytest.mark.parametrize('attack', ['private', 'url', 'note', 'citation', 'script'])
def test_publish_guard(tmp_path, feeds, attack):
    data = pages.collect()
    if attack == 'private':
        data['extra'] = 'unexpected'
    elif attack == 'url':
        data['cards'][0]['url'] = 'https://example.org/?token=disallowed'
    elif attack == 'note':
        data['cards'][0]['note'] = 'private'
    elif attack == 'citation':
        data['brief'][0]['ids'] = ['absent']
    page = portable.standalone(data)
    if attack == 'script':
        page += '<script>unexpected()</script>'
    (tmp_path/'index.html').write_text(page)
    with pytest.raises(ValueError):
        check(tmp_path)


def test_failed_coverage_is_visible_and_total_failure_does_not_publish(feeds, monkeypatch, tmp_path):
    def down(url):
        raise TimeoutError()
    monkeypatch.setattr(pages, 'fetch', lambda url: down(url) if url in pages.CALENDARS else feeds(url))
    assert 'Oman page 1' in pages.collect()['missing']
    monkeypatch.setattr(pages, 'fetch', down)
    with pytest.raises(ValueError):
        pages.build(tmp_path/'missing')
    assert not (tmp_path/'missing').exists()


@pytest.mark.skipif(os.getenv('GII_LIVE_BROWSER')!='1', reason='Chromium integration')
@pytest.mark.parametrize('width', [360,1280])
def test_pages_browser(tmp_path, feeds, browser, width):
    dest = tmp_path/'gulf-industrial-intelligence'
    pages.build(dest)
    ctx = browser.new_context(offline=True, viewport={'width':width,'height':825}, is_mobile=width==360)
    try:
        p = ctx.new_page()
        failures = []
        p.on('pageerror', lambda e: failures.append(str(e)))
        p.on('request', lambda r: failures.append(r.url) if r.url.startswith('http') else None)
        p.goto((dest/'index.html').as_uri())
        assert p.locator('#mode').inner_text() == 'Public sources'
        assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert not p.locator('input[type=password],textarea').count()
        p.get_by_text('Ask', exact=True).click()
        box=p.get_by_label('Question')
        box.fill('Who operates Example Power Plant in Oman?')
        box.press('Enter')
        assert 'Example Power Plant' in p.locator('#screen').inner_text()
        assert 'Related evidence only' in p.locator('#screen').inner_text()
        box.fill('Who won tender T-001/2099?')
        box.press('Enter')
        assert 'No specific evidence' in p.locator('#screen').inner_text()
        assert 'T-001' not in p.evaluate('JSON.stringify(localStorage)')
        p.get_by_text('Explore', exact=True).click()
        p.get_by_label('Search', exact=True).fill('Sample Utility')
        p.get_by_label('Type', exact=True).select_option('Companies')
        p.locator('.result').first.click()
        assert 'Example Power Plant' in p.locator('dialog').inner_text()
        p.locator('dialog .save').click()
        p.locator('#back').click()
        p.get_by_text('Saved', exact=True).first.click()
        assert 'Sample Utility' in p.locator('#screen').inner_text() and not failures
    finally:
        ctx.close()


def test_previous_public_edition(feeds, tmp_path):
    from copy import deepcopy
    fixed = pages.collect()
    previous = deepcopy(fixed)
    previous['checked']='2025-09-03T00:00:00+00:00'
    paper=dict(previous['cards'][0], id='paper-100', source_group='SPE / Crossref',
               rights='metadata-only', retrieved=previous['checked'], url='https://doi.org/10.1000/abc')
    previous['cards'].append(paper)
    previous['notices']=[{'id':'no-longer-listed'}, {'id':'retained','dates':{'Documents':'2025-10-02'}}]
    fixed['notices']=[{'id':'retained','dates':{'Documents':'2025-10-03'}}]
    pages.carry_forward(fixed,previous)
    assert fixed['notices']==[{'id':'retained','dates':{'Documents':'2025-10-03'},'changed':fixed['date']}]
    fixed['notices']=[]
    pages.carry_forward(fixed,previous)
    assert fixed['cards'].count(paper)==1
    (tmp_path/'index.html').write_text(portable.standalone(fixed))
    check(tmp_path)
    paper['note']='not allowed'
    (tmp_path/'index.html').write_text(portable.standalone(fixed))
    with pytest.raises(ValueError):
        check(tmp_path)


def test_missing_inventory_keeps_original_date_and_stays_out_of_signals(feeds, tmp_path):
    from copy import deepcopy
    current=pages.collect()
    past=deepcopy(current)
    past['checked']='2025-10-03T00:00:00+00:00'
    for r in past['cards']:
        r['retrieved']=past['checked']
    current['cards']=[r for r in current['cards'] if r['source_group']!='GEM']
    current['events']=[]
    current['missing']=['LNG inventory']
    pages.carry_forward(current,past)
    assert not current['events']
    assert [r['retrieved'] for r in current['cards'] if r['source_group']=='GEM']==[past['checked']]
    (tmp_path/'index.html').write_text(portable.standalone(current))
    check(tmp_path)
