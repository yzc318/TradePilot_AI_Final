"""Offline TradePilot user-guide renderer for the PM's Markdown V2.0.
Supports chapter anchors, tables, image titles, safe status colors and local image zoom.
No third-party Python package, external stylesheet, network font or CDN is required.
"""
from pathlib import Path
from html import escape
from urllib.parse import urlsplit, unquote, quote
import re
import os
import tempfile
from launcher_browser import open_html, open_workspace

ROOT=Path(__file__).resolve().parent
GUIDE=ROOT/"public"/"guide"
SOURCE=GUIDE/"使用教程.md"
CSS='*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#eef4fb;color:#203b5b;font:16px/1.8 system-ui,\'Microsoft YaHei\',sans-serif}a{color:#205cbc;text-underline-offset:3px}header{background:#fff;border-bottom:1px solid #dce6f3;padding:15px 5vw;display:flex;gap:15px;align-items:center;justify-content:space-between;flex-wrap:wrap}header strong{font-size:19px}header small{color:#607d9a;letter-spacing:2px;font-size:11px}.layout{max-width:1200px;margin:auto;display:grid;grid-template-columns:220px minmax(0,1fr);gap:28px;padding:36px 24px 64px}aside{position:sticky;top:20px;align-self:start;background:white;padding:19px;border:1px solid #e0e9f4;border-radius:14px}aside a{display:block;text-decoration:none;padding:6px 0;font-size:14px}aside b{display:block;font-size:12px;color:#6884a2;letter-spacing:1px;margin-bottom:9px}main{background:#fff;padding:clamp(22px,4vw,54px);border-radius:19px;box-shadow:0 10px 40px #2547720a;min-width:0}h1,h2,h3{line-height:1.35;color:#153859}h1{font-size:clamp(28px,4vw,42px);margin:0 0 15px;letter-spacing:-.04em}h2{margin:46px 0 14px;padding-top:14px;border-top:1px solid #dce6f3;font-size:25px}h3{margin-top:24px;font-size:18px}p,li{overflow-wrap:anywhere}p{margin:12px 0}figure{margin:20px 0 28px}img{width:100%;max-width:100%;height:auto;display:block;border-radius:12px;border:1px solid #dce6f3}figcaption{font-size:13px;color:#617a94;margin-top:9px}code{background:#eaf2fc;padding:2px 5px;border-radius:5px;overflow-wrap:anywhere;font-size:.9em}pre{background:#152e50;color:#e6f1ff;border-radius:10px;padding:16px;overflow:auto;line-height:1.55}pre code{background:none;padding:0;color:inherit}blockquote{margin:15px 0;padding:13px 16px;background:#eef5fe;border-left:3px solid #407bc9;border-radius:5px}table{border-collapse:collapse;width:100%;font-size:14px}td,th{border:1px solid #dce6f3;padding:8px 12px;text-align:left;vertical-align:top}th{background:#f2f7fe}footer{padding:0 24px 28px;text-align:center;font-size:12px;color:#59728f}ul,ol{padding-left:25px}li{margin:6px 0}@media(max-width:760px){.layout{grid-template-columns:1fr;padding:18px 12px;gap:14px}aside{position:static}main{padding:22px 17px}}@media print{body{background:white}aside,header a{display:none}.layout{display:block;padding:0}main{box-shadow:none;padding:0}h2{break-after:avoid}figure{break-inside:avoid}}\n:root{--ink:#173957;--blue:#245fb0;--line:#dce6f3;--soft:#f2f7fe}\nhtml{scroll-padding-top:95px}body{background:#f2f6fc}\nheader{position:sticky;top:0;z-index:10;padding:12px max(20px,calc((100vw - 1240px)/2));box-shadow:0 3px 18px #183f6910}\n.brand{display:flex;flex-direction:column;gap:1px}.brand strong{font-size:19px;line-height:1.4}.brand small{letter-spacing:1.5px;font-size:11px}\n.toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:8px}\nbutton,.toolbar a{font:inherit;font-size:13px;color:var(--blue);background:#fff;border:1px solid #cadcf4;border-radius:8px;padding:7px 12px;cursor:pointer;text-decoration:none;line-height:1.5}\nbutton:hover,.toolbar a:hover{background:#edf4ff;border-color:#8eafe1}\nbutton:focus-visible,a:focus-visible,summary:focus-visible{outline:3px solid #8cb5f1;outline-offset:3px}\n.layout{max-width:1240px;grid-template-columns:246px minmax(0,1fr);padding-top:28px;gap:24px}\naside{top:86px;max-height:calc(100vh - 110px);overflow:auto;padding:18px}\naside h2{font-size:15px;margin:0 0 8px;padding:0;border:0}\naside ul{list-style:none;margin:0;padding:0}aside li{margin:0}\naside a{padding:7px 8px;border-radius:6px;color:#375b83;line-height:1.45}\naside a:hover,aside a[aria-current="location"]{background:#eaf2fe;color:#2059ae}\nmain{padding:clamp(24px,3.5vw,46px)}\n.intro{margin-bottom:30px}.intro h1{font-size:clamp(28px,3vw,40px)}\n.kicker{font-size:12px;font-weight:700;letter-spacing:1.4px;color:#2e6bbb;margin-top:22px}\n.quick-start{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px;margin:16px 0 22px}\n.quick-start a{display:flex;flex-direction:column;gap:4px;padding:10px 11px;min-width:0;border:1px solid #d7e5f8;border-radius:10px;background:#f5f9ff;text-decoration:none;font-size:13px;font-weight:600;line-height:1.5}\n.quick-start strong{font-size:20px;line-height:1.25;font-variant-numeric:tabular-nums;color:#326fc0}\n.chapter{margin:12px 0;border:1px solid #d9e5f3;border-radius:12px;overflow:hidden;scroll-margin-top:8px;background:white}\n.chapter summary{display:flex;align-items:center;justify-content:space-between;gap:14px;cursor:pointer;list-style:none;padding:15px 19px;background:#f5f9ff}\n.chapter summary::-webkit-details-marker{display:none}\n.chapter summary h2{border:0;margin:0;padding:0;font-size:19px;line-height:1.5}\n.chapter summary::after{content:"+";color:#326fc0;font-size:23px;font-weight:400;line-height:1;flex-shrink:0}\n.chapter[open] summary::after{content:"−"}.chapter[open] summary{border-bottom:1px solid #dce6f3}\n.chapter-body{padding:8px clamp(16px,2.5vw,27px) 23px}\n.chapter-body h3{font-size:18px;margin:27px 0 12px}\n.table-scroll{overflow-x:auto;margin:16px 0;border-radius:7px}\ntable{min-width:400px;background:#fff;line-height:1.65}\nfigure{margin:18px 0 24px}\n.zoom-image{display:block;width:100%;padding:0;border:0;background:transparent;cursor:zoom-in;border-radius:10px;text-align:left}\n.zoom-image:hover{background:transparent}\n.zoom-image img{object-fit:contain;background:#fff;max-height:none}\nfigcaption{display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px}\nfigcaption .hint{color:#326fc0}\n.placeholder{padding:10px 13px;border:1px dashed #c9d8e9;border-radius:8px;background:#fafcff;font-size:14px;color:#536d87}\ndialog{border:0;border-radius:14px;width:min(95vw,1500px);max-width:95vw;max-height:94vh;padding:15px;background:#fff;color:#173957;box-shadow:0 18px 70px #10294755}\ndialog::backdrop{background:#10253cbb}\n.dialog-head{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:10px}\ndialog img{width:auto;max-width:100%;max-height:78vh;object-fit:contain;margin:auto;border-radius:5px}\ndialog p{margin:0;font-weight:600}\nfooter{padding-top:0}\n@media(max-width:980px){.layout{grid-template-columns:200px minmax(0,1fr);gap:14px;padding:20px 15px}.quick-start{grid-template-columns:repeat(3,minmax(0,1fr))}}\n@media(max-width:760px){html{scroll-padding-top:12px}header{position:static}.layout{display:block;padding:12px}aside{position:static;max-height:none;margin-bottom:12px}aside ul{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:2px}main{padding:20px 14px}.chapter{scroll-margin-top:10px}.chapter summary{padding:13px}.chapter summary h2{font-size:17px}.chapter-body{padding:6px 14px 17px}.quick-start{grid-template-columns:repeat(2,minmax(0,1fr))}}\n@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}*{transition:none!important}}\n@media print{@page{margin:15mm}html{scroll-behavior:auto}body{font-size:10pt;background:white}header,aside,.toolbar,dialog,.hint{display:none!important}.layout{display:block;padding:0;max-width:none}main{padding:0;box-shadow:none}.chapter{border:0;border-radius:0;overflow:visible;margin:16px 0}.chapter summary{padding:8px 0;background:white;border:0!important}.chapter summary::after{display:none}.chapter-body{display:block!important;padding:0}.chapter summary h2{font-size:16pt}.chapter-body h3{break-after:avoid}.chapter summary{break-after:avoid}.zoom-image{border:0;padding:0}.zoom-image img{max-height:175mm;width:auto;max-width:100%;margin:auto}figure{break-inside:avoid}.table-scroll{overflow:visible}table{min-width:0;font-size:9pt}thead{display:table-header-group}tr{break-inside:avoid}.quick-start{display:flex;flex-wrap:wrap}.quick-start a{padding:4px 9px}footer{padding-top:12px}}\n'
JS='\n(()=>{"use strict";\nconst chapters=Array.from(document.querySelectorAll("details.chapter"));\nconst nav=Array.from(document.querySelectorAll("aside a[href^=\'#chapter-\']"));\nconst go=(hash,scroll=true)=>{\n  if(!hash||hash==="#top")return;\n  const id=hash.slice(1),target=document.getElementById(id);\n  if(!target)return;\n  const chapter=target.closest("details.chapter");\n  if(chapter)chapter.open=true;\n  nav.forEach(a=>{if(a.getAttribute("href")===hash)a.setAttribute("aria-current","location");else a.removeAttribute("aria-current")});\n  if(scroll)requestAnimationFrame(()=>target.scrollIntoView({block:"start",behavior:"auto"}));\n};\ndocument.getElementById("expand-all").addEventListener("click",()=>chapters.forEach(c=>c.open=true));\ndocument.getElementById("collapse-all").addEventListener("click",()=>chapters.forEach(c=>c.open=false));\ndocument.getElementById("print-guide").addEventListener("click",()=>window.print());\ndocument.querySelectorAll("a[href^=\'#\']").forEach(a=>a.addEventListener("click",()=>go(a.getAttribute("href"),false)));\nwindow.addEventListener("hashchange",()=>go(location.hash));\nif(location.hash)go(location.hash);\nconst dialog=document.getElementById("image-dialog"),large=document.getElementById("large-image"),caption=document.getElementById("large-caption");\ndocument.querySelectorAll(".zoom-image").forEach(b=>b.addEventListener("click",()=>{\n const img=b.querySelector("img");large.src=img.getAttribute("src");large.alt=img.alt;caption.textContent=img.alt;\n if(typeof dialog.showModal==="function")dialog.showModal();else window.open(img.getAttribute("src"),"_blank","noopener");\n}));\ndocument.getElementById("close-image").addEventListener("click",()=>dialog.close());\ndialog.addEventListener("click",e=>{if(e.target===dialog)dialog.close()});\ndialog.addEventListener("close",()=>large.removeAttribute("src"));\nlet beforePrint=null;\nwindow.addEventListener("beforeprint",()=>{if(beforePrint===null)beforePrint=chapters.map(c=>c.open);chapters.forEach(c=>c.open=true)});\nwindow.addEventListener("afterprint",()=>{if(beforePrint!==null){chapters.forEach((c,i)=>c.open=beforePrint[i]);beforePrint=null}});\n})();\n'

