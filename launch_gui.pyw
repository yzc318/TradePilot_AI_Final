"""TradePilot Studio — blue/white native launcher. Runs without a browser or extra pip packages."""
from pathlib import Path
import json, math, os, queue, sys, threading, time, webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox, font
from launcher_service import Controller, ROOT, BACK, DATA, LOG, PIP_LOG, RELEASE, MIGRATION
from launcher_theme import import_hd_wallpaper, ensure_custom_variant
from launcher_render import enable_dpi, display_scale, RetainedCanvas, ease
from launcher_guide import open_guide, GUIDE
from launcher_ai_config import show_ai_config
from launcher_browser import open_workspace, workspace_url

def import_wallpaper(source, folder, scale="100"):
    return import_hd_wallpaper(source,folder,scale)

ASSETS=ROOT/"launcher_assets"
PREF=DATA/"launcher_preferences.json"
WALL=DATA/"launcher_wallpaper"
DEFAULTS={"theme":"aurora","alpha":100,"motion":True,"auto_start":True,"auto_browser":True}

def load_prefs():
    p=DEFAULTS.copy()
    try:
        raw=json.loads(PREF.read_text(encoding="utf-8"))
        theme=raw.get("theme",raw.get("wallpaper"))
        if theme in ("aurora","porcelain","custom"): p["theme"]=theme
        if type(raw.get("alpha")) is int: p["alpha"]=min(100,max(70,raw["alpha"]))
        for key in ("motion","auto_start","auto_browser"):
            if type(raw.get(key)) is bool: p[key]=raw[key]
    except (OSError,ValueError,AttributeError): pass
    if p["theme"]=="custom" and not any(f.exists() for f in (WALL/"custom_master.png",WALL/"custom_100.png",WALL/"wall_100.png",DATA/"launcher-wallpaper.png")):
        p["theme"]="aurora"
    return p

def blend(a,b,t):
    return "#"+"".join(f"{round(int(a[i:i+2],16)*(1-t)+int(b[i:i+2],16)*t):02x}" for i in (1,3,5))

