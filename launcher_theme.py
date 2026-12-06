"""Launcher-only preferences. Common image files are normalized locally."""
import json
import base64
import os
import subprocess
import tempfile
import shutil
from pathlib import Path

DEFAULTS={"wallpaper":"aurora","alpha":100,"motion":True,"auto_start":True,"auto_browser":True}
WALLPAPERS={"aurora":"晴空流光","porcelain":"冰瓷浅蓝","ocean":"蔚蓝海岸","custom":"自定义壁纸"}
SCALES={"100":1.0,"85":.85,"75":.75,"125":1.25,"150":1.5,"175":1.75,"200":2.0,"225":2.25,"250":2.5,"300":3.0}
def windows_convert(source,target,w,h):
    command=r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$src=[System.Drawing.Image]::FromFile($env:TP_IMG_SOURCE)
try {
 if ([int64]$src.Width*[int64]$src.Height -gt 50000000) {throw 'Image too large'}
 $w=[int]$env:TP_IMG_W; $h=[int]$env:TP_IMG_H
 $bmp=New-Object System.Drawing.Bitmap -ArgumentList $w,$h
 try {
  $g=[System.Drawing.Graphics]::FromImage($bmp)
  try {
   $g.Clear([System.Drawing.Color]::White)
   $g.InterpolationMode=[System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
   $scale=[Math]::Max($w/[double]$src.Width,$h/[double]$src.Height)
   $sw=[single]($w/$scale);$sh=[single]($h/$scale)
   $sx=[single](($src.Width-$sw)/2);$sy=[single](($src.Height-$sh)/2)
   $dst=New-Object System.Drawing.RectangleF -ArgumentList 0,0,$w,$h
   $crop=New-Object System.Drawing.RectangleF -ArgumentList $sx,$sy,$sw,$sh
   $g.DrawImage($src,$dst,$crop,[System.Drawing.GraphicsUnit]::Pixel)
   $bmp.Save($env:TP_IMG_TARGET,[System.Drawing.Imaging.ImageFormat]::Png)
  } finally {$g.Dispose()}
 } finally {$bmp.Dispose()}
} finally {$src.Dispose()}
"""
    exe=shutil.which("powershell.exe")
    if not exe:raise ValueError("没有找到 Windows 图片转换组件，请使用安装了 Pillow 的 Python。")
    env=os.environ|{"TP_IMG_SOURCE":str(source),"TP_IMG_TARGET":str(target),"TP_IMG_W":str(w),"TP_IMG_H":str(h)}
    result=subprocess.run([exe,"-NoProfile","-NonInteractive","-EncodedCommand",
                           base64.b64encode(command.encode("utf-16-le")).decode("ascii")],
                          env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=25)
    if result.returncode or not target.is_file():
        raise ValueError("Windows 无法转换这张图片，请尝试普通 PNG/JPG/BMP；WebP 可能需要 Pillow。")

class Preferences:
    def __init__(self,root):
        self.root=Path(root)
        self.folder=self.root/"backend"/"data"
        self.file=self.folder/"launcher_preferences.json"
        self.custom=self.folder/"launcher_wallpaper"
        self.assets=self.root/"launcher_assets"
        self.values=dict(DEFAULTS)
        try:
            raw=json.loads(self.file.read_text(encoding="utf-8"))
            if isinstance(raw,dict):
                if raw.get("wallpaper") in WALLPAPERS:self.values["wallpaper"]=raw["wallpaper"]
                if type(raw.get("alpha")) is int:self.values["alpha"]=min(100,max(70,raw["alpha"]))
                for key in ("motion","auto_start","auto_browser"):
                    if type(raw.get(key)) is bool:self.values[key]=raw[key]
        except (OSError,ValueError,TypeError):pass
        if self.values["wallpaper"]=="custom" and not (self.custom/"custom_100.png").is_file():
            self.values["wallpaper"]="aurora"
    def save(self):
        self.folder.mkdir(parents=True,exist_ok=True)
        fd,temp=tempfile.mkstemp(prefix=".launcher-",suffix=".json",dir=self.folder)
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(self.values,f,ensure_ascii=False,indent=2)
            os.replace(temp,self.file)
        finally:
            if os.path.exists(temp):os.unlink(temp)
    def images(self,scale):
        key=self.values["wallpaper"]
        folder=self.custom if key=="custom" else self.assets
        return folder/f"{key}_{scale}.png",folder/f"{key}_thumb_{scale}.png"

    def import_wallpaper(self,source,scale="100"):
        return import_hd_wallpaper(source,self.custom,scale)


def _fit(source,target,w,h):
    try:
        from PIL import Image, ImageOps
    except ImportError:
        if os.name=="nt":
            windows_convert(source,target,w,h)
            return
        raise ValueError("当前环境需要 Pillow 或 Windows 图片组件才能转换壁纸。")
    with Image.open(source) as raw:
        if raw.width*raw.height>50_000_000:
            raise ValueError("图片像素过大，请先缩小。")
        im=ImageOps.exif_transpose(raw).convert("RGB")
        ImageOps.fit(im,(w,h),method=Image.Resampling.LANCZOS).save(target,"PNG")

def _variant(source,folder,key):
    factor=SCALES[key]
    for stem,w,h in [("custom",960,600),("custom_thumb",244,69)]:
        target=folder/f"{stem}_{key}.png"
        if source.resolve()==target.resolve():
            continue
        _fit(source,target,round(w*factor),round(h*factor))

def import_hd_wallpaper(source,folder,scale="100"):
    source=Path(source).resolve()
    folder=Path(folder)
    if source.suffix.lower() not in {".png",".jpg",".jpeg",".bmp",".gif",".webp"} or not source.is_file():
        raise ValueError("请选择常见图片文件。")
    if source.stat().st_size>40*1024*1024:
        raise ValueError("请选择 40 MB 以下的图片。")
    folder.mkdir(parents=True,exist_ok=True)
    if scale not in SCALES: scale="100"
    with tempfile.TemporaryDirectory(prefix=".wall-hd-",dir=folder) as temp:
        temp=Path(temp)
        master=temp/"custom_master.png"
        # Keep a 3x normalized master; do not downsample to 960x600 first.
        _fit(source,master,2880,1800)
        for key in dict.fromkeys(("100",scale)):
            _variant(master,temp,key)
        # Invalidate only derived custom wallpapers; no business data is touched.
        for key in SCALES:
            for stem in ("custom","custom_thumb"):
                old=folder/f"{stem}_{key}.png"
                if not (temp/old.name).is_file() and old.is_file():
                    old.unlink()
        for img in temp.glob("*.png"):
            os.replace(img,folder/img.name)
    return "custom"

def ensure_custom_variant(folder,key):
    folder=Path(folder)
    target=folder/f"custom_{key}.png"
    thumb=folder/f"custom_thumb_{key}.png"
    if target.is_file() and thumb.is_file():
        return target,thumb
    # Compatible with previous Studio revisions. Old 1x images cannot recover
    # lost source detail; re-importing the original photograph restores that.
    source=next((p for p in (folder/"custom_master.png",folder/"custom_100.png",
                           folder/"wall_100.png",folder.parent/"launcher-wallpaper.png")
                 if p.is_file()),None)
    if source is None:
        raise ValueError("未找到自定义壁纸，请重新导入。")
    folder.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".wall-dpi-",dir=folder) as td:
        td=Path(td)
        _variant(source,td,key)
        for p in td.glob("*.png"):
            os.replace(p,folder/p.name)
    return target,thumb
