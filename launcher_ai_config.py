"""TradePilot desktop AI settings. Edits only local backend/.env; no network calls."""
from pathlib import Path
import os
import re
import tempfile

CONFIG_KEYS = ("AI_ENABLED", "AI_PROVIDER", "AI_MODEL", "ZHIDA_LOCAL_24H_LIMIT",
               "AI_TIMEOUT_SECONDS", "ZHIHU_ACCESS_SECRET", "DEEPSEEK_API_KEY")
MODELS = {"zhida": ("zhida-fast-1p5", "zhida-thinking-1p5"),
          "deepseek": ("deepseek-flash", "deepseek-v4-pro")}
ASSIGN = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z_0-9]*)\s*=\s*(.*)$")

def read_env(path):
    values = {}
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        match = ASSIGN.match(line)
        if match:
            key, value = match.groups()
            value = value.strip()
            if value.startswith(("'", '"')):
                q=value[0]
                end=re.search(r"(?<!\\)"+re.escape(q),value[1:])
                if end is not None: value=value[1:1+end.start()]
            else:
                value=value.split(" #",1)[0].strip()
            values[key]=value
    return values

def quote_secret(value):
    if len(value)>4096 or any(ord(c)<32 or ord(c)==127 for c in value):
        raise ValueError("密钥不应包含换行或控制字符。")
    return "'"+value.replace("\\","\\\\").replace("'","\\'")+"'"

