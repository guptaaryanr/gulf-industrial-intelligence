"""Bounded, fixed-source downloads without redirects or stored credentials."""
import requests


def fetch(url):
    with requests.Session() as session:
        session.trust_env = False
        with session.get(url,headers={'User-Agent':'GII-research/1.0'},stream=True,timeout=(8,30),allow_redirects=False) as res:
            if res.status_code!=200: raise ValueError('HTTP '+str(res.status_code))
            buf=bytearray()
            for chunk in res.iter_content(65536):
                buf.extend(chunk)
                if len(buf)>15_000_000:raise ValueError('oversize')
            return bytes(buf)
