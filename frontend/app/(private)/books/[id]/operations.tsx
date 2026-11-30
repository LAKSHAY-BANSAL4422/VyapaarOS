"use client";
import {FormEvent,useEffect,useState} from "react";
import Link from "next/link";

type ListItem={id:number;name:string};
type Data={staff:(ListItem&{code:string;basic_pay:string})[];reminders:{id:number;description:string;due:string}[];attendance:{employee__name:string;date:string;status:string}[];
 leave_summary?:{employee__name:string;present:number;absent:number;leave:number}[];
 pay:{employee__name:string;period:string;entry_id:number;entry__total:string}[];
 rates:{id:number;employee__name:string;effective_month:string;basic_pay:string}[];
 orders:{id:number;supplier__name:string;product__name:string;quantity:string;received_id:number|null}[]};

export default function Operations({id,products,suppliers,onPosted}:{id:number;products:ListItem[];suppliers:ListItem[];onPosted:()=>Promise<void>}) {
  const [data,setData]=useState<Data|null>(null);
  const [action,setAction]=useState("staff");
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const url="/api/books/"+id+"/operations/";
  useEffect(()=>{const abort=new AbortController();fetch(url,{cache:"no-store",signal:abort.signal}).then(async r=>{
    if(!r.ok)throw Error("Unable to load operations.");setData(await r.json());
  }).catch(e=>{if(!abort.signal.aborted)setError(e.message)});return ()=>abort.abort();},[url]);
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();const form=event.currentTarget;
    const values:Record<string,string>=Object.fromEntries(new FormData(form)) as Record<string,string>;
    if(action==="pay"||action==="salary")values.period+="-01";
    setBusy(true);setError("");
    try{
      const {csrf}=await (await fetch("/api/session/",{cache:"no-store"})).json();
      const res=await fetch(url,{method:"POST",headers:{"Content-Type":"application/json","X-CSRFToken":csrf},body:JSON.stringify({...values,action})});
      if(!res.ok){const body=await res.json();throw Error(Object.values(body).flat().join(" "));}
      const fresh=await fetch(url,{cache:"no-store"});if(!fresh.ok)throw Error("Saved. Reload to view the update.");
      setData(await fresh.json());form.reset();await onPosted();
    }catch(e){setError(e instanceof Error?e.message:"Request failed.");} finally{setBusy(false);}
  }
  function select(name:string,label:string,items:ListItem[]){
    return <label>{label}<select name={name} required><option value="">Select {label.toLowerCase()}</option>{items.map(i=><option key={i.id} value={i.id}>{i.name}</option>)}</select></label>;
  }
  const names:Record<string,string>={staff:"Add employee",salary:"Set salary rate",attendance:"Record attendance",pay:"Post payroll",order:"Create purchase order",receive:"Receive order on credit",remind:"Set reminder",complete:"Complete reminder"};
  return <article className="profile-card"><h2>Business operations</h2>{error&&<p role="alert">{error}</p>}
    {data&&<><label>Operation<select value={action} onChange={e=>{setError("");setAction(e.target.value)}}>{Object.entries(names).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
    <form key={action} onSubmit={submit}>
      {action==="remind"&&<><label>Reminder description<input name="description" required maxLength={200}/></label><label>Due date<input name="due" type="date" required/></label></>}
      {action==="complete"&&select("reminder","Reminder",data.reminders.map(r=>({id:r.id,name:r.due+" · "+r.description})))}
      {action==="staff"&&<><label>Employee name<input name="name" required/></label><label>Employee code<input name="code" required/></label><label>Monthly basic pay<input name="basic_pay" type="number" min="0" step=".01" required/></label></>}
      {["attendance","pay","salary"].includes(action)&&select("employee","Employee",data.staff)}
      {action==="salary"&&<><label>Effective month<input type="month" name="period" required/></label>
        <label>Monthly basic pay<input name="basic_pay" type="number" min="0" step=".01" required/></label></>}
      {action==="attendance"&&<><label>Attendance date<input name="date" type="date" required/></label><label>Status<select name="status"><option>present</option><option>absent</option><option>leave</option></select></label></>}
      {action==="pay"&&<><label>Pay month<input name="period" type="month" required/></label>
        <label>Bonus<input type="number" name="bonus" min="0" step=".01" defaultValue="0" required/></label>
        <label>Approved overtime hours<input type="number" name="overtime_hours" min="0" max="744" step=".01" defaultValue="0" required/></label>
        <label>Overtime hourly rate<input type="number" name="overtime_rate" min="0" step=".01" defaultValue="0" required/></label>
        <label>Allowance<input name="allowance" type="number" min="0" step=".01" defaultValue="0" required/></label><label>Deduction<input name="deduction" type="number" min="0" step=".01" defaultValue="0" required/></label>
        <label>Paid from<select name="settlement"><option>bank</option><option>cash</option></select></label>
        <label><input type="checkbox" required/> I confirm the earnings, deductions and manual payment.</label></>}
      {action==="order"&&<>{select("supplier","Supplier",suppliers)}{select("product","Product",products)}
        <label>Quantity<input type="number" name="quantity" step=".001" min=".001" required/></label><label>Unit price (no GST charged)<input type="number" name="unit_price" step=".01" min=".01" required/></label></>}
      {action==="receive"&&select("order","Open purchase order",data.orders.filter(o=>!o.received_id).map(o=>({id:o.id,name:"#"+o.id+" · "+o.supplier__name+" · "+o.quantity+" "+o.product__name})))}
      {action==="receive"&&<><label>Received batch code (optional)<input name="batch_code" maxLength={64}/></label>
        <label>Batch expiry (optional)<input type="date" name="expiry"/></label></>}
      <button className="button" disabled={busy}>{names[action]}</button></form>
      <h2>{action==="staff"?"Employees":action==="salary"?"Salary changes":action==="attendance"?"Attendance":action==="pay"?"Payroll records":action==="remind"||action==="complete"?"Open reminders":"Purchase orders"}</h2>
      {action==="attendance"&&(data.leave_summary?.length??0)>0&&<p className="subtext">This month: {data.leave_summary!.map(l=>`${l.employee__name} (${l.present}P / ${l.leave}L / ${l.absent}A)`).join(" · ")}</p>}
      <ul className="book-list">{action==="remind"||action==="complete"?data.reminders.map(r=><li key={r.id}>{r.due} · {r.description}</li>):action==="staff"?data.staff.map(s=><li key={s.id}>{s.name} · {s.code} · Basic pay {s.basic_pay}</li>):
        action==="attendance"?data.attendance.map((r,i)=><li key={i}>{r.date} · {r.employee__name} · {r.status}</li>):
        action==="salary"?data.rates.map(r=><li key={r.id}>{r.effective_month.slice(0,7)} · {r.employee__name} · Monthly basic pay {r.basic_pay}</li>):
        action==="pay"?data.pay.map(r=><li key={r.entry_id}>{r.period.slice(0,7)} · {r.employee__name} · Net pay {r.entry__total}
          <Link href={"/books/"+id+"/documents/"+r.entry_id}>Open payslip</Link></li>):
        data.orders.map(o=><li key={o.id}>#{o.id} · {o.supplier__name} · {o.quantity} {o.product__name} · {o.received_id?"Received":"Open"}</li>)}</ul></>}</article>;
}
