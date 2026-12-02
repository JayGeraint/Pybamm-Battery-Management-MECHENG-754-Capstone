"""Fetch Kirkaldy Experiment 2 RPT summaries by public HTTP byte range."""
import io, json, re, struct, subprocess, sys, zipfile, zlib, hashlib
from pathlib import Path
from urllib.parse import quote

ROOT = Path(sys.argv[1])
ROOT.mkdir(parents=True, exist_ok=True)
mode = sys.argv[2] if len(sys.argv)>2 else "exp2"
archives={"exp2":(10637534,"Expt 2,2 - C-based Degradation 2.zip"), "exp3":(10637534,"Expt 3 - Cathode Degradation and Li-Plating.zip"),"li":(14995785,"Experiment Data, long simulation data and saved figures in the paper.zip")}
rec,archive=archives["li" if mode.startswith("li") else mode]
URL = f"https://zenodo.org/records/{rec}/files/" + quote(archive) + "?download=1"
def fetch_range(spec, destination, limit):
    h = destination.with_suffix(".headers")
    subprocess.run(["curl.exe" if sys.platform=="win32" else "curl", "-fsSL","--retry","3","--range",spec,"--max-filesize",str(limit),"-D",str(h),URL,"-o",str(destination)],check=True)
    match = re.search(r"content-range:\s*bytes (\d+)-(\d+)/(\d+)",h.read_text(),re.I)
    if not match: raise ValueError("Expected a partial response")
    vals = tuple(map(int,match.groups()))
    if vals[1]-vals[0]+1 != destination.stat().st_size: raise ValueError("Incomplete range")
    h.unlink()
    return vals

class Tail(io.BytesIO):
    def __init__(self,b,start):
        super().__init__(b)
        self.start=start
    def seek(self, pos, whence=0):
        return super().seek(pos-self.start if whence==0 else pos,whence)+self.start
    def tell(self):
        return super().tell()+self.start

tail=ROOT/"directory.bin"
size=2**20
start,_,total=fetch_range(f"-{size}",tail,size)
zf=zipfile.ZipFile(Tail(tail.read_bytes(),start))
members=[i for i in zf.infolist() if (mode.startswith("li") or "summary" in i.filename.lower()) and not i.is_dir()]
(ROOT/"directory.txt").write_text("\n".join(m.filename for m in members),encoding="utf-8")
chosen=[i for i in members if "performance summary" in i.filename.lower() and i.filename.lower().endswith((".csv",".xlsx"))]
if mode=="li":
    picks={"SEI":[9,18,27],"SEI_Dry":[9,18,27],"Full":[4,13,22]}
    chosen=[i for i in members for model,indices in picks.items() if "/"+model+"_Exp23_Paper_11_fine/" in i.filename and any(i.filename.endswith(f"/Mats/{idx}-StructData.json") for idx in indices)]
    assert len(chosen)==9, [i.filename for i in chosen]
if mode=="li_axis":
    chosen=[i for i in members if i.filename.endswith("Extracted Data.csv") and any(f"/Expt {ex} -" in i.filename for ex in ["2,2","3"])]
    assert len(chosen)==15
if mode=="li_valid":
    chosen=[i for i in members if any(i.filename.endswith(f"/{model}_Exp1235_NC_Case_{idx}_{idx}/Mats/{idx}_Re_0-midc_merge.pkl") for model in ("SEI","SEI_Dry","Full") for idx in (7,8,9))]
    assert len(chosen)==9
if mode=="li_bundle":
    chosen=[i for i in members if i.filename=="SimSave/InputData/Full_Exp1235_NC/Bundle_8.csv"]
    assert len(chosen)==1
if not chosen: 
    print([m.filename for m in members][:75]);sys.exit(2)
manifest=[]
for i in chosen:
    offset=i.header_offset
    tmp=ROOT/"member.bin"
    beg,_,_=fetch_range(f"{offset}-{offset+i.compress_size+4095}",tmp,i.compress_size+4096)
    if beg!=offset: raise ValueError("Incorrect content range")
    buf=tmp.read_bytes()
    assert buf[:4]==b"PK\x03\x04"
    n,e=struct.unpack_from("<HH",buf,26)
    payload=buf[30+n+e:30+n+e+i.compress_size]
    b=zlib.decompress(payload,-15) if i.compress_type==8 else payload
    assert len(b)==i.file_size and zlib.crc32(b)==i.CRC
    name=(i.filename.split("/")[-4]+"_" if mode=="li" else i.filename.split("/")[-3]+"_" if mode=="li_valid" else "")+Path(i.filename).name
    (ROOT/name).write_bytes(b)
    manifest.append(dict(member=i.filename,filename=name,crc32=f"{i.CRC:08x}",sha256=hashlib.sha256(b).hexdigest()))
    print(name,len(b),flush=True)
(ROOT/"members.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
