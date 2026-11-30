"use client";
import {useEffect,useRef,useState} from "react";
import {useRouter} from "next/navigation";
import {bookRequest} from "../books/book-request";
import VoiceSale from "../books/[id]/voice-sale";

type Payload=Record<string,unknown>;
type Terms={quantity:string;price:string;product_name:string;contact_id?:number|null;contact_name?:string;new_customer?:string;settlement?:string};
type CreditContext={contact_id:number|null;contact_name:string;new_customer?:boolean;amount:string};
type Sale=Payload & {lines?:Payload[];tax_treatment?:string;settlement?:string;contact?:number;new_customer?:string;amount?:string};
type Draft={data:Sale;total:string;currency:string;date:string;contact?:string;memo?:string;lines:{name:string;qty:string;price:string;discount:string;tax:string;batch:string}[]};
type Tax={treatment:string;rate:string;inclusive:boolean};
const noTax:Tax={treatment:"none",rate:"0",inclusive:false};

export default function WorkspaceVoice({id,finance,language,initialOpen=false,afterPost,onNavigate,onCreated}:{id:number;finance:boolean;language?:string;initialOpen?:boolean;afterPost?:(id:number)=>void;onNavigate?:(tab:string)=>void;onCreated?:()=>void}) {
  const [draft,setDraft]=useState<Draft|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState("");
  const [tax,setTax]=useState(noTax),[dirty,setDirty]=useState(false);
  const [editing,setEditing]=useState(false);
  const previous=useRef<Terms|null>(null),creditContext=useRef<CreditContext|null>(null),pendingAction=useRef<Payload|null>(null);
  const speechLanguage=useRef(language==="Hindi"||language==="हिन्दी"?"hi-IN":"en-IN");
  const postPending=useRef(false);
  const router=useRouter();
  const review=useRef<HTMLElement>(null);
  useEffect(()=>{if(draft)review.current?.focus();},[draft]);
  const root="/api/books/"+id+"/";
  async function preview(data:Sale,selection:Tax){
    const hasLines=Array.isArray(data.lines)&&data.lines.length>0;
    const payload=hasLines?{...data,tax_treatment:selection.treatment,lines:(data.lines??[]).map(line=>({...line,
      gst_rate:selection.treatment==="none"?"0":selection.rate,inclusive:selection.treatment!=="none"&&selection.inclusive}))}:
      {...data,tax_treatment:"none"};
    const result=await bookRequest(root,"transactions/?preview=1",payload);
    setError("");setDraft({...result,data:payload});setTax(hasLines?selection:noTax);setDirty(false);setEditing(false);
  }
  function discard(){previous.current=null;creditContext.current=null;pendingAction.current=null;setEditing(false);setDraft(null);setDirty(false);setTax(noTax);setError("");}
  async function post() {
    if(!draft||dirty||postPending.current)return false;
    postPending.current=true;setBusy(true);setError("");
    try {
      const record=await bookRequest(root,"transactions/",draft.data);
      if("speechSynthesis" in window){
        const hindi=speechLanguage.current==="hi-IN";
        const kLabel={"expense":"Expense","purchase":"Purchase","receipt":"Receipt"}[draft.data.kind as string]||"Sale";
        const receipt=new SpeechSynthesisUtterance((hindi?kLabel+" दर्ज हुआ। कुल ":kLabel+" recorded. Total ")+draft.currency+" "+record.total);
        receipt.lang=speechLanguage.current;
        try{window.speechSynthesis.cancel();window.speechSynthesis.speak(receipt);}catch{/* The invoice remains available if speech output is unavailable. */}
      }
      if(afterPost)afterPost(record.id);else router.push("/books/"+id+"/documents/"+record.id);
      router.refresh();
      return true;
    }catch(e){setError(e instanceof Error?e.message:"Could not post the sale.");setBusy(false);postPending.current=false;return false;}
  }
  function changeTax(change:Partial<Tax>){setTax({...tax,...change});setDirty(true);}
  const isCredit=draft?.data.settlement==="credit";
  const hasLines=(draft?.lines.length??0)>0;
  return <div>{editing&&<p className="notice">Correct the draft by saying “quantity 8”, “price 90”, “product RICE” or “GST 5 percent intrastate”. <button onClick={discard}>Cancel sale</button></p>}
    <VoiceSale finance={finance} language={language} initialOpen={initialOpen} disabled={busy} cloudBusiness={id}
      interpret={async(text,lang,provider)=>{
        speechLanguage.current=lang;
        const command=text.toLowerCase().trim().replace(/[.!?।]+$/,"");
        if(/^(cancel sale|cancel|रद्द करो|बिक्री रद्द करो|रद्द)$/.test(command)){discard();return {answer:"Draft cancelled."};}
        if(/^(confirm sale|confirm and post|confirm|haan|pakka karo|बिक्री पक्की करो|बिक्री की पुष्टि करें|जी हाँ)$/.test(command)&&draft){
          if(dirty)return {clarification:"Review the current sale and tax total first."};
          return await post()?{answer:"Sale recorded."}:{clarification:"Check the review before retrying."};
        }
        if(draft){setDraft(null);setEditing(true);}
        const result=await bookRequest(root,"voice-draft/",{text,language:lang,previous:previous.current,credit_context:creditContext.current,
          pending_action:pendingAction.current,...(provider?{provider}:{})});
        pendingAction.current=result.pending_action??null;
        if(result.navigate&&!result.pending_action){
          if(onNavigate)onNavigate(result.navigate);
          else router.push("/books/"+id+"?view="+encodeURIComponent(result.navigate));
        }
        if(result.created&&onCreated)onCreated();
        if(result.credit_context)creditContext.current=result.credit_context;
        if(result.terms?.product_name){previous.current=result.terms;creditContext.current=null;}
        if(result.clarification&&previous.current)setEditing(true);
        return result;
      }}
      preview={async raw=>{const data=raw as Sale;
        const rate=data.lines?.[0]?.gst_rate?String(data.lines[0].gst_rate):"0";
        await preview(data,data.tax_treatment&&data.lines?.length?{treatment:data.tax_treatment,rate,inclusive:false}:tax);}}/>
    {draft&&<section ref={review} tabIndex={-1} className="profile-card voice-review" aria-label={"Review "+(draft.data.kind||"sale")}><h2>{draft.data.kind==="expense"?"Review expense":draft.data.kind==="purchase"?"Review purchase":draft.data.kind==="receipt"?"Review receipt":isCredit?"Review credit sale":"Review cash sale"}</h2>
      <p>{draft.date} · {draft.contact||"Walk-in customer"}{draft.data.new_customer?" (new customer — will be added to Contacts)":""} · {isCredit?"Credit (Udhaar)":"Cash"}</p>
      {hasLines?<p>Say “price 90” to correct the draft, “cancel sale” to discard it, or “confirm sale” to post this total.</p>:
        <p>{draft.memo||"Transaction"} · Say “confirm” or click Confirm and post.</p>}
      {hasLines&&<><ul className="book-list">{draft.lines.map((line,i)=><li key={i}><strong>{line.name}{line.batch&&" · "+line.batch}</strong><span>{line.qty} × {line.price} · GST {line.tax}</span></li>)}</ul>
      <fieldset disabled={busy} className="setup-fields"><label>GST treatment<select value={tax.treatment} onChange={e=>changeTax({treatment:e.target.value})}>
        <option value="none">No GST charged</option><option value="intrastate">CGST and SGST</option><option value="interstate">IGST</option><option value="ut">CGST and UTGST</option></select></label>
        {tax.treatment!=="none"&&<><label>GST rate (%)<input type="number" min="0" max="100" step=".01" value={tax.rate} onChange={e=>changeTax({rate:e.target.value})}/></label>
        <label><input type="checkbox" checked={tax.inclusive} onChange={e=>changeTax({inclusive:e.target.checked})}/>Price includes GST</label></>}</fieldset></>}
      {dirty?<p>Recalculate to review the new total.</p>:<p><strong>Total {draft.currency} {draft.total}</strong></p>}{error&&<p role="alert">{error}</p>}
      <div className="actions">{dirty?<button disabled={busy} onClick={async()=>{setBusy(true);try{await preview(draft.data,tax);}catch(e){setError(e instanceof Error?e.message:"Review failed.");}finally{setBusy(false);}}}>Recalculate sale</button>:
        <button className="button" disabled={busy} onClick={post}>{busy?"Posting…":"Confirm and post"}</button>}
      {hasLines&&<button disabled={busy} onClick={()=>{setDraft(null);setError("");setEditing(true);}}>Correct sale</button>}
      <button disabled={busy} onClick={discard}>Discard draft</button></div></section>}</div>;
}
