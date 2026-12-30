import copy
import json
import shutil
import struct
import subprocess
import zlib
from pathlib import Path

SUPPORTED = {'.png', '.jpg', '.jpeg', '.webp', '.glb', '.gltf', '.mp4', '.mov', '.mkv', '.json'}
PNG_SIG = b'\x89PNG\r\n\x1a\n'

def is_note(value):
    if not isinstance(value, dict):
        return False
    kind = value.get('class_type', value.get('type', ''))
    normalized = ''.join(c for c in str(kind).casefold() if c.isalnum())
    return normalized in {'note', 'markdownnote'}

def sanitize_notes(value):
    """Remove note nodes recursively, including JSON encoded inside metadata strings."""
    if is_note(value):
        return None
    if isinstance(value, str):
        # Preserve ordinary prompts (including JSON examples) byte for byte.
        if "note" not in value.casefold() and "\\u" not in value and "type" not in value.casefold():
            return value
        def cleaned_text(parsed, original):
            clean=sanitize_notes(parsed)
            return original if clean==parsed else json.dumps(clean,ensure_ascii=False)
        try:
            parsed=json.loads(value)
        except ValueError:
            decoder=json.JSONDecoder()
            parts=[]
            pos=start=0
            while pos<len(value):
                if value[pos] in "{[":
                    try:
                        parsed,end=decoder.raw_decode(value,pos)
                    except ValueError:
                        pos+=1
                        continue
                    parts.extend((value[start:pos],cleaned_text(parsed,value[pos:end])))
                    pos=start=end
                else:
                    pos+=1
            return "".join(parts)+value[start:]
        if isinstance(parsed,(dict,list,str)):
            return cleaned_text(parsed,value)
        return value
    if isinstance(value, list):
        return [sanitize_notes(item) for item in value if not is_note(item)]
    if not isinstance(value, dict):
        return value
    result = {k: sanitize_notes(v) for k, v in value.items() if not is_note(v)}
    nodes = value.get('nodes')
    if isinstance(nodes, list):
        removed = {str(n.get('id')) for n in nodes if is_note(n) and n.get('id') is not None}
        def touches_note(link):
            if isinstance(link, list) and len(link) >= 5:
                return str(link[1]) in removed or str(link[3]) in removed
            if isinstance(link, dict):
                return str(link.get('origin_id')) in removed or str(link.get('target_id')) in removed
            return False
        removed_links=set()
        for container in (result,result.get("extra")):
            if not isinstance(container,dict):continue
            for key in ("links","floatingLinks"):
                links=container.get(key)
                if not isinstance(links,list):continue
                kept=[]
                for link in links:
                    if touches_note(link):
                        ident=link[0] if isinstance(link,list) else link.get("id")
                        if ident is not None:removed_links.add(str(ident))
                    else:kept.append(link)
                container[key]=kept
        def keep_links(ids):
            return [n for n in ids if str(n) not in removed_links]
        for container in (result,result.get("extra")):
            if not isinstance(container,dict):continue
            if isinstance(container.get("linkExtensions"),list):
                container["linkExtensions"]=[e for e in container["linkExtensions"]
                    if not isinstance(e,dict) or str(e.get("id")) not in removed_links]
            for key in ("reroutes","inputs","outputs"):
                ports=container.get(key)
                if not isinstance(ports,list):continue
                for port in ports:
                    if isinstance(port,dict) and isinstance(port.get("linkIds"),list):
                        port["linkIds"]=keep_links(port["linkIds"])
        for node in result.get('nodes', []):
            if not isinstance(node, dict):
                continue
            for port in node.get('inputs') or []:
                if isinstance(port, dict) and str(port.get('link')) in removed_links:
                    port['link'] = None
            for port in node.get('outputs') or []:
                if isinstance(port, dict) and isinstance(port.get('links'), list):
                    port['links'] = keep_links(port['links'])
    # API-format prompts use node IDs as keys and [node_id, output] references.
    removed_ids = {str(k) for k, v in value.items() if is_note(v)}
    if removed_ids:
        for node in result.values():
            if isinstance(node, dict) and isinstance(node.get('inputs'), dict):
                node['inputs'] = {k: v for k, v in node['inputs'].items()
                                  if not (isinstance(v, list) and len(v) == 2 and str(v[0]) in removed_ids)}
    return result

def export_metadata(metadata):
    # Raw binary copies can retain the original note text in encoded form.
    # Export parsed text/JSON only; do not include original hex dumps.
    def without_raw(value):
        if isinstance(value, dict):
            return {k: without_raw(v) for k, v in value.items() if k != 'hex'}
        if isinstance(value, list):
            return [without_raw(v) for v in value]
        return value
    safe = sanitize_notes(without_raw(metadata))
    return {'metadata_sanitizzati': safe, 'json_estratti': json_values(safe)}

