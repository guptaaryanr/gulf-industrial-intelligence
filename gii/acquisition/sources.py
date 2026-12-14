"""Small public fixed queries. API metadata only. No secrets, free-text user input or full text."""
from datetime import date
import hashlib,json,re,html,urllib.parse as url
ISO={'ARE':'UAE','SAU':'Saudi Arabia','OMN':'Oman','QAT':'Qatar','KWT':'Kuwait','BHR':'Bahrain'}
CC=dict(zip(('ARE','SAU','OMN','QAT','KWT','BHR'),('AE','SA','OM','QA','KW','BH')))
MARKETS={'AE':'Abu Dhabi','OM':'Oman','SA':'Saudi Arabia','QA':'Qatar','KW':'Kuwait','BH':'Bahrain'}
FOCUS=re.compile(r'\b(?:corrosion|repairs?|pipeline[s]?|decarboni[sz]ation|pumps?|monitoring|compressors?|valves?|inspections?|integrity|desalination|water treatment|reliability|scale control|leaks?|produced water|sour gas|carbon capture|CCUS|subsea|hydrogen|gas processing|maintenance|water injection|shutdown|gas lift|ESPs?|coatings?)\b',re.I)
def routes(start):
    routes={}
    for country,term in MARKETS.items():
        routes[country]='https://api.crossref.org/works?'+url.urlencode({'query.title':term+' field integrity corrosion production','filter':f'from-pub-date:{start},prefix:10.2118','rows':90,'select':'DOI,title,published,publisher'})
    routes['wb']='https://api.worldbank.org/v2/country/are;sau;omn;qat;kwt;bhr/indicator/NV.IND.MANF.KD?'+url.urlencode({'source':2,'date':start[:4]+':'+str(date.today().year-1),'format':'json','per_page':1000})
    return routes
def parse(cc,raw,route,stamp):
    sha=hashlib.sha256(raw).hexdigest()
    common=dict(language='en',confidence='medium',primary=False,entities=[],event_date='',project='',product='',rights='metadata-only',source_sha256=sha,retrieved=stamp,tier=1,route=route)
    data=json.loads(raw)
    if cc=='wb':
        if len(data)!=2 or len(data[1])!=data[0]['total']:raise ValueError('short indicator file')
        for iso,c in CC.items():
            series=sorted([[r['date'],round(r['value'])] for r in data[1] if r['countryiso3code']==iso and r['value'] is not None])
            if len(series)<2:continue
            start,a=series[0];end,b=series[-1]
            yield dict(common,id='B'+iso+end,country=c,sector='manufacturing',publisher='World Bank WDI',source_group='WDI',published='',url=route,locator=iso+' NV.IND.MANF.KD',
                title=ISO[iso]+' • real manufacturing value added',fact=f'{ISO[iso]} manufacturing value added went from {a/1e9:.2f} billion in {start} to {b/1e9:.2f} billion in {end} (constant 2015 USD).',
                limits='National accounts, revisable. Cannot attribute to any supplier, import switch or project.',series=series)
        return
    seen=set()
    for x in data['message']['items']:
        title=html.unescape(' '.join((x.get('title') or [''])[0].split()))
        doi=x['DOI'].lower()
        if doi in seen or not re.fullmatch(r'10\.2118/[-.a-z0-9_]+',doi):continue
        if not re.search(r'\b'+MARKETS[cc]+r'\b',title,re.I) or not FOCUS.search(title) or '<' in title or len(title)>260:continue
        if sum(bool(re.search(r'\b'+t+r'\b',title,re.I)) for t in MARKETS.values())!=1:continue
        parts=x['published']['date-parts'][0]
        pub='-'.join(str(n).zfill(2) for n in parts)
        if pub>stamp[:10]:continue
        seen.add(doi)
        yield dict(common,id='T'+hashlib.sha256(doi.encode()).hexdigest()[:16],country=cc,sector='industrial technical literature',title=title,
            fact='A technical paper is indexed on this topic. Inspect the case conditions before inferring local practice.',
            publisher=x['publisher'],source_group='SPE / Crossref',published=pub,url='https://doi.org/'+doi,locator=doi,
            limits='Bibliographic metadata only. Findings, adoption and present demand unverified.')
