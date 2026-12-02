"""Verify journal DOIs with Crossref, dataset DOIs with DataCite and the example at its versioned documentation URL."""
import concurrent.futures, json, subprocess, sys
from pathlib import Path
docs="https://docs.pybamm.org/en/v25.4.1/source/examples/notebooks/models/coupled-degradation.html"
def get(url):
    return subprocess.check_output(["curl.exe" if sys.platform=="win32" else "curl","-fsSL","--retry","2",url])
def verify(doi):
    if doi==docs:
        assert b"Modelling coupled degradation mechanisms in PyBaMM" in get(docs)
        return dict(url=docs,title="Modelling coupled degradation mechanisms in PyBaMM",version="25.4.1",authority="PyBaMM documentation")
    if "zenodo" in doi:
        m=json.loads(get("https://api.datacite.org/dois/"+doi))["data"]["attributes"]
        return dict(doi=m["doi"],title=m["titles"][0]["title"],year=m["publicationYear"],authors=[s["name"] for s in m["creators"]],url=m["url"],authority="DataCite")
    m=json.loads(get("https://api.crossref.org/works/"+doi))["message"]
    return dict(doi=m["DOI"],title=m["title"][0],year=m["published"]["date-parts"][0][0],authors=[s.get("given","")+" "+s.get("family","") for s in m["author"]],journal=m["container-title"][0],volume=m.get("volume"),pages=m.get("page",m.get("article-number")),url=m["URL"],authority="Crossref")
ids=["10.1149/2.0341915jes","10.1149/1945-7111/ab9050","10.5334/jors.309","10.5281/zenodo.4032561","10.1039/D2CP00417H",docs,"10.1016/j.jpowsour.2024.234185","10.5281/zenodo.10637534","10.1038/s41467-025-57968-3","10.5281/zenodo.14995785"]
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    result=list(pool.map(verify,ids))
Path(sys.argv[1]).write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding="utf8")
for s in result: print(s["title"],s.get("pages"),s.get("year"))
