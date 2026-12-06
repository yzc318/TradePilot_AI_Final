import{aiFallback as tpAIFallback,A as TPStatus,formatExplanation as TPExplanation,p as U,l as D,d as j,s as K,c as s,a as l,x as Q,y as W,u as X,R as ee,F as h,h as A,b as _,t as r,f as o,e as te,z as ae,i,k as x,m as n,B as se,C as le,_ as ne}from"./index-3YVkzLL7-rc73-rc75-layout.js";async function re(k){return U(await D.get("/market/overview",{params:{country:k}}))}async function oe(k,f){return U(await D.get("/market/holidays",{params:{country:k,year:f}}))}async function ue(k,f,contact,useZhihu){return U(await D.post("/market/insights",{country:k,use_ai:f,contact:contact,use_zhihu:useZhihu},{timeout:22e3}))}const ie={class:"market-page"},ce={class:"market-heading"},de={class:"market-country","aria-label":"目标国家"},ve=["aria-pressed","onClick"],_e={key:0,role:"status",class:"market-meta"},ke={key:1,role:"alert",class:"form-error"},fe={key:2,class:"market-layout"},me={class:"market-card","aria-labelledby":"calendar-title"},ye={class:"market-row"},pe={class:"market-year"},he=["value"],ge=["value"],be={class:"market-meta"},we={key:0,class:"market-meta",role:"status"},Ce={key:1,class:"form-error",role:"alert"},xe=["aria-label"],Ie=["datetime"],Ne={key:0},Re={class:"market-kind"},Ve={key:1,class:"market-meta"},Ee=["aria-expanded"],Ae={class:"market-meta"},He=["href"],Me={class:"market-side"},Ue={class:"market-card","aria-labelledby":"experience-title"},De={class:"market-row market-actions"},Te=["disabled"],Le={class:"market-meta"},Oe=["disabled"],Se={key:0,class:"form-error",role:"alert"},Be={key:0,class:"market-meta",role:"status"},Fe={key:1,class:"market-meta"},Ye={key:2,class:"market-references"},Ze=["href"],$e={key:1},qe={key:2},Pe={class:"market-card","aria-labelledby":"risk-title"},ze={key:0,class:"market-next"},Ge={key:1,class:"market-meta"},Je=j({__name:"MarketView",setup(k){const f=[{id:"DE",name:"德国"},{id:"US",name:"美国"},{id:"JP",name:"日本"}],q={holiday:"公共假日",observed:"补休",bank_closure:"联邦银行休业",public_day:"国民休日"},T=le(),P=se(),m=x(()=>{var a;return((a=f.find(e=>e.id===T.query.country))==null?void 0:a.id)||"DE"}),d=i(null),c=i(null),u=i(null),v=i(!1),I=i(!1),y=i(),H=i(!1),N=i(!1),p=i(!1),R=i(""),g=i(""),b=i("");const tpCustomers=i([]),tpCustomer=i(""),tpZhihu=i(!1),tpCustomerError=i(""),tpTime=i(new Date(Date.now()+8*3600e3).toISOString().slice(0,16));
async function tpLoadCustomers(){try{const a=U(await D.get("/customer/list",{params:{page:1,page_size:100}}));tpCustomers.value=a.items;tpCustomerError.value=""}catch{tpCustomerError.value="客户列表暂不可用，可先查询国家情报。"}}
let V=0,w=0,C=0;const L=x(()=>{var a;return((a=c.value)==null?void 0:a.items.filter(e=>{var t;return e.date>=(((t=d.value)==null?void 0:t.reference_date)||"")}).slice(0,4))||[]}),O=x(()=>{var a;return v.value?((a=c.value)==null?void 0:a.items)||[]:L.value}),S=x(()=>{var a;return(a=d.value)==null?void 0:a.coverage_years.find(e=>e>(y.value||0))}),B=x(()=>{var t;const a=(t=u.value)==null?void 0:t.references;if(!a)return"";const e=a.degradation.reason;return e==="ZHIHU_NOT_REQUESTED"?"未启用外部检索；下方仅为本地演示参考（如有）。":e==="ZHIHU_RATE_LIMIT"?"知乎检索暂时限流，可稍后重试。":e==="ZHIHU_NOT_CONFIGURED"||e==="ZHIHU_AUTH_ERROR"?"知乎未授权或授权失效。":a.degradation.is_degraded?"知乎暂时无法访问，可稍后重试。":a.items.length?"":"暂未找到相关知乎经验。"});function z(a){a!==m.value&&P.replace({query:{...T.query,country:a}})}async function F(){const a=++V;++w,++C;const e=m.value;d.value=null,c.value=null,u.value=null,y.value=void 0,R.value="",g.value="",b.value="",N.value=!1,p.value=!1,H.value=!0,I.value=!1,tpCustomer.value="",tpLoadCustomers();try{const t=await re(e);if(a!==V)return;d.value=t;const Z=Number(t.reference_date.slice(0,4)),$=t.coverage_years.find(J=>J>=Z)??t.coverage_years.at(-1);$&&E($)}catch{a===V&&(R.value="市场概览读取失败，请重试。")}finally{a===V&&(H.value=!1)}}async function E(a){const e=++w;y.value=a,v.value=!1,c.value=null,g.value="",N.value=!0;try{const t=await oe(m.value,a);e===w&&(c.value=t)}catch{e===w&&(g.value="商务日历读取失败，请重试。")}finally{e===w&&(N.value=!1)}}async function G(){const a=++C;p.value=!0,b.value="",u.value=null;try{if(tpCustomer.value&&!tpTime.value)throw new Error("请选择计划联系时间。");const e=await ue(m.value,I.value,tpCustomer.value?{customer_id:tpCustomer.value,beijing_datetime:tpTime.value}:null,tpZhihu.value);a===C&&(u.value=e)}catch(err){a===C&&(b.value=err instanceof Error?err.message:"经验检索未完成，可稍后重试。")}finally{a===C&&(p.value=!1)}}function Y(a){if(a)try{const e=new URL(a);return e.protocol==="https:"?e.href:void 0}catch{return}}function M(a){const e=new Date(a);return Number.isNaN(e.valueOf())?"时间未提供":new Intl.DateTimeFormat("zh-CN",{timeZone:"Asia/Shanghai",dateStyle:"short",timeStyle:"short"}).format(e)}return K(m,F,{immediate:!0}),()=>{
 const hEl=l, pMeta=(text,props={})=>hEl("p",{class:"market-meta",...props},text),
 button=(text,handler,props={})=>hEl("button",{type:"button",onClick:handler,...props},text),
 link=(text,href,props={})=>hEl("a",{href,...props},text),
 heading=(tag,text,id)=>hEl(tag,id?{id}:null,text),
 check=(value,text,change)=>hEl("label",{class:"market-opt-in"},[
   hEl("input",{type:"checkbox",checked:value,disabled:p.value,onChange:ev=>change(ev.target.checked)}),
   hEl("span",null,text)
 ]),
 routerLink=(text,to,props={})=>Q(X(ee),{to,...props},{default:()=>text}),
 cards=[];
 if(d.value){
  cards.push(hEl("section",{class:"market-card market-query","aria-labelledby":"query-title"},[
    heading("h2","情报查询","query-title"),
    hEl("div",{class:"market-query-grid"},[
      hEl("label",{class:"market-field"},[
        hEl("span",null,"关联客户（可选）"),
        hEl("select",{class:"field-control",value:tpCustomer.value,disabled:p.value,onChange:ev=>tpCustomer.value=ev.target.value},[
          hEl("option",{value:""},"仅查看国家情报"),
          ...tpCustomers.value.filter(row=>row.country_code===m.value).map(row=>
             hEl("option",{key:row.customer_id,value:row.customer_id},row.name+" · "+(row.city||row.country)))
        ])
      ]),
      hEl("label",{class:"market-field"},[
        hEl("span",null,"计划联系时间（北京时间）"),
        hEl("input",{type:"datetime-local",class:"field-control",value:tpTime.value,disabled:p.value||!tpCustomer.value,onInput:ev=>tpTime.value=ev.target.value})
      ]),
      button(p.value?"正在生成…":tpZhihu.value?"检索知乎经验":"生成情报解读",G,{class:"button button-primary market-submit",disabled:p.value})
    ]),
    hEl("div",{class:"market-options"},[
      check(tpZhihu.value,"启用外部知乎检索（可能消耗额度）",val=>tpZhihu.value=val),
      check(I.value,"同时使用 AI 解读",val=>I.value=val)
    ]),
    ...(tpCustomerError.value?[pMeta(tpCustomerError.value)]:[]),
    ...(b.value?[hEl("p",{class:"form-error",role:"alert"},b.value)]:[])
  ]));
  const calendarChildren=[
    hEl("div",{class:"market-row"},[
      heading("h3","商务日历","calendar-title"),
      hEl("label",{class:"market-year"},[
        hEl("span",null,"年份"),
        hEl("select",{value:y.value,class:"field-control",onChange:ev=>E(Number(ev.target.value))},
          d.value.coverage_years.map(t=>hEl("option",{key:t,value:t},String(t))))
      ])
    ])
  ];
  if(N.value)calendarChildren.push(pMeta("正在读取商务日历…",{role:"status"}));
  else if(g.value)calendarChildren.push(hEl("p",{class:"form-error",role:"alert"},[
    hEl("span",null,g.value+" "),...(y.value?[button("重试",()=>E(y.value),{class:"market-link"})]:[])
  ]));
  else if(c.value){
    if(O.value.length){
      calendarChildren.push(hEl("ul",{class:v.value?"market-dates market-dates-full":"market-dates","aria-label":v.value?"全年日历":"近期日历"},
        O.value.map(t=>hEl("li",{key:t.date},[
          hEl("time",{datetime:t.date},t.date.slice(5).replace("-","/")),
          hEl("div",null,[hEl("strong",null,t.name),...(t.nominal_date?[hEl("small",null,"原日期 "+t.nominal_date)]:[])]),
          hEl("span",{class:"market-kind"},q[t.kind])
        ]))));
    }else{
      calendarChildren.push(hEl("p",{class:"market-meta"},[
        hEl("span",null,"所选年份暂无后续日期。 "),
        ...(S.value?[button("看下一年",()=>E(S.value),{class:"market-link"})]:[])
      ]));
    }
    if(c.value.items.length>L.value.length)calendarChildren.push(button(v.value?"仅显示近期":"查看全年日历",()=>v.value=!v.value,{class:"market-link","aria-expanded":v.value}));
    calendarChildren.push(hEl("p",{class:"market-meta market-source"},[
      link(c.value.source_name+" ↗",c.value.source_url,{target:"_blank",rel:"noopener noreferrer"}),
      hEl("span",null," · "+c.value.year+" 年 · 核对于 "+c.value.checked_on)
    ]));
  }
  const experienceChildren=[heading("h3","沟通经验","experience-title"),hEl("p",null,d.value.communication_tip)];
  if(u.value){
    if(B.value)experienceChildren.push(pMeta(B.value,{role:"status"}));
    if(u.value.references.cache.hit)experienceChildren.push(pMeta("知乎缓存结果"));
    if(u.value.references.items.length)experienceChildren.push(hEl("ul",{class:"market-references"},
      u.value.references.items.map(t=>hEl("li",{key:t.entry_id||t.title},[
        !t.is_demo&&Y(t.source_url)?link(t.title+" ↗",Y(t.source_url),{target:"_blank",rel:"noopener noreferrer"}):hEl("strong",null,t.title),
        ...(t.snippet?[hEl("p",null,t.snippet)]:[]),
        hEl("small",null,(t.is_demo?"本地演示参考":t.source_name)+" · "+(t.published_at?"发布 "+M(t.published_at):"发布时间未提供")+" · 检索 "+M(t.retrieved_at)+"（北京时间）")
      ]))));
  }else experienceChildren.push(pMeta(p.value?"正在生成情报解读…":"生成情报解读后，在这里查看本地参考或已授权检索的知乎经验。",{role:"status"}));
  cards.push(hEl("section",{class:"market-card","aria-labelledby":"overview-title"},[
    heading("h2","商务日历与沟通经验","overview-title"),
    pMeta(d.value.name+" · "+d.value.calendar_scope),
    hEl("div",{class:"market-results-grid"},[
      hEl("section",{class:"market-calendar","aria-labelledby":"calendar-title"},calendarChildren),
      hEl("section",{class:"market-experience","aria-labelledby":"experience-title"},experienceChildren)
    ])
  ]));
  const guidance=u.value?.guidance;
  const riskChildren=[hEl("div",{class:"market-row"},[
    heading("h2","风险提示与行动建议","risk-title"),
    ...(guidance?[hEl("span",{class:"market-meta"},(guidance.generation_source==="AI"?"AI 辅助解读":"本地建议")+" · "+M(guidance.generated_at))]:[])
  ])];
  if(guidance){
    const adviceChildren=[];
    if(guidance.generation_source==="AI"||guidance.fallback_code==="AI_BAD_OUTPUT")riskChildren.push(hEl("a",{href:"/assets/ai-settings/index.html#diagnostics",target:"_blank",rel:"noopener",style:"font-size:14px;display:inline-block;margin:6px 0;color:#245caa"},"查看最近直答原文（不扣额度） ↗"));
    if(u.value.timing){
      const timing=u.value.timing;
      adviceChildren.push(hEl("div",{class:"market-timing"},[
        hEl("div",{class:"market-row"},[heading("h3","联系时机"),Q(TPStatus,{status:timing.status})]),
        pMeta("客户当地："+timing.customer_local_datetime),
        hEl("ul",{class:"market-reasons"},timing.reasons.map((reason,i)=>hEl("li",{key:i},reason))),
        routerLink("查看完整联系规则","/",{class:"market-link"})
      ]));
    }
    adviceChildren.push(heading("h3","行动建议"),hEl("ol",{class:"market-advice-list"},guidance.communication_advice.map((action,i)=>hEl("li",{key:i},TPExplanation(action)))));
    riskChildren.push(
      pMeta(TPExplanation(guidance.interpretation),{class:"market-meta market-interpretation"}),
      hEl("div",{class:"market-advice-grid"},[
        hEl("div",{class:"market-advice-left"},adviceChildren),
        hEl("section",{class:"market-risk-notes","aria-label":"需要核实的事项"},[
          heading("h3","需要核实的事项"),
          hEl("ul",{class:"market-advice-list"},guidance.risks.filter(risk=>!guidance.fallback_code||risk!=="外部 AI 未采用（"+guidance.fallback_code+"），已使用本地建议。").map((risk,i)=>hEl("li",{key:i},TPExplanation(risk))))
        ])
      ])
    );
    if(guidance.fallback_code)riskChildren.push(pMeta(tpAIFallback(guidance.fallback_code)+"；已使用本地建议",{class:"market-meta market-ai-note",role:"status"}));
  }else riskChildren.push(hEl("p",null,d.value.risk),pMeta("生成情报解读后，将按所选国家及客户联系规则展示具体行动建议。"));
  riskChildren.push(pMeta("企业营业、贸易政策和合规要求，请向企业或主管机构核实。",{class:"market-meta market-footer"}));
  cards.push(hEl("section",{class:"market-card market-risk","aria-labelledby":"risk-title"},riskChildren));
 }
 const children=[hEl("header",{class:"market-heading"},[
   heading("h1","海外商务情报"),
   hEl("div",{class:"market-heading-actions"},[
     hEl("div",{class:"market-country","aria-label":"目标国家"},f.map(t=>button(t.name,()=>z(t.id),{key:t.id,"aria-pressed":t.id===m.value}))),
     routerLink("返回联系时间",{name:"contact-timing"},{class:"market-return"})
   ])
 ])];
 if(H.value)children.push(pMeta("正在读取市场概览…",{role:"status"}));
 else if(R.value)children.push(hEl("p",{class:"form-error",role:"alert"},[hEl("span",null,R.value+" "),button("重试",F,{class:"market-link"})]));
 if(d.value)children.push(hEl("div",{class:"market-layout"},cards));
 return n(),s("div",{class:"market-page"},children,-2)
}}}),Ke=ne(Je,[["__scopeId","data-v-f29a488c"]]);export{Ke as default};
