"""Parse the two public Oman dashboard pages without opening any user settings."""
import html
import re
from datetime import datetime

OMAN = 'https://etendering.tenderboard.gov.om/product/publicDash?CTRL_STRDIRECTION=LTR&viewFlag=NewTenders'
FOCUS = re.compile(r'qualif|pipeline|valve|pumps?|compressor|oil spill|power station|water treatment|'
                   r'water supply|substation|desalin|refinery|electricity|switchgear|transformer|'
                   r'industrial|sewage|wastewater|solar|turbine|membrane|corrosion|dredging|hydrogen|'
                   r'\b(?:LNG|EPC|HVAC|RO plant)\b',re.I)

def clean(s):
    return ' '.join(html.unescape(re.sub('<[^>]*>', ' ', s)).split())

def oman(page):
    items=[]
    parsed=0
    for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>',page,re.I|re.S):
        cells=re.findall(r'<td\b[^>]*>(.*?)</td>',row,re.I|re.S)
        if len(cells)<7 or 'Sales EndDate:' not in row:continue
        ref=clean(cells[1])
        title=re.search(r'''onmouseover="Tip\('(.*?)'\)"''',row,re.S)
        dates=re.search(r'Sales EndDate:\s*(\d\d-\d\d-\d{4})-Bid Closing Date:\s*(\d\d-\d\d-\d{4})',clean(row))
        if not dates or not title or not re.fullmatch(r'[\w /().-]{4,90}',ref):continue
        parsed+=1
        title=clean(title[1])
        if not FOCUS.search(title) or re.search('direct award|negotiation|cancelled|infusion pump',clean(row),re.I):continue
        doc,bid=[datetime.strptime(x,'%d-%m-%Y').date().isoformat() for x in dates.groups()]
        if doc>bid:continue
        items.append(dict(ref=ref,country='OM',title=title[:280],buyer=clean(cells[3])[:160],
                          dates={'Documents':doc,'Submission':bid},caution=False))
    if not parsed: raise ValueError('No recognised calendar rows')
    return items
