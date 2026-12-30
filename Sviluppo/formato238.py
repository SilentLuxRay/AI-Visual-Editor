"""Adattatore locale per il formatter originale. Eseguito dal runtime Pillow."""
import json
import runpy
import sys
from pathlib import Path
from PIL import Image

BASE=Path(__file__).resolve().parent
ROOT=runpy.run_path(str(BASE/"percorsi.py"))["ROOT"]
legacy=runpy.run_path(str(ROOT/"classico"/"processore_immagini.py"))

cleaner=runpy.run_path(str(ROOT/'pulizia.py'))

class Option:
    def __init__(self,value):self.value=value
    def get(self):return self.value

def formatter(profile,signature,parameters=None):
    def config(name):
        return json.loads((profile/name).read_text("utf-8-sig"))
    config_data=config("settings.json")
    params=parameters if parameters is not None else config_data.get("publication_params")
    if params is None:params=config("params_keep.json")
    links=config("model_links.json")
    cls=legacy["ImageProcessor"]
    app=cls.__new__(cls)
    app.current_signature_name=signature
    app.config_texts=config_data["texts"]
    app._text_paths={k:k for k in ("ignore_tags","ignore_loras","footer_note","copyright")}
    for k in app._text_paths:
        if not isinstance(app.config_texts[k],str):raise ValueError(k)
        setattr(app,"path_"+k,k)
    for k in ("sdnext_mode","custom_links","civitai_links"):
        setattr(app,k,Option(config_data.get(k,k!="sdnext_mode")))
    app.keep_params=params["keep"]
    app.param_filter=Option(params.get("enabled",True))
    if not isinstance(links,(list,dict)):raise ValueError("links")
    app.path_model_links=str(profile/"model_links.json")
    app._load_model_links()
    return app

def read_source(path):
    with Image.open(path) as im:
        if im.format=="PNG":im.text
        import inspect,warnings
        issues=[]
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always",UserWarning)
            reader=legacy["generation_info"]
            info=reader(im,issues) if "issues" in inspect.signature(reader).parameters else reader(im)
        if "exif" in info and not info.get("parameters") and caught and not issues:
            issues.append("exif")
    return info,issues

def read_workflows(info,issues):
    import re
    # Limit discovery to declared ComfyUI fields, excluding Forge prompt text.
    def fields(key):
        return [v for k,v in info.items() if isinstance(k,str) and
                re.fullmatch(key+r"s?(?:[ _-]?\d+)?",k,re.I)]
    graphs=fields("workflow")
    docs=cleaner["find_workflows"](graphs)
    if graphs and not docs:issues.append("workflow")
    if docs:return "graph",docs
    prompts=fields("prompt")
    docs=cleaner["find_api_prompts"](prompts)
    if not docs and any(isinstance(v,str) and v.lstrip().startswith("{") and '"class_type"' in v for v in prompts):
        issues.append("api")
    return ("api" if docs else None),docs

def write_documents(app,kind,docs,path):
    names=[]
    for i,doc in enumerate(docs,1):
        suffix="workflow" if kind=="graph" else "api"
        out=path if i==1 else path.with_name(f"{path.stem}_{suffix}_{i}.json")
        app._write_comfy_json(doc,str(out))
        names.append(out.name)
    return names

if __name__=="__main__":
    job=json.loads(sys.stdin.buffer.readline())

    if "opening" in job:
        with Image.open(job["opening"]) as im:
            print(json.dumps(legacy["ImageProcessor"]._frame_opening_bbox(None,im.convert("RGBA"))))
        sys.exit()
    if "collage" in job:
        app=formatter(Path(job["profile"]),job["signature"],job.get("parameters"))
        stage=Path(job["stage"])
        blocks=[]
        notices=[]
        for i,path in enumerate(job["collage"],1):
            info,issues=read_source(path)
            kind,docs=read_workflows(info,issues)
            if issues or not (docs or info.get("parameters")):
                notices.append([i,issues])
            block=[f"#{i}"]
            if info.get("parameters"):
                text=app.parse_metadata(info,include_footer=False)
                if text:block.append(text)
            path=stage/(job["stem"]+f"_{i}.json")
            for name in write_documents(app,kind,docs,path):
                label="Workflow ComfyUI" if kind=="graph" else "Prompt API ComfyUI"
                block.append(label+": "+name)
            if len(block)==1:block.append("No metadata found.")
            blocks.append("\n".join(block))
        footer=app.get_footer_text()
        if footer:blocks.append("------\n"+footer)
        (stage/(job["stem"]+".txt")).write_text("\n\n".join(blocks),encoding="utf8")
        print(json.dumps(notices))
        sys.exit()
    info,issues=read_source(job["src"])
    if job.get("parameter_names"):
        raw=info.get("parameters") or ""
        if isinstance(raw,bytes):raw=raw.decode("utf8","replace")
        if not isinstance(raw,str) or len(raw)>2_000_000:raise ValueError("Invalid metadata")
        keys=[]
        seen=set()
        cls=legacy["ImageProcessor"]
        app=cls.__new__(cls)
        app.keep_params=job["keep"]
        # Match the TXT formatter, including quoted commas and nested JSON.
        tail=raw.partition("Steps:")[2]
        if tail:
            for name,part in cls._split_params("Steps:"+tail):
                if (":" not in part or not name or not name.isprintable() or len(name)>200
                    or "*" in name or "?" in name):continue
                key=name.casefold()
                if key not in seen:
                    seen.add(key)
                    if len(seen)>2000:raise ValueError("Too many parameters")
                    if not app._param_kept(name):keys.append(name)
        print(json.dumps({"found":bool(seen),"keys":keys}))
        sys.exit()
    if job.get("seed_only"):
        import re
        params=info.get("parameters") or ""
        if isinstance(params,bytes):params=params.decode("utf8","replace")
        rows=re.split(r"(?im)^\s*Steps\s*:",params)
        tail=rows[-1].splitlines()[0] if len(rows)>1 and rows[-1] else params
        match=re.search(r"(?:^|[,\n])\s*Seed:\s*([0-9]{1,64})(?=\s*(?:,|$))",tail,re.I)
        print(json.dumps({"seed":match[1] if match else ""}))
        sys.exit()
    app=formatter(Path(job["profile"]),job["signature"],job.get("parameters"))
    kind,docs=read_workflows(info,issues)
    text=app.parse_metadata(info) if info.get("parameters") else None
    names=write_documents(app,kind,docs,Path(job["workflow"]))
    print(json.dumps({"text":text,"workflow":kind,"documents":names,"issues":issues}))
