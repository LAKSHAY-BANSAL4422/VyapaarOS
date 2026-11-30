"use client";
import {FormEvent,useState} from "react";
type Preview={imported:boolean;inventory:{name:string;quantity:string}[];customers:number;suppliers:number;contacts_version:string};
export default function Opening({request,refresh}:{request:(path:string,data?:Record<string,unknown>)=>Promise<Preview>;refresh:()=>Promise<void>}){
  const [data,setData]=useState<Preview|null>(null);const [error,setError]=useState("");const [busy,setBusy]=useState(false);
  async function load(){setError("");try{setData(await request("opening/"));}catch(e){setError(e instanceof Error?e.message:"Could not load opening records.");}}
  async function importRows(e:FormEvent<HTMLFormElement>){
    e.preventDefault();if(!data)return;setBusy(true);setError("");
    const fields=new FormData(e.currentTarget);
    try{await request("opening/",{inventory:data.inventory,unit_costs:fields.getAll("cost"),contacts_version:data.contacts_version});await load();await refresh();}
    catch(e){setError(e instanceof Error?e.message:"Could not import.");}finally{setBusy(false);}
  }
  return <details className="profile-card" onToggle={e=>{if(e.currentTarget.open&&!data)void load();}}><summary>Import opening records from setup</summary>
    {error&&<p role="alert">{error}</p>}{data&&(data.imported?<p>Opening records have been imported.</p>:<form onSubmit={importRows}>
      <p>{data.inventory.length} stock rows · {data.customers} customers · {data.suppliers} suppliers</p>
      {data.inventory.map((row,i)=><label key={i}>Opening unit cost · {row.name} ({row.quantity} units)<input type="number" name="cost" min="0" step=".01" required/></label>)}
      {data.inventory.length+data.customers+data.suppliers>0&&<><label><input type="checkbox" required/> Confirm opening quantities, valuation and contacts.</label>
      <button className="button" disabled={busy}>Import opening records</button></>}</form>)}</details>;
}
