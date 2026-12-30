"""Create signed update entries. Keep the encrypted signing key outside the repo."""
import argparse,base64,getpass,hashlib,json
from pathlib import Path
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

def sign(key,component,version,url,data,minimum,maximum):
    obj=dict(id=component,version=version,url=url,api=1,min_core=minimum,max_core=maximum,
             sha256=hashlib.sha256(data).hexdigest())
    raw=json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    return dict(release=obj,signature=base64.b64encode(key.sign(raw)).decode())

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("key",type=Path)
    p.add_argument("--generate",action="store_true")
    p.add_argument("--release",nargs=4,metavar=("ID","VERSION","HTTPS_URL","ZIP"))
    p.add_argument("--min-core",default="3.0.0")
    p.add_argument("--max-core",default="4.0.0")
    p.add_argument("--feed",type=Path,default=Path("updates.json"))
    a=p.parse_args()
    secret=getpass.getpass("Signing key password: ").encode()
    if a.generate:
        if not secret or secret!=getpass.getpass("Repeat password: ").encode():p.error("Password mismatch")
        key=Ed25519PrivateKey.generate()
        with a.key.open("xb") as f:
            f.write(key.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.PKCS8,ser.BestAvailableEncryption(secret)))
    else:key=ser.load_pem_private_key(a.key.read_bytes(),password=secret)
    print("update_key =",base64.b64encode(key.public_key().public_bytes_raw()).decode())
    if a.release:
        cid,v,url,path=a.release
        if not url.startswith("https://"):p.error("HTTPS required")
        feed=json.loads(a.feed.read_bytes()) if a.feed.exists() else {}
        feed[cid]=sign(key,cid,v,url,Path(path).read_bytes(),a.min_core,a.max_core)
        temp=a.feed.with_suffix(".json.tmp")
        temp.write_text(json.dumps(feed,indent=2)+"\n","utf8")
        temp.replace(a.feed)
