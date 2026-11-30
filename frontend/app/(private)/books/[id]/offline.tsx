"use client";
import {FormEvent,useEffect,useState} from "react";
import {localExpenses,writeExpense,type OfflineExpense} from "../../../offline-db";

export default function Offline({id,username}:{id:number;username:string}){
  const [rows,setRows]=useState<OfflineExpense[]>([]);const [message,setMessage]=useState("");const [busy,setBusy]=useState(false);
  async function refresh(){setRows((await localExpenses()).filter(r=>r.business===id && r.username===username));}
  async function sync(){
    const latest=(await localExpenses()).filter(r=>r.business===id && r.username===username && r.status!=="Synchronised");
    if(!latest.length)return;
    const session=await fetch("/api/session/",{cache:"no-store"});const auth=await session.json();
    if(auth.username!==username)throw Error("Sign in with the original account before synchronising.");
    for(const r of latest){
      await writeExpense({...r,status:"Synchronising"});
      try{
        const res=await fetch("/api/books/"+id+"/transactions/",{method:"POST",headers:{"Content-Type":"application/json","X-CSRFToken":auth.csrf},
          body:JSON.stringify({kind:"expense",request_id:r.id,expected_actor:username,date:r.date,amount:r.amount,memo:r.memo,settlement:r.settlement})});
        if(res.ok){await writeExpense({...r,status:"Synchronised",detail:"Posted to business books."});}
        else{const response=await res.json();await writeExpense({...r,status:res.status===400||res.status===409?"Conflict":"Failed",detail:Object.values(response).flat().join(" ")});}
      }catch{await writeExpense({...r,status:"Failed",detail:"Connection interrupted. Retry with the same operation ID."});}
    }
    await refresh();
  }
  useEffect(()=>{refresh().catch(()=>setMessage("Device storage is unavailable."));
    const online=()=>{sync().catch(()=>setMessage("Unable to synchronise. Retry when connected."));};
    window.addEventListener("online",online);return ()=>window.removeEventListener("online",online);
  // A queue belongs to exactly one account and business.
  },[id,username]);
  async function add(e:FormEvent<HTMLFormElement>){
    e.preventDefault();const f=e.currentTarget;const fields=new FormData(f);setBusy(true);setMessage("");
    try{await writeExpense({id:crypto.randomUUID(),business:id,username,amount:String(fields.get("amount")),memo:String(fields.get("memo")),
      date:String(fields.get("date")),settlement:String(fields.get("settlement")),status:"Pending",detail:""});
      f.reset();await refresh();}catch{setMessage("Unable to save on this device.");}finally{setBusy(false);}
  }
  return <article className="profile-card"><h2>Offline expenses</h2><p>Keep this page open while disconnected. Confirmed expenses are stored on this device and synchronised when this view reconnects.</p>
    <form onSubmit={add}><label>Expense description<input name="memo" maxLength={250} required/></label><label>Amount<input type="number" name="amount" min=".01" step=".01" required/></label>
      <label>Transaction date<input type="date" name="date" required/></label><label>Paid from<select name="settlement"><option>cash</option><option>bank</option></select></label>
      <label><input type="checkbox" required/> I confirm this expense for posting and approve storage on this device.</label>
      <button className="button" disabled={busy}>Queue confirmed expense</button></form>
    {message&&<p role="status">{message}</p>}<h2>Device queue</h2><ul className="book-list">{rows.map(r=><li key={r.id}><div>{r.memo} · {r.amount}<br/>{r.status} · {r.detail}</div>
      {r.status!=="Synchronising"&&<button onClick={async()=>{if(window.confirm("Remove this device copy? A posted expense remains in the books.")){await writeExpense(r.id);await refresh();}}}>Remove local copy</button>}</li>)}</ul>
    <button disabled={busy} onClick={async()=>{setBusy(true);try{await sync();}catch{setMessage("Unable to connect. Please retry.");}finally{setBusy(false);}}}>Synchronise queue</button></article>;
}
