"use client";

import { FormEvent, useEffect, useRef, useState } from "react";

const defaults = {
  name:"", owner_name:"", category:"", constitution:"", address:"", state:"", language:"English",
  currency:"INR", gst_registered:"no", gstin:"", fiscal_start_month:"4", opening_cash:"0.00", opening_bank:"0.00",
  inventory:"", customers:"", suppliers:""
};
type Field = keyof typeof defaults;
export type Profile = Partial<Omit<typeof defaults, "gst_registered" | "fiscal_start_month">> & {
  id?:number; gst_registered?:boolean; fiscal_start_month?:number
};
const titles = ["Business details", "Tax and balances", "Opening records"];
const months = Array.from({length:12}, (_,i) => new Intl.DateTimeFormat("en", {month:"long", timeZone:"UTC"}).format(Date.UTC(2020,i,1)));
const recordFields = ["inventory","customers","suppliers"] as const;
const financialFields = ["currency","gst_registered","gstin","fiscal_start_month","opening_cash","opening_bank"];

export default function SetupForm({profile}: {profile:Profile}) {
  const [values, setValues] = useState(() => ({...defaults, ...profile,
    gst_registered:profile.gst_registered ? "yes":"no", fiscal_start_month:String(profile.fiscal_start_month ?? 4)}));
  const [step,setStep] = useState(0);
  const [error,setError] = useState("");
  const [pending,setPending] = useState(false);
  const [ready,setReady] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => setReady(true), []);
  function change(field:Field, value:string) {
    setValues(previous => ({...previous,[field]:value}));
    setError("");
  }
  function move(next:number) {
    setStep(next);
    setError("");
    requestAnimationFrame(() => heading.current?.focus());
  }
  function input(field:Field, label:string, options:React.InputHTMLAttributes<HTMLInputElement> = {}) {
    return <label>{label}<input name={field} value={values[field]} required onChange={e=>change(field,e.target.value)} {...options}/></label>;
  }
  function select(field:Field, label:string, options:string[]) {
    return <label>{label}<select value={values[field]} required onChange={e=>change(field,e.target.value)}>
      {!values[field] && <option value="">Select an option</option>}
      {options.map(option=><option key={option}>{option}</option>)}</select></label>;
  }
  async function submit(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (step < 2) {move(step+1); return;}
    setPending(true);
    setError("");
    try {
      const session = await fetch("/api/session/", {cache:"no-store"});
      const {csrf,username} = await session.json();
      if (!username) throw new Error("Your session has expired. Sign in again before saving.");
      const response = await fetch(profile.id ? "/api/onboarding/"+profile.id+"/" : "/api/onboarding/", {
        method:profile.id ? "PUT":"POST", headers:{"Content-Type":"application/json","X-CSRFToken":csrf},
        body:JSON.stringify({...values, gst_registered:values.gst_registered==="yes", fiscal_start_month:Number(values.fiscal_start_month)})
      });
      const data = await response.json();
      if (!response.ok) {
        const field = Object.keys(data)[0];
        if (field in defaults) move(recordFields.some(key=>key===field) ? 2 : financialFields.includes(field) ? 1 : 0);
        throw new Error(Object.entries(data).map(([key,msg])=>key.replaceAll("_"," ")+" — "+msg).join(" "));
      }
      window.location.assign("/workspace?business="+data.id);
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Unable to save. Please try again.");
      setPending(false);
    }
  }
  return <form method="post" className="setup-form" onSubmit={submit}>
    <div><p className="eyebrow">Step {step+1} of 3</p><progress value={step+1} max={3} aria-label="Setup progress"/></div>
    <h2 tabIndex={-1} ref={heading}>{titles[step]}</h2>
    <fieldset key={step} disabled={!ready || pending} className="setup-fields" aria-label={titles[step]}>
      {step === 0 && <>
        {input("name","Business name",{maxLength:120})}{input("owner_name","Owner name",{maxLength:120})}
        {input("category","Business category",{maxLength:80})}
        {select("constitution","Business constitution",["Sole proprietorship","Partnership","LLP","Private limited company","Public limited company","HUF","Cooperative","Other"])}
        {input("address","Business address",{maxLength:500})}{input("state","State or union territory",{maxLength:80})}
        {input("language","Preferred language",{maxLength:40})}
      </>}
      {step === 1 && <>
        {select("currency","Currency",["INR","USD","EUR","GBP","AED"])}
        <label>Financial year starts in<select value={values.fiscal_start_month} onChange={e=>change("fiscal_start_month",e.target.value)}>
          {months.map((month,i)=><option key={month} value={i+1}>{month}</option>)}</select></label>
        {input("opening_cash","Opening cash balance",{type:"number",min:"0",step:"0.01"})}
        {input("opening_bank","Opening bank balance",{type:"number",step:"0.01"})}
        <label>GST registration<select value={values.gst_registered} onChange={e=>change("gst_registered",e.target.value)}>
          <option value="no">Unregistered</option><option value="yes">Registered</option></select></label>
        {values.gst_registered==="yes" && input("gstin","GSTIN",{minLength:15,maxLength:15})}
      </>}
      {step === 2 && <div className="opening-records"><p>Optional. Add starting quantities or contacts, or save your profile now.</p>
        {recordFields.map(field=><details key={field}><summary>{ {inventory:"Initial inventory",customers:"Customer contacts",suppliers:"Supplier contacts"}[field] }
          {values[field] && " · CSV added"}</summary>
          <label>Import {field} CSV<input type="file" accept=".csv,text/csv" onChange={async e=>{
            const file = e.target.files?.[0];
            if (!file) return;
            if (file.size > 100000) {setError("Choose a CSV file under 100 KB."); return;}
            try {change(field,await file.text());} catch {setError("Unable to read this file.");}
          }}/></label>
          <label>{field === "inventory" ? "CSV columns: name,quantity" : "CSV columns: name,phone"}
            <textarea rows={4} maxLength={100000} value={values[field]} onChange={e=>change(field,e.target.value)}/></label>
        </details>)}</div>}
    </fieldset>
    {error && <p role="alert">{error}</p>}
    <div className="actions">{step>0 && <button type="button" disabled={pending} onClick={()=>move(step-1)}>Back</button>}
      <button className="button" disabled={!ready || pending}>{pending ? "Saving…" : step===2 ? "Save business":"Continue"}</button></div>
  </form>;
}
