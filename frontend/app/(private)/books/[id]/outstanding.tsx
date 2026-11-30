"use client";
import {useEffect,useState} from "react";

type Row={id:number;number:string;name:string;due:string};
export default function Outstanding({root,kind,currency}:{root:string;kind:string;currency:string|null}){
  const [query,setQuery]=useState("");
  const [before,setBefore]=useState<number|null>(null);
  const [next,setNext]=useState<number|null>(null);
  const [rows,setRows]=useState<Row[]>([]);
  const [error,setError]=useState("");
  const [loading,setLoading]=useState(false);
  useEffect(()=>{
    const abort=new AbortController();
    setError("");setLoading(true);
    const timer=setTimeout(async()=>{
      try{
        const params=new URLSearchParams({kind,q:query});
        if(before!==null)params.set("before",String(before));
        const response=await fetch(root+"outstanding/?"+params,{cache:"no-store",signal:abort.signal});
        if(!response.ok)throw Error("Could not load outstanding documents.");
        const result=await response.json() as {rows:Row[];before:number|null};
        if(!abort.signal.aborted){setRows(old=>before===null?result.rows:[...old,...result.rows]);setNext(result.before);}
      }catch(e){if(!abort.signal.aborted)setError(e instanceof Error?e.message:"Unable to load documents.");}
      finally{if(!abort.signal.aborted)setLoading(false);}
    },200);
    return ()=>{clearTimeout(timer);abort.abort();};
  },[before,root,kind,query]);
  return <div><label>Find unpaid documents<input type="search" value={query} placeholder="Contact name or document number"
    onChange={e=>{setQuery(e.target.value);setRows([]);setNext(null);setBefore(null);}}/></label>
    <label>Outstanding document<select name="reference" required><option value="">Select document</option>
      {rows.map(row=><option key={row.id} value={row.id}>{row.number||"#"+row.id} · {row.name} · {currency} {row.due}</option>)}</select></label>
    {error&&<p role="alert">{error}</p>}
    {!loading&&!error&&!rows.length&&<p>No matching unpaid documents.</p>}
    {next&&<button type="button" disabled={loading} onClick={()=>setBefore(next)}>Load older documents</button>}</div>;
}
