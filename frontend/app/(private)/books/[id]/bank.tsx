"use client";
import {useState} from "react";
type BankData={rows:{id:number;ref:string;date:string;amount:string;matched:number|null}[];legs:{id:number;doc:number;date:string;amount:string}[]};
export default function Bank({id}:{id:number}){
  const [bank,setBank]=useState<BankData|null>(null);const [csv,setCsv]=useState("");const [error,setError]=useState("");const [busy,setBusy]=useState(false);
  const url="/api/books/"+id+"/bank/";
  async function run(data?:Record<string,unknown>){
    setBusy(true);setError("");
    try{
      if(data){const {csrf}=await(await fetch("/api/session/",{cache:"no-store"})).json();
        const r=await fetch(url,{method:"POST",headers:{"Content-Type":"application/json","X-CSRFToken":csrf},body:JSON.stringify(data)});
        if(!r.ok)throw Error(Object.values(await r.json()).flat().join(" "));
      }
      const r=await fetch(url,{cache:"no-store"});if(!r.ok)throw Error("Could not load statement.");setBank(await r.json());
    }catch(e){setError(e instanceof Error?e.message:"Request failed.");}finally{setBusy(false);}
  }
  return <details className="profile-card" onToggle={e=>{if(e.currentTarget.open&&!bank)void run();}}><summary>Bank statement reconciliation</summary>
    <p>Import signed bank movements. Match each reference to a recorded bank or UPI posting.</p>
    <label>Statement CSV · reference,date,amount<textarea rows={4} value={csv} onChange={e=>setCsv(e.target.value)} placeholder={"reference,date,amount\nBANK-001,2026-04-01,125.00"}/></label>
    <button disabled={busy||!csv.trim()} onClick={()=>run({csv})}>Import statement rows</button>{error&&<p role="alert">{error}</p>}
    <ul className="book-list">{bank?.rows.map(r=><li key={r.id}><span>{r.ref} · {r.date} · {r.amount}</span>{r.matched?"Reconciled":<form onSubmit={e=>{e.preventDefault();void run({row:r.id,posting:new FormData(e.currentTarget).get("posting")});}}>
      <select aria-label={"Posting for "+r.ref} name="posting" required><option value="">Select matching posting</option>{bank.legs.filter(p=>p.amount===r.amount).map(p=><option value={p.id} key={p.id}>#{p.doc} · {p.date}</option>)}</select><button disabled={busy}>Confirm match</button></form>}</li>)}</ul></details>;
}
