"""Self-contained, read-only public HTML for GitHub Pages."""
import base64
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

WEB=Path(__file__).resolve().parents[1]/'web'


def source_url(url):
    try:
        u=urlsplit(url)
        return (u.scheme=='https' and u.netloc in {'www.wri.org','lngatlas.org','api.worldbank.org','doi.org'}
                and not u.fragment and not re.search(r'[\\\s\x00-\x1f]',url))
    except ValueError:
        return False


def standalone(data):
    if data.get('edition') != 'open-sources-v1':
        raise ValueError('Expected a public edition')
    page=(WEB/'briefing.html').read_text()
    css='\n'.join((WEB/f).read_text() for f in ('style.css','briefing.css'))
    script=(WEB/'briefing.js').read_text()
    payload=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    digest=base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    policy=f"default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{digest}'; img-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'"
    page=page.replace('<!-- styles -->',f'<meta http-equiv="Content-Security-Policy" content="{policy}"><style>{css}</style>')
    page=page.replace('<!-- scripts -->',f'<script type="application/json" id="edition-data">{payload}</script><script>{script}</script>')
    return page.replace('<!-- date -->',data['date']).replace('<!-- mode -->','Public sources')