def find_workflows(value):
    """Return actual ComfyUI canvas documents, without a metadata wrapper."""
    found = []
    seen = set()
    def visit(item):
        if isinstance(item, str):
            for parsed in json_values(item).values():
                visit(parsed)
        elif isinstance(item, list):
            for child in item:
                visit(child)
        elif isinstance(item, dict):
            nodes = item.get('nodes')
            canvas = isinstance(nodes, list) and (
                any(isinstance(n, dict) and 'type' in n and 'id' in n for n in nodes)
                or not nodes and 'version' in item and 'links' in item)
            if canvas:
                cleaned = sanitize_notes(item)
                signature = json.dumps(cleaned, sort_keys=True)
                if signature not in seen:
                    seen.add(signature)
                    found.append(cleaned)
                return
            for child in item.values():
                visit(child)
    visit(value)
    return found

def find_api_prompts(value):
    """Stop at a prompt boundary so inputs are never independent documents."""
    found=[]
    def visit(item):
        if isinstance(item,str):
            for part in json_values(item).values():visit(part)
        elif isinstance(item,list):
            for part in item:visit(part)
        elif isinstance(item,dict):
            nodes={k:v for k,v in item.items() if isinstance(v,dict)
                   and isinstance(v.get("class_type"),str) and isinstance(v.get("inputs"),dict)}
            if nodes:
                clean=sanitize_notes(nodes)
                if clean and clean not in found:found.append(clean)
            else:
                for part in item.values():visit(part)
    visit(value)
    return found

def json_values(value, path='$'):
    found = {}
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key).lower() in ('workflow', 'prompt') and isinstance(item, (dict, list)):
                found[path + '/' + str(key)] = item
            found.update(json_values(item, path + '/' + str(key)))
    elif isinstance(value, list):
        for i, item in enumerate(value):
            found.update(json_values(item, path + '/' + str(i)))
    elif isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, (dict, list)):
                found[path] = parsed
        except (ValueError, TypeError):
            # EXIF/XMP may wrap a JSON object in a larger text field.
            decoder = json.JSONDecoder()
            index=0
            while index<len(value):
                if value[index] in "{[":
                    try:
                        parsed,end=decoder.raw_decode(value,index)
                        if isinstance(parsed,(dict,list)):
                            found[path+'@'+str(index)]=parsed
                        index=end
                        continue
                    except ValueError:
                        pass
                index+=1
    return found

def png(data):
    if not data.startswith(PNG_SIG):
        raise ValueError('Firma PNG non valida')
    output = bytearray(PNG_SIG)
    metadata = {}
    pos = 8
    # Preserve pixel, animation, transparency and color-rendering chunks only.
    keep = {b'IHDR', b'PLTE', b'IDAT', b'IEND', b'tRNS', b'gAMA', b'cHRM', b'sRGB', b'cICP', b'sBIT', b'acTL', b'fcTL', b'fdAT'}
    index = 0
    kind = None
    while pos < len(data):
        if pos + 12 > len(data):
            raise ValueError('PNG troncato')
        size = struct.unpack_from('>I', data, pos)[0]
        kind = data[pos+4:pos+8]
        end = pos + size + 12
        if end > len(data):
            raise ValueError('Chunk PNG troncato')
        payload = data[pos+8:end-4]
        if zlib.crc32(kind + payload) & 0xffffffff != struct.unpack_from('>I', data, end-4)[0]:
            raise ValueError('CRC PNG non valido')
        if kind not in keep:
            if kind[0] & 32 == 0:
                raise ValueError('Chunk PNG critico sconosciuto')
            text = None
            if kind == b'tEXt':
                key, raw = payload.split(b'\0', 1)
                text = raw.decode('latin1')
            elif kind == b'zTXt':
                key, raw = payload.split(b'\0', 1)
                text = zlib.decompress(raw[1:]).decode('latin1')
            elif kind == b'iTXt':
                key, raw = payload.split(b'\0', 1)
                compressed, method = raw[:2]
                language, translated, raw = raw[2:].split(b'\0', 2)
                text = (zlib.decompress(raw) if compressed else raw).decode('utf8')
            metadata[str(index) + ':' + kind.decode('ascii')] = {'key': key.decode('latin1'), 'text': text} if text is not None else {'bytes': len(payload), 'hex': payload.hex()}
            index += 1
        else:
            output.extend(data[pos:end])
        pos = end
        if kind == b'IEND':
            break
    if kind != b'IEND':
        raise ValueError('IEND mancante')
    return bytes(output), metadata, ['Profili ICC e chunk accessori rimossi: la resa cromatica può cambiare.']