def save_settings(path, enabled, provider, model, limit, timeout, zhihu="", deepseek="",
                  clear_zhihu=False, clear_deepseek=False):
    path=Path(path)
    if provider not in MODELS or model not in MODELS[provider]:
        raise ValueError("请选择与提供方匹配的模型。")
    if type(limit) is not int or not 0<=limit<=100 or type(timeout) is not int or not 1<=timeout<=12:
        raise ValueError("调用上限应为 0–100；超时时间应为 1–12 秒。")
    zhihu=zhihu.strip();deepseek=deepseek.strip()
    if (clear_zhihu and zhihu) or (clear_deepseek and deepseek):
        raise ValueError("不能同时清空密钥和填写新密钥。")
    old=read_env(path)
    available_zhihu=bool(zhihu or (not clear_zhihu and old.get("ZHIHU_ACCESS_SECRET")))
    available_deepseek=bool(deepseek or (not clear_deepseek and old.get("DEEPSEEK_API_KEY")))
    if enabled and not (available_zhihu if provider=="zhida" else available_deepseek):
        raise ValueError("启用外部 AI 前，请填写当前提供方的授权密钥。")
    updates={"AI_ENABLED":"true" if enabled else "false","AI_PROVIDER":provider,
             "AI_MODEL":model,"ZHIDA_LOCAL_24H_LIMIT":str(limit),"AI_TIMEOUT_SECONDS":str(timeout)}
    if zhihu or clear_zhihu: updates["ZHIHU_ACCESS_SECRET"]=quote_secret(zhihu)
    if deepseek or clear_deepseek: updates["DEEPSEEK_API_KEY"]=quote_secret(deepseek)
    # Keep unrelated lines and comments. Remove duplicate managed assignments so there is
    # only one effective value; never include either old or new secret in an exception message.
    seen=set();lines=[]
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        m=ASSIGN.match(line)
        if m and m.group(1) in updates:
            key=m.group(1)
            if key not in seen: lines.append(key+"="+updates[key]);seen.add(key)
        else: lines.append(line)
    for key,value in updates.items():
        if key not in seen: lines.append(key+"="+value)
    fd,tmp=tempfile.mkstemp(prefix=".ai-settings-",suffix=".tmp",dir=str(path.parent))
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as handle:
            handle.write("\n".join(lines)+"\n")
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def show_ai_config(parent, path, open_file=None):
    import tkinter as tk
    from tkinter import ttk, messagebox
    path=Path(path); old=read_env(path)
    win=tk.Toplevel(parent)
    win.title("TradePilot AI · 本地配置")
    win.transient(parent); win.configure(bg="#f2f6fc")
    win.resizable(True,True)
    body=ttk.Frame(win,padding=22)
    body.grid(sticky="nsew");win.columnconfigure(0,weight=1);body.columnconfigure(1,weight=1)
    ttk.Label(body,text="AI 配置与授权",font=("Microsoft YaHei UI",15,"bold")).grid(row=0,column=0,columnspan=2,sticky="w")
    ttk.Label(body,text="密钥仅保存在本机 backend/.env。保存后需要停止并重启服务。",wraplength=510).grid(row=1,column=0,columnspan=2,sticky="w",pady=(6,14))
    enabled=tk.BooleanVar(value=old.get("AI_ENABLED","false").lower() in ("true","1","yes","on"))
    provider=tk.StringVar(value=old.get("AI_PROVIDER") if old.get("AI_PROVIDER") in MODELS else "zhida")
    model=tk.StringVar(value=old.get("AI_MODEL",""))
    limit=tk.StringVar(value=old.get("ZHIDA_LOCAL_24H_LIMIT","100"))
    timeout=tk.StringVar(value=old.get("AI_TIMEOUT_SECONDS","8").split(".")[0])
    secret=tk.StringVar();deepkey=tk.StringVar()
    clear_zhihu=tk.BooleanVar(value=False);clear_deep=tk.BooleanVar(value=False)
    ttk.Checkbutton(body,text="启用外部 AI（按业务页面勾选调用）",variable=enabled).grid(row=2,column=0,columnspan=2,sticky="w",pady=5)
    def label(text,row): ttk.Label(body,text=text).grid(row=row,column=0,sticky="w",padx=(0,14),pady=5)
    label("服务提供方",3)
    providers=ttk.Combobox(body,textvariable=provider,values=list(MODELS),state="readonly")
    providers.grid(row=3,column=1,sticky="ew",pady=5)
    label("模型",4)
    models=ttk.Combobox(body,textvariable=model,state="readonly")
    models.grid(row=4,column=1,sticky="ew",pady=5)
    def sync_model(*_):
        choices=MODELS[provider.get()];models.configure(values=choices)
        if model.get() not in choices: model.set(choices[0])
    providers.bind("<<ComboboxSelected>>",sync_model);sync_model()
    label("知乎 Access Secret",5)
    ttk.Entry(body,textvariable=secret,show="●").grid(row=5,column=1,sticky="ew",pady=5)
    ttk.Label(body,text=("已保存密钥；留空保留" if old.get("ZHIHU_ACCESS_SECRET") else "未保存密钥；请填写已授权密钥")).grid(row=6,column=1,sticky="w")
    ttk.Checkbutton(body,text="清空原知乎密钥",variable=clear_zhihu).grid(row=7,column=1,sticky="w")
    label("DeepSeek API Key",8)
    ttk.Entry(body,textvariable=deepkey,show="●").grid(row=8,column=1,sticky="ew",pady=5)
    ttk.Label(body,text=("已保存密钥；留空保留" if old.get("DEEPSEEK_API_KEY") else "未保存密钥；使用知乎时无需填写")).grid(row=9,column=1,sticky="w")
    ttk.Checkbutton(body,text="清空原 DeepSeek 密钥",variable=clear_deep).grid(row=10,column=1,sticky="w")
    label("知乎直答本地上限",11)
    limit_row=ttk.Frame(body)
    limit_row.grid(row=11,column=1,sticky="ew",pady=5)
    ttk.Spinbox(limit_row,textvariable=limit,from_=0,to=100,width=8).pack(side="left")
    ttk.Button(limit_row,text="参赛额度 100",command=lambda:limit.set("100")).pack(side="left",padx=(12,0))
    label("模型超时（秒）",12)
    ttk.Spinbox(body,textvariable=timeout,from_=1,to=12,width=10).grid(row=12,column=1,sticky="w")
    ttk.Label(body,text="本地上限可设 0–100 次/滚动24小时；点击「参赛额度 100」即可设为100。仍逐次核验官方免费额度，额度不足时不自动付费或重试。知识库正式资料仍只在本地处理。",wraplength=510).grid(row=13,column=0,columnspan=2,sticky="w",pady=(12,8))
    msg=tk.StringVar()
    ttk.Label(body,textvariable=msg,foreground="#9a3f31",wraplength=510).grid(row=14,column=0,columnspan=2,sticky="w",pady=4)
    buttons=ttk.Frame(body);buttons.grid(row=15,column=0,columnspan=2,sticky="e",pady=(8,0))
    def save():
        try:
            save_settings(path,enabled.get(),provider.get(),model.get(),int(limit.get()),int(timeout.get()),
                          secret.get(),deepkey.get(),clear_zhihu.get(),clear_deep.get())
        except (ValueError,OSError):
            # ValueError may originate from conversion, so never echo raw field contents.
            msg.set("保存失败：检查模型、授权密钥、本地上限和超时，或确认配置文件可写。");return
        secret.set("");deepkey.set("")
        messagebox.showinfo("已保存","配置已保存到本机。请停止并重启工作空间，再打开「AI 配置与额度」核对生效状态。",parent=win)
        win.destroy()
    if open_file is not None:
        ttk.Button(buttons,text="高级配置文件",command=lambda:open_file(path)).pack(side="left",padx=5)
    ttk.Button(buttons,text="取消",command=win.destroy).pack(side="left",padx=5)
    ttk.Button(buttons,text="保存配置",command=save).pack(side="left",padx=5)
    win.update_idletasks()
    win.minsize(520,win.winfo_reqheight())
    win.grab_set()
    return win
