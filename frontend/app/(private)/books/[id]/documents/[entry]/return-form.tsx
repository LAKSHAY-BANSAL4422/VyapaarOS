"use client";
import {FormEvent, useState} from "react";
import {useRouter} from "next/navigation";

type Line = {id:number;name:string;available:string;batch__code:string|null};
type Draft = {request_id:string;lines:{line:number;quantity:string}[];reason:string;refund_account:string};
type Quote = {total:string;credit:string;refund:string};

export default function ReturnForm({business,entry,kind,currency,lines}:{business:string;entry:string;kind:string;currency:string;lines:Line[]}){
  const router=useRouter();
  const [review,setReview]=useState<{draft:Draft;quote:Quote}|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const remaining=lines.filter(line=>Number(line.available)>0);
  const sale=kind==="sale";
  async function submit(draft:Draft,quote?:Quote){
    setBusy(true);setError("");
    try{
      const session=await fetch("/api/session/",{cache:"no-store"});
      const {csrf}=await session.json();
      const path="/api/books/"+business+"/documents/"+entry+"/returns/";
      const response=await fetch(path+(quote?"":"?preview=1"),{method:"POST",cache:"no-store",
        headers:{"Content-Type":"application/json","X-CSRFToken":csrf},
        body:JSON.stringify({...draft,...(quote?{expected_credit:quote.credit,expected_total:quote.total}:{})})});
      const result=await response.json();
      if(!response.ok)throw new Error(Object.values(result).flat().join(" "));
      if(quote){router.push("/books/"+business+"/documents/"+result.id);router.refresh();}
      else setReview({draft,quote:result});
    }catch(e){setError(e instanceof Error?e.message:"Could not record the return.");}
    finally{setBusy(false);}
  }
  function preview(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    const form=new FormData(event.currentTarget);
    const items=remaining.map(line=>({line:line.id,quantity:String(form.get("qty-"+line.id)||"")})).filter(row=>Number(row.quantity)>0);
    if(!items.length){setError("Enter at least one quantity to return.");return;}
    void submit({request_id:crypto.randomUUID(),lines:items,reason:String(form.get("reason")),refund_account:String(form.get("account"))});
  }
  return <details className="print-controls"><summary>{sale?"Return sold goods":"Return goods to supplier"}</summary>
    <form onSubmit={preview} hidden={!!review}>
      {remaining.map(line=><label key={line.id}>Return quantity · {line.name}{line.batch__code&&" · "+line.batch__code} ({line.available} available)
        <input type="number" name={"qty-"+line.id} step=".001" min="0" max={line.available}/></label>)}
      <label>Reason for return<input name="reason" required maxLength={250}/></label>
      <label>{sale?"Pay any refund from":"Receive any refund into"}<select name="account"><option value="cash">Cash</option><option value="bank">Bank</option></select></label>
      <button className="button" disabled={busy}>Review return</button></form>
    {review&&<><h2>Review return</h2><p>{review.draft.reason}</p>
      <ul>{review.draft.lines.map(row=>{const line=lines.find(line=>line.id===row.line);return <li key={row.line}>{line?.name} {line?.batch__code} · {row.quantity}</li>;})}</ul>
      <dl><div><dt>Return value</dt><dd>{currency} {review.quote.total}</dd></div>
      <div><dt>Applied to outstanding balance</dt><dd>{currency} {review.quote.credit}</dd></div>
      <div><dt>{sale?"Refund paid":"Refund received"} · {review.draft.refund_account}</dt><dd>{currency} {review.quote.refund}</dd></div></dl>
      <div className="actions"><button className="button" disabled={busy} onClick={()=>void submit(review.draft,review.quote)}>Confirm return</button>
      <button disabled={busy} onClick={()=>{setReview(null);setError("");}}>Back to edit</button></div></>}
    {error&&<p role="alert">{error}</p>}</details>;
}