def jpeg(data):
    if data[:2] != b'\xff\xd8':
        raise ValueError('Firma JPEG non valida')
    output = bytearray(data[:2])
    metadata = {}
    pos = 2
    while pos < len(data):
        start = pos
        if data[pos] != 255:
            raise ValueError('Struttura JPEG non valida')
        while pos < len(data) and data[pos] == 255:
            pos += 1
        marker = data[pos]
        pos += 1
        if marker in (0xd9, 0xda):
            # Metadata after the first scan is not supported: refuse rather than promise cleaning.
            if marker == 0xda and any(b'\xff' + bytes([m]) in data[pos:] for m in [*range(0xe0, 0xf0), 0xfe]):
                raise ValueError('JPEG con metadati tra scansioni: formato non supportato')
            last = data.rfind(b'\xff\xd9')
            if last < pos - 2:
                raise ValueError('JPEG senza fine immagine')
            output.extend(data[start:last+2])
            break
        size = struct.unpack_from('>H', data, pos)[0]
        end = pos + size
        if size < 2 or end > len(data):
            raise ValueError('Segmento JPEG troncato')
        if 0xe0 <= marker <= 0xef or marker == 0xfe:
            raw = data[pos+2:end]
            metadata[str(start)] = {'text': raw.decode('utf8', errors='replace'), 'hex': raw.hex()}
        else:
            output.extend(data[start:end])
        pos = end
    return bytes(output), metadata, ['EXIF, XMP, commenti e profili ICC rimossi; possibili cambiamenti di orientamento e colore.']

def webp(data):
    if data[:4] != b'RIFF' or data[8:12] != b'WEBP':
        raise ValueError('Firma WebP non valida')
    pos, chunks, metadata = 12, [], {}
    keep = {b'VP8 ', b'VP8L', b'VP8X', b'ALPH', b'ANIM', b'ANMF'}
    while pos < len(data):
        kind = data[pos:pos+4]
        size = struct.unpack_from('<I', data, pos+4)[0]
        end = pos+8+size+(size % 2)
        if end > len(data):
            raise ValueError('WebP troncato')
        raw = data[pos+8:pos+8+size]
        if kind not in keep:
            metadata[str(pos)] = {'text': raw.decode('utf8', errors='replace'), 'hex': raw.hex()}
        else:
            if kind == b'VP8X':
                raw = bytes([raw[0] & ~0x2c]) + raw[1:]
            chunks.append(kind + struct.pack('<I', len(raw)) + raw + (b'\0' if len(raw)%2 else b''))
        pos = end
    body = b'WEBP' + b''.join(chunks)
    return b'RIFF'+struct.pack('<I', len(body))+body, metadata, ['Profili ICC rimossi: la resa cromatica può cambiare.']

def clean_tree(value):
    if isinstance(value, dict):
        return {k: clean_tree(v) for k, v in value.items() if k not in ('extras', 'name')}
    if isinstance(value, list):
        return [clean_tree(v) for v in value]
    return value

def model(data, suffix):
    chunks = []
    if suffix == '.glb':
        magic, version, total = struct.unpack_from('<4sII', data)
        if magic != b'glTF' or version != 2 or total != len(data):
            raise ValueError('GLB 2 non valido')
        pos = 12
        while pos < len(data):
            size, kind = struct.unpack_from('<II', data, pos)
            end = pos+8+size
            if end > len(data):
                raise ValueError('GLB troncato')
            chunks.append((kind, data[pos+8:end]))
            pos = end
        if not chunks or chunks[0][0] != 0x4e4f534a:
            raise ValueError('Chunk JSON GLB mancante')
        if any(k != 0x004e4942 for k, _ in chunks[1:]):
            raise ValueError('GLB con chunk personalizzati non supportato')
        document = json.loads(chunks[0][1])
    else:
        document = json.loads(data)
    for group in ('buffers', 'images'):
        for resource in document.get(group, []):
            uri = resource.get('uri', '')
            if uri and not uri.startswith('data:'):
                raise ValueError('Modello con risorse esterne: esportalo come GLB autonomo')
    cleaned = clean_tree(copy.deepcopy(document))
    for key in ('generator', 'copyright'):
        cleaned.get('asset', {}).pop(key, None)
    raw = json.dumps(cleaned, ensure_ascii=False, separators=(',', ':')).encode('utf8')
    if suffix == '.glb':
        raw += b' ' * (-len(raw) % 4)
        body = struct.pack('<II', len(raw), 0x4e4f534a) + raw
        body += b''.join(struct.pack('<II', len(v), k)+v for k,v in chunks[1:])
        raw = struct.pack('<4sII', b'glTF', 2, 12+len(body)) + body
    return raw, document, ['Rimossi extras, nomi, autore e generatore. Estensioni, texture e buffer conservati: possono contenere altre tracce. Verifica parziale.']

