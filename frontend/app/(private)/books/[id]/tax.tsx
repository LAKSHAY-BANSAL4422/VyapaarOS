"use client";
import {FormEvent,useState} from "react";
type Calculation={slabs:{from:number;through:number;rate:number;income:string;tax:string}[];income:string;reported:string;tax:string;rebate:string;marginal:string;cess:string;estimate:string;difference:string;source:string;version:string};
export default function Tax({id}:{id:number}){
  const [result,setResult]=useState<Calculation|null>(null);const [error,setError]=useState("");const [busy,setBusy]=useState(false);
  async function check(e:FormEvent<HTMLFormElement>){
    e.preventDefault();const data=Object.fromEntries(new FormData(e.currentTarget));setResult(null);setBusy(true);setError("");
    try{const {csrf}=await(await fetch("/api/session/",{cache:"no-store"})).json();const r=await fetch("/api/books/"+id+"/tax/",{
      method:"POST",headers:{"Content-Type":"application/json","X-CSRFToken":csrf},body:JSON.stringify({...data,ordinary_resident:true,period:"2025-26"})});
      const body=await r.json();if(!r.ok)throw Error(Object.values(body).flat().join(" "));setResult(body);
    }catch(e){setError(e instanceof Error?e.message:"Unable to calculate.");}finally{setBusy(false);}
  }
  return <article className="profile-card"><h2>Income tax comparison</h2><p>FY 2025–26 · AY 2026–27 · New regime. Compare annual tax before prepaid taxes, interest and final filing rounding.</p>
    <form onSubmit={check}><label>Total taxable income across all sources (₹)<input name="income" type="number" min="0" max="5000000" step="10" required/></label>
      <label>Existing annual tax estimate on the same basis (₹)<input name="reported" type="number" min="0" step=".01" required/></label>
      <label><input type="checkbox" required/> I am checking a resident individual sole proprietor with ordinary slab-rate income only, under the new regime for this period.</label>
      <button disabled={busy} className="button">Compare estimates</button></form>
    {error&&<p role="alert">{error}</p>}{result&&<><h2>Calculation</h2><ul className="book-list">{result.slabs.map(s=><li key={s.from}>₹{s.income} at {s.rate}% · ₹{s.tax}</li>)}</ul>
      <dl>{[["Slab tax",result.tax],["Section 87A rebate",result.rebate],["Marginal relief",result.marginal],["Health and education cess",result.cess],
        ["Recalculated tax",result.estimate],["Reported minus recalculated",result.difference]].map(([key,v])=><div key={key}><dt>{key}</dt><dd>₹{v}</dd></div>)}</dl>
      <p>Comparison assumes your taxable income already includes all applicable adjustments. A difference warrants checking the inputs.</p>
      <a href={result.source}>Income Tax Department · AY 2026–27</a><p>{result.version}</p><button onClick={()=>window.print()}>Print comparison</button></>}</article>;
}
