"use client";
import {FormEvent,useEffect,useState} from "react";
type PaymentState={configured:boolean;links:{invoice_id:number;amount_paise:number;url:string;verified_paid:boolean}[]};
export default function Payments({id,dues}:{id:number;dues:{id:number;contact_name:string;outstanding:string}[]}) {
  const [state,setState]=useState<PaymentState|null>(null);const [error,setError]=useState("");const [busy,setBusy]=useState(false);
  const [reminderStatus,setReminderStatus]=useState("");
  const path="/api/books/"+id+"/payments/";
  async function refresh(){const r=await fetch(path,{cache:"no-store"});if(!r.ok)throw Error("Could not load integration status.");setState(await r.json());}
  useEffect(()=>{refresh().catch(e=>setError(e.message));},[id]);
  async function create(e:FormEvent<HTMLFormElement>){
    e.preventDefault();const invoice=new FormData(e.currentTarget).get("invoice");setBusy(true);setError("");
    try{const {csrf}=await(await fetch("/api/session/",{cache:"no-store"})).json();const r=await fetch(path,{method:"POST",
      headers:{"Content-Type":"application/json","X-CSRFToken":csrf},body:JSON.stringify({invoice})});
      if(!r.ok)throw Error((await r.json()).detail);await refresh();
    }catch(e){setError(e instanceof Error?e.message:"Request failed.");}finally{setBusy(false);}
  }
  async function sendReminder(invoice:number,channel:"whatsapp"|"sms"|"email"){
    setBusy(true);setReminderStatus("");
    try{
      const {csrf}=await(await fetch("/api/session/",{cache:"no-store"})).json();
      const r=await fetch("/api/books/"+id+"/reminders/send/",{method:"POST",
        headers:{"Content-Type":"application/json","X-CSRFToken":csrf},body:JSON.stringify({invoice,channel})});
      const body=await r.json();
      if(!r.ok)throw Error(body.detail||"Could not send reminder.");
      setReminderStatus(`Reminder queued via ${channel.toUpperCase()} for invoice #${invoice}.`);
    }catch(e){setReminderStatus(e instanceof Error?e.message:"Could not send reminder.");}finally{setBusy(false);}
  }
  function copyReminder(d:{id:number;contact_name:string;outstanding:string}){
    const msg=`Namaste ${d.contact_name||"Customer"}, this is a gentle payment reminder for Invoice #${d.id} with an outstanding balance of ${d.outstanding}. Thank you!`;
    if(navigator.clipboard?.writeText){
      void navigator.clipboard.writeText(msg).then(()=>setReminderStatus(`Copied reminder text for invoice #${d.id}.`));
    }else{
      setReminderStatus(msg);
    }
  }
  return <><article className="profile-card"><h2>Razorpay test payments</h2>
    {state&&<><p>{state.configured?"Test credentials configured.":"api key not set till now"}</p>
    <form onSubmit={create}><label>Outstanding INR invoice<select name="invoice" required={state.configured}><option value="">Select invoice</option>
      {dues.map(d=><option value={d.id} key={d.id}>#{d.id} · {d.contact_name} · {d.outstanding}</option>)}</select></label><button className="button" disabled={busy}>Create test payment link</button></form>
    <ul className="book-list">{state.links.map(l=><li key={l.invoice_id}><span>Invoice #{l.invoice_id} · {l.verified_paid?"Verified test payment":"Awaiting test payment"}</span>
      {l.url&&<a href={l.url} rel="noreferrer">Open test checkout</a>}</li>)}</ul>
    <p>Verified test payments are recorded separately from real receipts.</p></>}{error&&<p role="alert">{error}</p>}</article>
    <article className="profile-card mt-3"><h2>Customer payment reminders (WhatsApp / SMS / Email)</h2>
      <p className="subtext">Send automated reminders via configured gateways or copy ready-to-share message text.</p>
      {reminderStatus&&<p role="status" className="notice">{reminderStatus}</p>}
      {dues.length>0?<ul className="book-list">{dues.map(d=><li key={d.id} style={{flexWrap:"wrap",gap:"0.5rem"}}>
        <span><strong>#{d.id} · {d.contact_name||"Customer"}</strong> · Due {d.outstanding}</span>
        <div className="actions">
          <button type="button" disabled={busy} onClick={()=>void sendReminder(d.id,"whatsapp")}>WhatsApp</button>
          <button type="button" disabled={busy} onClick={()=>void sendReminder(d.id,"sms")}>SMS</button>
          <button type="button" disabled={busy} onClick={()=>void sendReminder(d.id,"email")}>Email</button>
          <button type="button" disabled={busy} onClick={()=>copyReminder(d)}>Copy text</button>
        </div>
      </li>)}</ul>:<p className="subtext">No unpaid sales invoices right now.</p>}
    </article></>;
}