class Studio:
    def __init__(self, win, auto=True):
        self.win=win
        self.prefs=load_prefs()
        self.ctrl=Controller()
        self.events=queue.Queue()
        self.state="idle"
        self.stage=-1
        self.detail="准备就绪，点击启动进入工作空间。"
        self.url=None
        self.closing=False
        self.importing=False
        self.buttons={}
        self.order=[]
        self.hover=None
        self.focus=None
        self.pressed=None
        self.save_job=None
        self.notice=""
        self.notice_until=0
        self.started=None
        self.progress=0.
        self.slider_drag=False
        self.phase=0.
        self.imgs={}
        self.metrics={}
        self.last_tick=time.monotonic()
        self.dt=1/60
        self.last_signature=None
        self.frame_count=0
        self.scale,sw,sh=display_scale(win)
        self.key=str(round(self.scale*100))
        self.width,self.height=round(960*self.scale),round(600*self.scale)
        win.title("TradePilot AI  |  Studio HD")
        win.configure(bg="#eaf3ff")
        win.resizable(False,False)
        win.geometry(f"{self.width}x{self.height}+{max(0,(sw-self.width)//2)}+{max(0,(sh-self.height)//2-30)}")
        try:
            self.icon=tk.PhotoImage(file=str(ASSETS/"icon.png"))
            win.iconphoto(True,self.icon)
            if os.name=="nt" and (ASSETS/"app_icon.ico").exists():
                win.iconbitmap(str(ASSETS/"app_icon.ico"))
        except tk.TclError: pass
        families=set(font.families(win))
        self.family=next((x for x in ("Microsoft YaHei UI","Microsoft YaHei","Noto Sans CJK SC","PingFang SC","Arial") if x in families),"TkDefaultFont")
        self.latin="Segoe UI" if "Segoe UI" in families else "DejaVu Sans"
        self.c=RetainedCanvas(tk.Canvas(win,width=self.width,height=self.height,highlightthickness=0,bg="#edf5ff"))
        self.c.pack()
        self.c.bind("<Motion>",self.motion)
        self.c.bind("<Leave>",self.leave)
        self.c.bind("<ButtonPress-1>",self.press)
        self.c.bind("<ButtonRelease-1>",self.release)
        win.bind("<Tab>",self.tab)
        win.bind("<Shift-Tab>",lambda e:self.tab(e,-1))
        win.bind("<Return>",self.enter)
        win.bind("<space>",self.enter)
        win.bind("<Escape>",lambda e:self.stop() if self.state=="starting" else None)
        win.bind("<Left>",lambda e:self.adjust_alpha(-5) if self.focus=="alpha" else None)
        win.bind("<Right>",lambda e:self.adjust_alpha(5) if self.focus=="alpha" else None)
        win.protocol("WM_DELETE_WINDOW",self.close)
        self.load_images()
        self.apply_alpha()
        self.draw()
        win.after(16,self.tick)
        if auto and self.prefs["auto_start"]: win.after(250,self.start)

    def s(self,x): return x*self.scale
    def xy(self,seq): return [self.s(x) for x in seq]
    def f(self,size,bold=False,latin=False):
        return (self.latin if latin else self.family,-max(9,round(size*self.scale)),"bold" if bold else "normal")
    def text(self,x,y,t,size=14,color="#223c60",bold=False,anchor="w",latin=False,**kw):
        return self.c.create_text(self.s(x),self.s(y),text=t,fill=color,font=self.f(size,bold,latin),anchor=anchor,**kw)
    def line(self,*coords,color="#dce7f4",width=1,**kw):
        return self.c.create_line(*self.xy(coords),fill=color,width=max(1,self.s(width)),**kw)
    def oval(self,x1,y1,x2,y2,fill,outline="",width=1):
        return self.c.create_oval(*self.xy((x1,y1,x2,y2)),fill=fill,outline=outline,width=self.s(width))
    def rr(self,x1,y1,x2,y2,r,fill,outline="",width=1):
        r=min(r,(x2-x1)/2,(y2-y1)/2)
        points=(x1+r,y1,x2-r,y1,x2,y1,x2,y1+r,x2,y2-r,x2,y2,x2-r,y2,
                x1+r,y2,x1,y2,x1,y2-r,x1,y1+r,x1,y1,x1+r,y1)
        return self.c.create_polygon(*self.xy(points),smooth=True,splinesteps=18,fill=fill,outline=outline,width=self.s(width))
    def image(self,x,y,key):
        self.c.create_image(self.s(x),self.s(y),anchor="nw",image=self.imgs[key])
    def icon_draw(self,name,x,y,color,size=18):
        # Line icons, centered at x/y; a unified 24px grid.
        k=size/24
        def l(points,closed=False):
            pts=[(x+(a-12)*k,y+(b-12)*k) for a,b in points]
            if closed:pts.append(pts[0])
            self.line(*(v for pair in pts for v in pair),color=color,width=1.65,capstyle="round",joinstyle="round")
        if name=="play": l([(8,5),(19,12),(8,19)],True)
        elif name=="stop": l([(6,6),(18,6),(18,18),(6,18)],True)
        elif name=="open":
            l([(11,5),(19,5),(19,13)]);l([(19,5),(10,14)]);l([(15,10),(15,19),(5,19),(5,8),(10,8)])
        elif name=="check": l([(5,12),(10,17),(19,7)])
        elif name=="image":
            l([(3,5),(21,5),(21,19),(3,19)],True);l([(4,17),(10,11),(13,14),(16,10),(21,16)]);self.oval(x-5*k,y-5*k,x-2*k,y-2*k,color)
        elif name=="folder": l([(3,7),(9,7),(11,9),(21,9),(21,19),(3,19)],True)
        elif name=="log":
            l([(6,3),(15,3),(19,7),(19,21),(6,21)],True);l([(14,3),(14,8),(19,8)])
            for yy in (12,16):l([(9,yy),(16,yy)])
        elif name=="key":
            self.oval(x-8*k,y-7*k,x+1*k,y+2*k,"",color,1.7);l([(11,11),(20,20),(20,16),(17,16)])
        elif name=="link":
            l([(9,7),(12,4),(17,4),(20,7),(20,11),(16,15)]);l([(15,17),(12,20),(7,20),(4,17),(4,13),(8,9)]);l([(8,16),(16,8)])
        elif name=="spark":
            l([(12,2),(14,9),(21,12),(14,15),(12,22),(10,15),(3,12),(10,9)],True)
        elif name=="arrow":l([(5,12),(19,12)]);l([(14,7),(19,12),(14,17)])
        elif name=="refresh":
            l([(19,7),(19,3),(15,3)]);l([(19,7),(15,4),(9,4),(5,8),(4,13),(7,18),(13,20),(18,17)])
    def load_images(self):
        theme=self.prefs["theme"]
        try:
            if theme=="custom":
                back,thumb=ensure_custom_variant(WALL,self.key)
            else:
                back=ASSETS/f"{theme}_{self.key}.png";thumb=ASSETS/f"{theme}_thumb_{self.key}.png"
            imgs={"bg":tk.PhotoImage(file=str(back)),"thumb":tk.PhotoImage(file=str(thumb)),
                  "glass":tk.PhotoImage(file=str(ASSETS/f"glass_{self.key}.png"))}
            self.imgs=imgs
        except (tk.TclError,OSError,ValueError,RuntimeError):
            self.prefs["theme"]="aurora"
            self.imgs={"bg":tk.PhotoImage(file=str(ASSETS/f"aurora_{self.key}.png")),
                       "thumb":tk.PhotoImage(file=str(ASSETS/f"aurora_thumb_{self.key}.png")),
                       "glass":tk.PhotoImage(file=str(ASSETS/f"glass_{self.key}.png"))}
    def apply_alpha(self):
        try:self.win.attributes("-alpha",self.prefs["alpha"]/100)
        except tk.TclError:self.toast("当前窗口系统不支持透明度。")
    def schedule_save(self):
        if self.save_job:self.win.after_cancel(self.save_job)
        self.save_job=self.win.after(300,self.save)
    def save(self):
        self.save_job=None
        try:
            DATA.mkdir(parents=True,exist_ok=True)
            tmp=PREF.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.prefs,ensure_ascii=False,indent=2),encoding="utf-8")
            os.replace(tmp,PREF)
        except OSError:self.toast("外观偏好保存失败，请检查目录权限。")
    def toast(self,msg):
        self.notice=str(msg)
        self.notice_until=time.monotonic()+5
    def choose_theme(self,theme):
        self.prefs["theme"]=theme;self.load_images();self.schedule_save()
        self.toast("壁纸已更新")
    def select_wallpaper(self):
        if self.importing:return
        path=filedialog.askopenfilename(parent=self.win,title="选择桌面启动台壁纸",
            filetypes=[("图片","*.png *.jpg *.jpeg *.bmp *.gif *.webp"),("全部文件","*.*")])
        if path:self.begin_wallpaper(path)
    def begin_wallpaper(self,path):
        if self.importing:return
        self.importing=True;self.toast("正在处理壁纸…")
        def worker():
            try:self.events.put(("wallpaper",import_wallpaper(path,WALL,self.key)))
            except Exception as exc:self.events.put(("wallpaper_error",str(exc)))
        threading.Thread(target=worker,daemon=True).start()
    def adjust_alpha(self,delta=None,value=None):
        self.prefs["alpha"]=max(70,min(100,int(value if value is not None else self.prefs["alpha"]+delta)))
        self.apply_alpha();self.schedule_save()
    def toggle(self,key):
        self.prefs[key]=not self.prefs[key];self.schedule_save()
    def start(self):
        if self.ctrl.running:return
        self.state="starting";self.stage=0;self.detail="正在检查 Python 环境";self.progress=0;self.url=None
        if not self.ctrl.start():self.state="idle"
    def stop(self):
        if self.ctrl.running and self.state!="stopping":
            self.state="stopping";self.detail="正在安全停止服务…";self.ctrl.stop()
    def close(self):
        if self.closing:return
        self.save()
        self.closing=True
        if self.ctrl.running:
            self.stop()
        else:self.win.destroy()
    def open_url(self,path="/"):
        if self.state!="ready" or not self.url:
            self.toast("请先启动服务。");return
        target=workspace_url(self.url,path)
        try:
            method=open_workspace(self.url,path)
            self.toast("已请求打开："+target)
        except Exception:
            self.navigation_help("工作空间",target)
    def navigation_help(self,title,target):
        try:
            self.win.clipboard_clear();self.win.clipboard_append(str(target))
        except Exception:pass
        messagebox.showwarning("打开"+title,
            "未能直接打开。请复制以下完整地址到浏览器地址栏：\n\n"+str(target),
            parent=self.win)
    def open_file(self,path):
        path=Path(path)
        try:
            if not path.exists():self.toast("尚无可查看的文件。");return
            if os.name=="nt":
                if path.is_dir():os.startfile(str(path))
                else:__import__("subprocess").Popen(["notepad.exe",str(path)],creationflags=getattr(__import__("subprocess"),"CREATE_NO_WINDOW",0))
            elif sys.platform=="darwin":__import__("subprocess").Popen(["open",str(path)])
            else:webbrowser.open(path.as_uri())
        except OSError as exc:self.toast(str(exc))
    def show_guide(self):
        try:
            open_guide(self.url if self.state=="ready" and self.url else None)
            self.toast("已请求打开使用教程")
        except Exception:
            target=workspace_url(self.url,"/guide/") if self.state=="ready" and self.url else str(GUIDE/"index.html")
            self.navigation_help("使用教程",target)
    def configure(self):
        try:
            if not (BACK/".env").exists():
                __import__("shutil").copyfile(BACK/".env.example",BACK/".env")
            show_ai_config(self.win, BACK/".env", self.open_file)
        except OSError as exc:self.toast(str(exc))
    def copy_url(self):
        if self.url and self.state=="ready":
            self.win.clipboard_clear();self.win.clipboard_append(self.url);self.toast("访问地址已复制")
    def button(self,key,rect,label,action,kind="light",enabled=True,icon=None):
        # State is retained between frames; labels and event regions are re-created from current state.
        prev=self.buttons.get(key,{})
        hover=prev.get("level",0.)
        target=1. if self.hover==key and enabled else 0.
        hover=ease(hover,target,self.dt,.045) if self.prefs["motion"] else target
        press_target=1. if self.pressed==key and enabled else 0.
        press_level=ease(prev.get("press_level",0.),press_target,self.dt,.027) if self.prefs["motion"] else 0.
        self.buttons[key]={"rect":rect,"action":action,"enabled":enabled,"level":hover,"press_level":press_level}
        self.order.append(key)
        x1,y1,x2,y2=rect
        down=self.pressed==key and enabled
        if self.prefs["motion"]:
            inset=1.3*press_level
            x1+=inset;y1+=inset;x2-=inset;y2-=inset
        palettes={
            "primary":("#ffffff","#deebff","#204f9e","#ffffff"),
            "hero":("#325a96","#4370b2","#ffffff","#648ac2"),
            "light":("#f3f7fd","#e3eeff","#2b548a","#dce7f4"),
            "outline":("#ffffff","#eaf2ff","#2b548a","#dbe6f4"),
            "blue":("#245fc3","#1a50b1","#ffffff","#245fc3"),
            "plain":("#f7faff","#edf3fd","#2b548a","#e6edf7")
        }
        normal,hi,fg,edge=palettes[kind]
        fill=blend(normal,hi,hover)
        if not enabled:
            fill=blend(normal,"#d7e1ef",.50) if kind not in ("hero",) else "#355b91"
            fg="#8093b1" if kind!="hero" else "#a6bad7"
        if down or press_level:fill=blend(fill,hi,.72*(press_level if self.prefs["motion"] else 1.))
        if self.focus==key and enabled:edge="#63a3ff"
        self.rr(x1,y1,x2,y2,11,fill,edge,2 if self.focus==key else 1)
        cx=(x1+x2)/2;cy=(y1+y2)/2
        if icon:
            if label not in self.metrics:
                self.metrics[label]=font.Font(root=self.win,font=self.f(14,True)).measure(label)/self.scale
            text_width=self.metrics[label]
            left=cx-(text_width+25)/2
            self.icon_draw(icon,left+8.5,cy,fg,17)
            self.text(left+25,cy,label,14,fg,True,"w")
        else:self.text(cx,cy,label,13,fg,True,"center")
    def switch(self,key,x,y,label):
        on=self.prefs[key]
        prev=self.buttons.get(key,{})
        level=prev.get("level",1. if on else 0.)
        target=1. if on else 0.
        level=ease(level,target,self.dt,.055) if self.prefs["motion"] else target
        self.buttons[key]={"rect":(x,y-13,902,y+13),"action":lambda:self.toggle(key),"enabled":True,"level":level}
        self.order.append(key)
        self.text(x,y,label,13,"#38516e")
        self.rr(862,y-10,902,y+10,10,blend("#d5dfed","#2f6dce",level),"#6a9cde" if self.focus==key else "")
        pos=872+20*level
        self.oval(pos-7,y-7,pos+7,y+7,"#ffffff")
    def draw(self):
        self.c.begin();self.order=[]
        self.image(0,0,"bg");self.image(0,0,"glass")
        # Header — quiet wordmark, native title bar and release chip.
        self.rr(32,28,78,74,12,"#245fc3")
        self.c.create_polygon(*self.xy((42,48,69,36,61,66,54,56,48,60,49,51)),fill="#ffffff",outline="")
        self.c.create_polygon(*self.xy((49,51,69,36,54,56,48,60)),fill="#badbff",outline="")
        self.text(91,42,"TradePilot",24,"#18375f",True,latin=True)
        self.text(92,67,"AI  ·  桌面启动台",12,"#426283",False)
        self.text(928,38,"STUDIO / HD",11,"#55769b",True,"e",True)
        self.rr(807,50,930,76,13,"#f8fbff","#d5e3f5")
        self.oval(819,60,825,66,"#4a87de")
        self.text(833,63,"RC7.7  /  Day14",11,"#315a92",True,latin=True)
        # Hero: verified state and staged progress.
        self.text(55,125,"WORKSPACE  /  LOCAL",11,"#b5d1f8",True,latin=True)
        labels={"idle":("等待启动","#a7c5ec"),"starting":("正在启动","#9bd9ff"),"ready":("服务就绪","#79e2bb"),"stopping":("正在停止","#f5d39c"),"error":("启动异常","#ffc3bd")}
        status,dot=labels[self.state]
        self.rr(457,113,592,142,14,"#345a96")
        self.oval(469,123,477,131,dot)
        self.text(486,127,status,12,"#f1f7ff",True)
        titles={"idle":"开启你的工作空间","starting":"正在准备工作空间","ready":"工作空间已就绪","stopping":"正在安全停止","error":"服务需要检查"}
        self.text(55,169,titles[self.state],28,"#ffffff",True)
        self.text(55,204,self.detail[:70]+("…" if len(self.detail)>70 else ""),13,"#dceaff",width=self.s(530))
        self.rr(55,228,589,235,4,"#42669e")
        desired={"idle":0,"starting":(self.stage+1)/3*.85,"ready":1,"stopping":0,"error":0}[self.state]
        if self.prefs["motion"]: self.progress=ease(self.progress,desired,self.dt,.115)
        else:self.progress=desired
        if self.progress>.002:self.rr(55,228,55+534*self.progress,235,4,"#a9d7ff")
        if self.state=="starting" and self.prefs["motion"]:
            a=(math.sin(self.phase)+1)*.5
            xx=55+min(530,max(1,534*self.progress-24))*a
            self.rr(xx,228,min(589,xx+23),235,4,"#e4f4ff")
        stages=[("01","环境检查"),("02","运行依赖"),("03","服务就绪")]
        for i,(num,label) in enumerate(stages):
            x=55+i*180
            done=self.state=="ready" or (self.state=="starting" and i<self.stage)
            active=self.state=="starting" and i==self.stage
            self.oval(x,251,x+27,278,"#a9d7ff" if done else "#6486bc" if active else "#3b5d95")
            if done:self.icon_draw("check",x+13.5,264.5,"#234d8c",15)
            else:self.text(x+13.5,264.5,num,10,"#fff",True,"center",True)
            self.text(x+36,264.5,label,13,"#ffffff" if done or active else "#c4d5ed",done or active)
        self.rr(55,295,589,334,9,"#294b84","#45669d")
        self.icon_draw("link",72,314,"#a5cdf8",17)
        self.text(90,314,self.url if self.state=="ready" else "127.0.0.1  ·  等待服务就绪",13,"#e8f2ff",latin=self.state=="ready")
        self.button("copy",(501,301,582,328),"复制地址",self.copy_url,"hero",self.state=="ready")
        if self.state=="ready":
            main_label="打开工作空间";main_action=self.open_url;main_icon="open"
        elif self.state=="starting":
            main_label="正在启动…";main_action=self.start;main_icon="play"
        elif self.state=="stopping":
            main_label="正在停止…";main_action=self.start;main_icon="play"
        else:
            main_label="启动工作空间";main_action=self.start;main_icon="play"
        self.button("main",(55,351,402,401),main_label,main_action,"primary",self.state in ("idle","error","ready"),main_icon)
        self.button("stop",(414,351,589,401),"停止服务",self.stop,"hero",self.state in ("starting","ready"),"stop")
        self.text(55,420,"本地运行 · SQLite 持久化 · 关闭窗口将停止服务",11,"#dceaff")
        # Appearance — wallpaper visible behind glass, real overall-window opacity.
        self.text(655,125,"外观设置",19,"#193b65",True)
        self.text(902,125,"PERSONALIZE",9,"#8296af",True,"e",True)
        self.image(655,147,"thumb")
        self.rr(666,158,753,180,10,"#f8fbff")
        self.text(709.5,169,{"aurora":"晴空流光","porcelain":"冰瓷浅蓝","custom":"我的壁纸"}[self.prefs["theme"]],11,"#2a568d",True,"center")
        self.button("aurora",(655,220,733,251),"晴空",lambda:self.choose_theme("aurora"),"blue" if self.prefs["theme"]=="aurora" else "light")
        self.button("porcelain",(741,220,819,251),"冰瓷",lambda:self.choose_theme("porcelain"),"blue" if self.prefs["theme"]=="porcelain" else "light")
        self.button("wallpaper",(827,220,902,251),"自定义",self.select_wallpaper,"blue" if self.prefs["theme"]=="custom" else "light",not self.importing)
        self.text(655,275,"窗口透明度",13,"#38516e",True)
        self.text(902,275,f'{self.prefs["alpha"]}%',14,"#255fc4",True,"e",True)
        self.rr(655,296,902,302,3,"#dce7f5")
        xpos=655+247*(self.prefs["alpha"]-70)/30
        if xpos>655:self.rr(655,296,xpos,302,3,"#3975d5")
        self.oval(xpos-9,290,xpos+9,308,"#ffffff","#3975d5",2)
        self.buttons["alpha"]={"rect":(649,283,909,314),"action":lambda:None,"enabled":True,"level":0};self.order.append("alpha")
        if self.focus=="alpha": self.rr(649,284,909,315,7,"","#85afe7")
        self.text(655,324,"70% 更通透",10,"#657f9f");self.text(902,324,"100% 清晰",10,"#657f9f",anchor="e")
        self.line(655,339,902,339,color="#e4ebf5")
        self.switch("motion",655,357,"按钮与切换动效")
        self.switch("auto_start",655,389,"打开即自动启动")
        self.switch("auto_browser",655,421,"就绪后打开网页")
        # Quick actions across one horizontal tool rail.
        self.text(55,484,"快捷工具",13,"#345675",True)
        self.text(902,484,"LOCAL TOOLS",10,"#8aa0b8",True,"e",True)
        self.button("inquiries",(55,503,214,539),"智能询盘",lambda:self.open_url("/inquiries/"),"outline",self.state=="ready","open")
        self.button("logs",(225,503,384,539),"运行日志",lambda:self.open_file(LOG if LOG.exists() else PIP_LOG),"outline",True,"log")
        self.button("config",(395,503,554,539),"配置 AI",self.configure,"outline",True,"key")
        self.button("folder",(565,503,724,539),"项目文件夹",lambda:self.open_file(ROOT),"outline",True,"folder")
        self.button("guide",(735,503,905,539),"使用教程",self.show_guide,"blue",True,"log")
        self.text(32,580,"TRADEPILOT AI  /  那一头",10,"#57799f",True,latin=False)
        foot=self.notice if time.monotonic()<self.notice_until else "外观偏好保存在本机 · 不改变项目业务数据"
        self.text(928,580,foot,11,"#36587f",False,"e",width=self.s(630))
        self.c.end()
        self.frame_count+=1
        self.last_signature=self.signature()

    def signature(self):
        return (self.state,self.stage,self.detail,self.url,self.hover,self.focus,self.pressed,
                self.importing,tuple(sorted(self.prefs.items())),id(self.imgs.get("bg")),
                self.notice if time.monotonic()<self.notice_until else "")

    def needs_animation(self):
        if not self.prefs["motion"]:
            return False
        desired={"idle":0,"starting":(self.stage+1)/3*.85,"ready":1,"stopping":0,"error":0}[self.state]
        if self.state=="starting" or abs(self.progress-desired)>.006:
            return True
        for key,b in self.buttons.items():
            if key=="alpha":
                continue
            if key in ("motion","auto_start","auto_browser"):
                target=float(self.prefs[key])
            else:
                target=float(key==self.hover and b["enabled"])
            if abs(b.get("level",0.)-target)>.006:
                return True
            if abs(b.get("press_level",0.)-float(key==self.pressed and b["enabled"] and key not in ("motion","auto_start","auto_browser")))>.006:
                return True
        return False

    def hit(self,event):
        x,y=event.x/self.scale,event.y/self.scale
        for key in reversed(self.order):
            b=self.buttons[key];x1,y1,x2,y2=b["rect"]
            if b["enabled"] and x1<=x<=x2 and y1<=y<=y2:return key
        return None
    def slider_value(self,event):
        self.adjust_alpha(value=round(70+30*max(0,min(1,(event.x/self.scale-655)/247))))
    def motion(self,e):
        if self.slider_drag:self.slider_value(e)
        self.hover=self.hit(e)
        self.c.configure(cursor="hand2" if self.hover else "")
    def leave(self,e):self.hover=None;self.c.configure(cursor="")
    def press(self,e):
        self.pressed=self.hit(e);self.focus=self.pressed
        if self.pressed=="alpha":self.slider_drag=True;self.slider_value(e)
    def release(self,e):
        key=self.hit(e);old=self.pressed;self.pressed=None
        if self.slider_drag:
            self.slider_drag=False;return
        if old and key==old:
            self.buttons[key]["action"]()
    def tab(self,e,direction=1):
        seq=[k for k in self.order if self.buttons[k]["enabled"]]
        if seq:
            self.focus=seq[(seq.index(self.focus)+direction)%len(seq)] if self.focus in seq else seq[0 if direction>0 else -1]
        return "break"
    def enter(self,e):
        b=self.buttons.get(self.focus)
        if b and b["enabled"] and self.focus!="alpha":b["action"]()
        return "break"
    def tick(self):
        now=time.monotonic()
        self.dt=min(.12,max(.001,now-self.last_tick))
        self.last_tick=now
        try:
            while True:
                kind,value=self.ctrl.events.get_nowait()
                if kind=="stage":
                    if self.state!="stopping":
                        self.stage,self.detail=min(2,int(value[0])),value[1];self.state="starting"
                elif kind=="ready":
                    if not self.closing and self.state!="stopping":
                        self.url=value;self.state="ready";self.detail="服务已通过健康检查，可以开始使用。"
                        if self.prefs["auto_browser"]:self.open_url()
                elif kind=="error":
                    self.state="error";self.detail=str(value)[:140];self.toast("请查看日志了解详细原因。")
                elif kind=="stopping":
                    self.state="stopping";self.detail="正在安全停止服务…"
                elif kind=="finished":
                    if self.closing:self.win.destroy();return
                    if value or self.state!="error":self.state="idle";self.detail="服务已停止，可随时重新启动。"
                    self.url=None;self.stage=-1
        except queue.Empty:pass
        try:
            while True:
                kind,value=self.events.get_nowait()
                self.importing=False
                if kind=="wallpaper":self.choose_theme("custom");self.toast("自定义壁纸已保存")
                elif kind=="wallpaper_error":self.toast("壁纸导入失败");messagebox.showerror("壁纸设置",str(value),parent=self.win)
        except queue.Empty:pass
        if self.closing and not self.ctrl.running:self.win.destroy();return
        self.phase+=self.dt*2.8
        if self.signature()!=self.last_signature or self.needs_animation():
            self.draw()
        target=1/60 if self.prefs["motion"] else 1/30
        self.win.after(max(1,round((target-(time.monotonic()-now))*1000)),self.tick)

if __name__=="__main__":
    enable_dpi()
    win=tk.Tk()
    app=Studio(win)
    win.mainloop()