RETURN_APP_JS='\n(()=>{const link=document.getElementById("return-app");\n if(location.protocol==="file:"){\n   link.setAttribute("href","#top");\n   link.addEventListener("click",e=>{e.preventDefault();alert("当前为独立离线教程。请返回桌面启动台，启动工作空间后再点击使用教程，即可返回应用首页。")});\n }\n})();\n'
IMAGE_RE=re.compile(r'!\[([^\]]*)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)')
LINK_RE=re.compile(r'\[([^\]]+)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)')
ANCHOR_RE=re.compile(r'<a\s+id="([A-Za-z][A-Za-z0-9_-]*)"\s*></a>')
COLOR_RE=re.compile(r'<span\s+style="color:(#[0-9a-fA-F]{6})">([^<>]*)</span>')

def safe_href(raw,image=False,guide=GUIDE):
    raw=raw.strip()
    try: p=urlsplit(raw)
    except ValueError: return None
    if not raw or any(ord(c)<32 for c in raw): return None
    if p.scheme in ("https","http") and not image and p.netloc and not p.username: return raw
    if p.scheme or p.netloc or raw.startswith(("/","\\")): return None
    if raw.startswith("#") and not image:
        return raw if re.fullmatch(r"#[A-Za-z][A-Za-z0-9_-]*",raw) else None
    decoded=unquote(p.path)
    if not decoded or "\\" in decoded or p.query or any(x in ("..",".") for x in decoded.split("/")): return None
    path=(Path(guide)/decoded).resolve()
    try: path.relative_to(Path(guide).resolve())
    except ValueError: return None
    if image and (not decoded.startswith("images/") or path.suffix.lower() not in (".png",".jpg",".jpeg",".svg",".webp",".gif") or not path.is_file()): return None
    return quote(decoded,safe="/._-") + ("#"+quote(p.fragment) if p.fragment else "")