def binary_tool(name):
    local = Path(__file__).parent / 'tools' / (name + '.exe')
    found = str(local) if local.exists() else shutil.which(name)
    if not found:
        raise ValueError(name + ' non disponibile. Inserisci il programma nella cartella tools o nel PATH.')
    return found

def run(args):
    result = subprocess.run(args, capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise ValueError(result.stderr.decode('utf8', errors='replace')[-2000:])
    return result.stdout

def probe(path):
    return json.loads(run([binary_tool('ffprobe'), '-v', 'error', '-show_format', '-show_streams', '-show_chapters', '-of', 'json', str(path)]))

def process(source, destination):
    source, destination = Path(source), Path(destination)
    suffix = source.suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError('Formato non supportato: ' + suffix)
    destination.mkdir(parents=True, exist_ok=True)
    # Each run has its own directory; never overwrite earlier work or originals.
    import tempfile
    folder = Path(tempfile.mkdtemp(prefix='asset_', dir=destination))
    cleaned = folder / ('clean' + suffix)
    try:
        if suffix == '.json':
            metadata = json.loads(source.read_text(encoding='utf-8-sig'))
            documents = find_workflows(metadata)
            cleaned.write_text(json.dumps(documents[0] if documents else sanitize_notes(metadata), ensure_ascii=False, indent=2), encoding='utf8')
            warnings = ['Nodi Note e Markdown Note rimossi dal workflow; file originale conservato.']
            report = {'note_rimosse': True}
        elif suffix in {'.mp4', '.mov', '.mkv'}:
            metadata = probe(source)
            run([binary_tool('ffmpeg'), '-nostdin', '-v', 'error', '-i', str(source), '-map', '0:v?', '-map', '0:a?', '-c', 'copy', '-map_metadata', '-1', '-map_metadata:s', '-1', '-map_chapters', '-1', '-fflags', '+bitexact', '-flags:v', '+bitexact', '-flags:a', '+bitexact', '-metadata', 'encoder=', '-n', str(cleaned)])
            remaining = probe(cleaned)
            warnings = ['Solo tracce video/audio conservate; sottotitoli, allegati, dati e capitoli rimossi. I bitstream possono contenere informazioni interne: verifica parziale.']
            report = {'format_tags': remaining.get('format', {}).get('tags', {}), 'stream_tags': [s.get('tags', {}) for s in remaining.get('streams', [])]}
        else:
            handler = {'.png': png, '.jpg': jpeg, '.jpeg': jpeg, '.webp': webp}.get(suffix)
            raw, metadata, warnings = handler(source.read_bytes()) if handler else model(source.read_bytes(), suffix)
            cleaned.write_bytes(raw)
            _, remaining, _ = handler(raw) if handler else model(raw, suffix)
            if handler and remaining:
                raise ValueError('Verifica fallita: metadati residui')
            report = {'metadati_accessori_residui': remaining if handler else 'Verifica parziale: estensioni e risorse incorporate conservate'}
        payload = export_metadata(metadata)
        workflows = find_workflows(metadata)
        apis = [] if workflows else find_api_prompts(metadata)
        for index,doc in enumerate(apis,1):
            name='api.json' if index==1 else f'api_{index}.json'
            (folder/name).write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
        report['prompt_api']=len(apis)
        for index, workflow in enumerate(workflows):
            name = 'workflow.json' if index == 0 else f'workflow_{index+1}.json'
            (folder / name).write_text(json.dumps(workflow, ensure_ascii=False, indent=2), encoding='utf8')
        report['workflow_importabili'] = len(workflows)
        if workflows:
            warnings.append('Per ComfyUI apri workflow.json: metadata.json contiene il rapporto dei metadati, non un workflow.')
        else:
            warnings.append('Nessun workflow grafico incorporato trovato: il solo prompt API non ricostruisce il layout originale.')
        report['pulizia_note_json'] = 'Note e Markdown Note rimosse anche dai JSON annidati; dump binari originali esclusi.'
        (folder / 'metadata.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf8')
        (folder / 'verifica.json').write_text(json.dumps({'file_originale': str(source), 'copia': cleaned.name, 'avvisi': warnings, 'verifica': report}, ensure_ascii=False, indent=2), encoding='utf8')
        return folder, len(payload['json_estratti']), warnings
    except Exception:
        # Preserve the input and remove only files created in this new run directory.
        for child in folder.iterdir():
            child.unlink()
        folder.rmdir()
        raise
