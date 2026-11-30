"use client";
import {useEffect, useState} from "react";

type AlertRow = {id:number; category:string; message:string; read:boolean; dismissed:boolean; snooze_until:string|null; resolved:string|null};
type Result = {rows:AlertRow[]; before:number|null};
type Request = (path:string, data?:Record<string,unknown>)=>Promise<Result|null>;

export default function Alerts({request}:{request:Request}) {
  const [view,setView]=useState("inbox");
  const [result,setResult]=useState<Result>({rows:[],before:null});
  const [busy,setBusy]=useState(true);
  const [error,setError]=useState("");
  useEffect(()=>{
    let current=true;
    setBusy(true);setError("");setResult({rows:[],before:null});
    async function load(){
      await request("alerts/",{action:"refresh"});
      const page=await request("alerts/?view="+view);
      if(current&&page)setResult(page);
    }
    load().catch(e=>{if(current)setError(e.message);}).finally(()=>{if(current)setBusy(false);});
    return ()=>{current=false;};
  },[request,view]);
  async function update(action:string,id?:number){
    setError("");setBusy(true);
    try{
      if(action==="older"){
        const more=await request("alerts/?view="+view+"&before="+result.before);
        if(more)setResult({rows:[...result.rows,...more.rows],before:more.before});
      }else{
        await request("alerts/",{action,id});
        const page=await request("alerts/?view="+view);
        if(page)setResult(page);
      }
    }catch(e){setError(e instanceof Error?e.message:"Could not update alerts.");}
    finally{setBusy(false);}
  }
  return <article className="profile-card"><h2>Alerts</h2>
    <div className="actions"><button aria-pressed={view==="inbox"} disabled={busy} onClick={()=>setView("inbox")}>Inbox</button>
      <button aria-pressed={view==="history"} disabled={busy} onClick={()=>setView("history")}>All activity</button>
      <button disabled={busy} onClick={()=>void update("refresh")}>Refresh alerts</button></div>
    {error&&<p role="alert">{error}</p>}
    {!error&&!busy&&!result.rows.length&&<p>{view==="inbox"?"No active alerts.":"No alerts recorded yet."}</p>}
    <ul className="book-list" aria-busy={busy}>{result.rows.map(row=><li key={row.id}><div><strong>{row.category}</strong>
      <p>{row.message}</p><small>{row.resolved?"Resolved on "+row.resolved.slice(0,10):row.dismissed?"Dismissed":
        row.snooze_until&&view==="history"?"Snoozed until "+row.snooze_until:row.read?"Read":"Unread"}</small></div>
      {!row.resolved&&<div className="actions">{!row.read&&<button disabled={busy} onClick={()=>void update("read",row.id)}>Mark read</button>}
        {row.dismissed||row.snooze_until?<button disabled={busy} onClick={()=>void update("restore",row.id)}>Restore to inbox</button>:<>
          <button disabled={busy} onClick={()=>void update("snooze",row.id)}>Snooze until tomorrow</button>
          <button disabled={busy} onClick={()=>void update("dismiss",row.id)}>Dismiss</button></>}</div>}</li>)}</ul>
    {result.before&&<button disabled={busy} onClick={()=>void update("older")}>Load older alerts</button>}
  </article>;
}