def inline(text,guide=GUIDE,allow_links=True):
    tokens=[]
    def hold(s):
        i=len(tokens);tokens.append(s);return f"\x01{i}\x02"
    text=re.sub(r"`([^`]+)`",lambda m:hold("<code>"+escape(m.group(1))+"</code>"),text)
    text=COLOR_RE.sub(lambda m:hold(f'<span style="color:{m.group(1)}">{escape(m.group(2))}</span>'),text)
    if allow_links:
        def link(m):
            href=safe_href(m.group(2),guide=guide)
            # Render the bold quick-start number and other inline label markup.
            label=inline(m.group(1),guide,False)
            return hold(f'<a href="{escape(href,quote=True)}">{label}</a>') if href else hold(label)
        text=LINK_RE.sub(link,text)
    text=re.sub(r"\\([\\`*_{}\[\]()#+.!|>~-])",lambda m:hold(escape(m.group(1))),text)
    text=escape(text)
    text=re.sub(r"\*\*([^*]+)\*\*",r"<strong>\1</strong>",text)
    text=re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)",r"<em>\1</em>",text)
    return re.sub(r"\x01(\d+)\x02",lambda m:tokens[int(m.group(1))],text)

def blocks(lines,guide):
    out=[];i=0
    def cells(line):
        return [c.strip() for c in re.split(r"(?<!\\)\|",line.strip().strip("|"))]
    while i<len(lines):
        line=lines[i].strip()
        if not line: i+=1;continue
        if line.startswith("```"):
            code=[];i+=1
            while i<len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i]);i+=1
            out.append("<pre><code>"+escape("\n".join(code))+"</code></pre>");i+=1;continue
        m=re.fullmatch(r"(#{1,6})\s+(.+)",line)
        if m:
            tag="h"+str(len(m.group(1)))
            out.append(f"<{tag}>"+inline(m.group(2),guide)+f"</{tag}>");i+=1;continue
        m=ANCHOR_RE.fullmatch(line)
        if m:
            out.append(f'<span id="{m.group(1)}"></span>');i+=1;continue
        m=IMAGE_RE.fullmatch(line)
        if m:
            alt,url,title=m.groups();href=safe_href(url,True,guide)
            if href:
                a=escape(alt,quote=True);src=escape(href,quote=True)
                hint=escape(title or "点击放大查看")
                out.append(f'<figure><button type="button" class="zoom-image" aria-label="放大：{a}"><img src="{src}" alt="{a}" loading="eager"></button><figcaption><span>{escape(alt)}</span><span class="hint">{hint}</span></figcaption></figure>')
            else: out.append("<p>"+escape(alt)+"（图片路径不可用）</p>")
            i+=1;continue
        if line.startswith("|") and i+1<len(lines) and re.fullmatch(r"[\s|:\-]+",lines[i+1]) and "-" in lines[i+1]:
            heads=cells(line);i+=2;rows=[]
            while i<len(lines) and lines[i].strip().startswith("|"):
                rows.append(cells(lines[i]));i+=1
            out.append('<div class="table-scroll"><table><thead><tr>'+"".join("<th>"+inline(c,guide)+"</th>" for c in heads)+"</tr></thead><tbody>"+"".join("<tr>"+"".join("<td>"+inline(c,guide)+"</td>" for c in row)+"</tr>" for row in rows)+"</tbody></table></div>");continue
        if line.startswith("> "):
            out.append("<blockquote>"+inline(line[2:],guide)+"</blockquote>");i+=1;continue
        lm=re.match(r"^(-|\d+[.)])\s+(.+)$",line)
        if lm:
            tag="ul" if lm.group(1)=="-" else "ol";items=[]
            first=lm.group(1)
            while i<len(lines):
                lm=re.match(r"^(-|\d+[.)])\s+(.+)$",lines[i].strip())
                if not lm or (lm.group(1)=="-")!=(tag=="ul"):break
                items.append("<li>"+inline(lm.group(2),guide)+"</li>");i+=1
            start=f' start="{int(first[:-1])}"' if tag=="ol" and first[:-1]!="1" else ""
            out.append("<"+tag+start+">"+"".join(items)+"</"+tag+">");continue
        if line.startswith("QUICK START"):
            cls=' class="kicker"'
        elif re.fullmatch(r'(?:\[[^\]]+\]\([^)]+\)){2,}',line):
            out.append('<nav class="quick-start" aria-label="新手上手路线">'+inline(line,guide)+'</nav>');i+=1;continue
        elif line.startswith("**截图预留：**"):
            cls=' class="placeholder"'
        else: cls=""
        out.append("<p"+cls+">"+inline(line,guide)+"</p>");i+=1
    return "".join(out)

def atomic_write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".guide-",suffix=".tmp",dir=str(path.parent))
    try:
        with os.fdopen(fd,"wb") as handle: handle.write(data)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def render(source=SOURCE,target=None):
    source=Path(source);guide=source.parent
    target=Path(target) if target is not None else guide/"index.html"
    lines=source.read_text(encoding="utf-8-sig").splitlines()
    intro=[];navigation=[];sections=[];current=intro
    pending_anchor=None
    for line in lines:
        stripped=line.strip()
        a=ANCHOR_RE.fullmatch(stripped)
        if a:
            if a.group(1).startswith("chapter-"):
                pending_anchor=a.group(1)
            else:
                current.append(line)  # preserve subsection anchors in the new PM guide
            continue
        m=re.fullmatch(r"##\s+(.+)",stripped)
        if m:
            title=m.group(1)
            if title=="使用导航":
                navigation=[];current=navigation
                # The V2 source places chapter-01's anchor before the navigation.
                # Retain it until the actual first numbered chapter, not the TOC.
                continue
            number=re.match(r"(\d{2})\.\s",title)
            anchor=f"chapter-{number.group(1)}" if number else pending_anchor or f"chapter-{len(sections)+1:02d}"
            current=[]
            sections.append((anchor,title,current))
            pending_anchor=None
            continue
        # Keep notes following the navigation list in the main article.
        if current is navigation and stripped and not stripped.startswith("- ["):
            current=intro
        current.append(line)
    ids=[anchor for anchor,_,_ in sections]
    if len(set(ids))!=len(ids): raise ValueError("教程章节锚点重复")
    toc=blocks(navigation,guide) if any(x.strip() for x in navigation) else "<ul>"+"".join(f'<li><a href="#{a}">{escape(t)}</a></li>' for a,t,_ in sections)+"</ul>"
    article='<div class="intro">'+blocks(intro,guide)+'</div>'
    for i,(anchor,title,body) in enumerate(sections):
        opened=" open" if i==0 else ""
        article+=f'<details class="chapter" id="{escape(anchor,quote=True)}"{opened}><summary><h2>{inline(title,guide)}</h2></summary><div class="chapter-body">'+blocks(body,guide)+'</div></details>'
    content=(
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>TradePilot AI · 用户使用教程 V2.3</title><style>'+CSS+'</style></head><body id="top">'
        '<header><div class="brand"><strong>TradePilot AI</strong><small>USER GUIDE · V2.3 · RC7.7</small></div>'
        '<nav class="toolbar" aria-label="教程工具"><a href="/" id="return-app">返回应用首页</a><button type="button" id="expand-all">全部展开</button><button type="button" id="collapse-all">全部收起</button><button type="button" id="print-guide">打印教程</button><a href="#top">返回顶部</a></nav></header>'
        '<div class="layout"><aside aria-label="章节目录"><h2>使用导航</h2>'+toc+'</aside><main>'+article+'</main></div>'
        '<footer>TradePilot AI · 用户使用教程 V2.3 · RC7.7</footer>'
        '<dialog id="image-dialog" aria-labelledby="large-caption"><div class="dialog-head"><p id="large-caption">图片预览</p><button type="button" id="close-image" aria-label="关闭图片预览">关闭 ✕</button></div><img id="large-image" alt=""></dialog>'
        '<script>'+JS+RETURN_APP_JS+'</script></body></html>'
    )
    atomic_write(target,content.encode("utf-8"))
    return target

def refresh_guide():
    """Regenerate the editable offline guide and sync the existing served guide."""
    path=render()
    dist=ROOT/"dist"/"guide"
    if dist.is_dir():
        source_text=SOURCE.read_text(encoding="utf-8-sig")
        for match in IMAGE_RE.finditer(source_text):
            href=safe_href(match.group(2),True,GUIDE)
            if href:
                rel=unquote(urlsplit(href).path)
                atomic_write(dist/rel,(GUIDE/rel).read_bytes())
        atomic_write(dist/SOURCE.name,SOURCE.read_bytes())
        atomic_write(dist/"index.html",path.read_bytes())
    return path

def open_guide(workspace=None):
    path=refresh_guide() if SOURCE.is_file() else GUIDE/"index.html"
    if workspace:
        return open_workspace(workspace,"/guide/")
    if not path.is_file(): raise FileNotFoundError("使用教程未找到。")
    return open_html(path)

if __name__=="__main__": print(refresh_guide())
