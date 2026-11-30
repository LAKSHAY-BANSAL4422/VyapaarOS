"use client";

import Link from "next/link";
import Reports from "./reports";
import Operations from "./operations";
import WorkspaceVoice from "../../workspace/voice";
import {bookRequest} from "../book-request";
import Documents from "./documents";
import Offline from "./offline";
import Payments from "./payments";
import BookNavigation from "./book-navigation";
import Opening from "./opening";
import Tax from "./tax";
import Bank from "./bank";
import Catalogue, {BillingProduct, type Product} from "./catalogue";
import Outstanding from "./outstanding";
import Alerts from "./alerts";
import { FormEvent, useCallback, useEffect, useState } from "react";

type Contact = {id:number; name:string; kind:string; phone:string; address:string; gstin:string};
type Entry = {id:number; invoice_number:string; date:string; kind:string; contact_name:string; total:string; outstanding:string; memo:string};
type BooksData = {id:number;name:string;language?:string;username:string;currency:string|null;role:string; products:Product[]; contacts:Contact[]; entries:Entry[]; balances:Record<string,string>};
type Payload = Record<string,unknown>;
type Draft = {data:Payload; total:string; contact:string; date:string; memo:string; lines:{name:string;qty:string;price:string;discount:string;tax:string;batch:string}[]};
const kinds = ["purchase","sale","receipt","payment","expense"];
const title = (s:string)=>s.charAt(0).toUpperCase()+s.slice(1);
function Field({name,label,type="text",step,required=true}:{name:string;label:string;type?:string;step?:string;required?:boolean}) {
  return <label>{label}<input name={name} type={type} step={step} required={required}/></label>;
}

export default function Books({initial,initialTab}:{initial:BooksData;initialTab?:string}) {
  const [books,setBooks]=useState(initial);
  const [kind,setKind]=useState(initial.role==="cashier"?"sale":"purchase");
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState("");
  const [draft,setDraft]=useState<Draft|null>(null);
  const [lines,setLines]=useState(1);
  const [editingContact,setEditingContact]=useState<Contact|null>(null);
  const [members,setMembers]=useState<{user__username:string;role:string}[]>([]);
  const [statement,setStatement]=useState<{id:number;name:string;balance:string;rows:{date:string;record:number;kind:string;change:string;balance:string}[]}|null>(null);
  const root="/api/books/"+books.id+"/";
  const finance=["owner","manager","accountant"].includes(books.role);
  const trade=finance || books.role==="cashier";
  const stock=finance || books.role==="stock";
  const tabs=["Overview","Stock",...(trade?["Contacts","Transactions","Voice assistant","Records"]:[]),...(finance?["Trial balance","Reports","Tax check","Operations","Documents","Offline","Payments","Alerts"]:[]),...(books.role==="owner"?["Team"]:[])];
  const [tab,setTab]=useState(initialTab&&tabs.includes(initialTab)?initialTab:"Overview");
  const amount=(value:string)=>books.currency+" "+value;
  const request=useCallback((path:string,data?:Payload,method="POST")=>bookRequest(root,path,data,method),[root]);
  useEffect(()=>{
    if(tab!=="Team")return;
    let active=true;
    request("members/").then(rows=>{if(active)setMembers(rows);}).catch(error=>{if(active)setMessage(error.message);});
    return ()=>{active=false;};
  },[tab,request]);
  async function run(task:()=>Promise<void>){
    setBusy(true);setMessage("");
    try {await task();} catch(e){setMessage(e instanceof Error?e.message:"Request failed.");} finally {setBusy(false);}
  }
  function selectTab(next:string){
    setTab(next);
    const query=next==="Overview"?"":"?view="+encodeURIComponent(next);
    window.history.replaceState(null,"","/books/"+books.id+query);
  }
  function navigate(next:string){
    selectTab(next);setDraft(null);setMessage("");
    if(next==="Transactions"&&!finance) setKind("sale");
  }
  function save(event:FormEvent<HTMLFormElement>,path:string){
    event.preventDefault();
    const form=event.currentTarget;
    const data=Object.fromEntries(new FormData(form));
    void run(async()=>{
      await request(path,data);
      setBooks(await request(""));
      if(path==="members/")setMembers(await request(path));
      form.reset();setMessage("Saved.");
    });
  }
  function preview(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    const fields=new FormData(event.currentTarget);
    const data:Payload=Object.fromEntries([...fields].filter(([,v])=>v!==""));
    data.request_id=crypto.randomUUID(); data.kind=kind;
    if(kind==="purchase"||kind==="sale"){
      data.lines=fields.getAll("product").map((p,i)=>({product:p,quantity:fields.getAll("quantity")[i],unit_price:fields.getAll("unit_price")[i],
        ...(fields.getAll("batch_code")[i]?{batch_code:fields.getAll("batch_code")[i]}:{}),
        ...(fields.getAll("expiry")[i]?{expiry:fields.getAll("expiry")[i]}:{}),
        discount:fields.getAll("discount")[i] || "0",gst_rate:fields.getAll("gst_rate")[i] || "0",inclusive:fields.getAll("pricing")[i]==="inclusive"}));
      delete data.product;delete data.quantity;delete data.unit_price;
    }
    void run(async()=>{const result=await request("transactions/?preview=1",data);setDraft({data,...result});});
  }
  function confirm(){
    if(!draft)return;
    void run(async()=>{
      const result=await request("transactions/",draft.data);
      setBooks(await request("")); setDraft(null);selectTab("Records");setMessage("Recorded #"+result.id+".");
    });
  }
  const goods=kind==="purchase"||kind==="sale";
  const low=books.products.filter(p=>Number(p.quantity)<=Number(p.reorder_level));
  const pendingDues=books.entries.filter(e=>e.kind==="sale"&&Number(e.outstanding)>0);
  return <><p className="eyebrow">{books.name}</p><h1>Business books</h1>
    {trade && (tab==="Voice assistant" || tab==="Overview") && <WorkspaceVoice key={tab} id={books.id} finance={finance} language={books.language} initialOpen={tab==="Voice assistant"}
      onNavigate={navigate} onCreated={()=>void run(async()=>setBooks(await request("")))}
      afterPost={record=>{selectTab("Records");void run(async()=>{setBooks(await request(""));setMessage("Recorded #"+record+".");});}}/>}
    {(low.length>0 || (finance && pendingDues.length>0)) && <div className="proactive-alerts-stack mt-3" role="region" aria-label="Proactive alerts">
      {low.length>0 && <div className="proactive-alert-row">
        <span><strong>Low stock alert:</strong> {low.map(p=>`${p.name} (${p.quantity} ${p.unit})`).join(", ")}.</span>
        <button type="button" className="ghost-button" onClick={()=>navigate(finance?"Operations":"Stock")}>Reorder</button>
      </div>}
      {finance && pendingDues.length>0 && <div className="proactive-alert-row">
        <span><strong>Pending dues:</strong> {pendingDues.length} unpaid sale(s) totaling {amount(books.balances?.["receivables"]??"0.00")}.</span>
        <button type="button" className="ghost-button" onClick={()=>navigate("Payments")}>Collect</button>
      </div>}
    </div>}
    <BookNavigation tabs={tabs} tab={tab} busy={busy} change={navigate} items={[
      ...books.products.map(p=>({label:p.name+" · "+p.sku,tab:"Stock"})),
      ...books.contacts.map(c=>({label:c.name+" · "+c.kind,tab:"Contacts"})),
      ...books.entries.map(e=>({label:(e.invoice_number||"#"+e.id)+" · "+e.kind+" "+e.contact_name,tab:"Records",href:"/books/"+books.id+"/documents/"+e.id}))
    ]}/>
    {message && <p role="status" className="notice">{message}</p>}
    {tab==="Reports" && <Reports id={books.id} currency={books.currency} language={books.language}/>}
    {tab==="Alerts" && <Alerts request={request}/>}
    {tab==="Tax check" && <Tax id={books.id}/>}
    {tab==="Documents" && <Documents id={books.id} products={books.products} suppliers={books.contacts.filter(c=>c.kind==="supplier")} currency={books.currency} onPosted={async()=>setBooks(await request(""))}/>}
    {tab==="Offline" && <Offline id={books.id} username={books.username}/>}
    {tab==="Payments" && <Payments id={books.id} dues={books.entries.filter(e=>e.kind==="sale"&&Number(e.outstanding)>0)}/>}
    {tab==="Payments" && <Bank id={books.id}/>}
    {tab==="Operations" && <Operations id={books.id} products={books.products} suppliers={books.contacts.filter(c=>c.kind==="supplier")} onPosted={async()=>setBooks(await request(""))}/>}
    {tab==="Overview" && <article className="profile-card-modern">
      <div className="reports-card-header">
        <div className="flex-center gap-2">
          <div className="icon-badge-round emerald">
            <span style={{fontSize: "1.1rem"}}>📊</span>
          </div>
          <div>
            <h2>Books Overview</h2>
            <p className="subtext">{books.name} · Role: {books.role.toUpperCase()}</p>
          </div>
        </div>
        <div className="actions">
          <button className="secondary-button" onClick={()=>navigate("Transactions")}>Record Transaction</button>
          {finance && <button className="secondary-button" onClick={()=>navigate("Reports")}>View Reports</button>}
        </div>
      </div>
      {!books.currency && <p className="notice">Complete business setup before recording transactions.</p>}
      
      {/* Quick Visual Stats */}
      <div className="catalogue-analytics-row mt-3">
        <div className="cat-stat-card">
          <span>Active Catalogue</span>
          <strong>{books.products?.length ?? 0} SKUs</strong>
        </div>
        <div className="cat-stat-card">
          <span>Reorder Attention</span>
          <strong className={low.length > 0 ? "text-amber" : "text-emerald"}>
            {low.length > 0 ? `${low.length} Low Stock` : "All Healthy"}
          </strong>
        </div>
        {finance && books.currency && (
          <div className="cat-stat-card">
            <span>Customer Receivables</span>
            <strong className="text-cyan">{amount(books.balances?.["receivables"] ?? "0.00")}</strong>
          </div>
        )}
      </div>

      {finance && books.currency && books.balances && (
        <div className="pnl-stat-cards-grid mt-4">
          {["cash", "bank", "receivables"].map(a => (
            <div key={a} className="pnl-stat-box">
              <span className="pnl-box-label">{title(a)}</span>
              <strong className="pnl-box-val">{amount(books.balances?.[a] ?? "0.00")}</strong>
            </div>
          ))}
        </div>
      )}

      {low.length > 0 && (
        <div className="notice-subtle mt-4">
          <strong>Restock Alert:</strong> Low quantities detected for {low.map(p => p.name).join(", ")}.
        </div>
      )}
    </article>}
    {tab==="Overview" && finance && books.currency && <Opening request={request} refresh={async()=>setBooks(await request(""))}/>}
    {tab==="Stock" && <><Catalogue root={root} products={books.products} save={stock?async(id,data)=>{
      await request("products/"+id+"/",data,"PATCH");setBooks(await request(""));
    }:undefined}/>
      {stock && <article className="profile-card"><h2>Add product</h2><form onSubmit={e=>save(e,"catalogue/products/")}>
        <Field name="name" label="Product name"/><Field name="sku" label="SKU"/><Field name="unit" label="Unit of measure"/>
        <Field name="category" label="Category (optional)" required={false}/><Field name="barcode" label="Barcode (optional)" required={false}/>
        <label>Reorder level<input name="reorder_level" type="number" min="0" step=".001" defaultValue="0" required/></label>
        <button disabled={busy} className="button">Save product</button></form></article>}</>}
    {tab==="Contacts" && <><article className="profile-card"><h2>Customers and suppliers</h2><ul className="book-list">{books.contacts.map(c=><li key={c.id}><strong>{c.name}</strong><span>{title(c.kind)} · {c.phone}</span>
      {(finance||c.kind==="customer")&&<><button onClick={()=>setEditingContact(c)}>Edit contact</button>
      <button onClick={()=>void run(async()=>setStatement({id:c.id,...await request("statements/"+c.id+"/")}))}>View statement</button></>}</li>)}</ul></article>
      {editingContact&&<article className="profile-card"><h2>Edit {editingContact.name}</h2>
        <form key={editingContact.id} onSubmit={e=>{e.preventDefault();const fields=Object.fromEntries(new FormData(e.currentTarget));
          void run(async()=>{await request("contacts/"+editingContact.id+"/",fields,"PATCH");setBooks(await request(""));
            setEditingContact(null);setStatement(null);setMessage("Contact updated.");});}}>
          <label>Name<input name="name" defaultValue={editingContact.name} required/></label>
          <label>Phone number<input name="phone" type="tel" defaultValue={editingContact.phone}/></label>
          <label>Billing address<input name="address" defaultValue={editingContact.address}/></label>
          <label>GSTIN<input name="gstin" defaultValue={editingContact.gstin}/></label>
          <div className="actions"><button className="button" disabled={busy}>Save changes</button>
          <button type="button" onClick={()=>setEditingContact(null)}>Cancel</button></div></form></article>}
      {statement&&<article className="profile-card"><h2>{statement.name}</h2><p>Outstanding · {amount(statement.balance)}</p><ul className="book-list">
        {statement.rows.map(r=><li key={r.record}><span>{r.date} · #{r.record} {r.kind}</span><span>{r.change} · Balance {r.balance}</span></li>)}</ul>
        <a href={root+"statements/"+statement.id+"/?export=csv"}>Download statement CSV</a></article>}
      <article className="profile-card"><h2>Add contact</h2><form onSubmit={e=>save(e,"catalogue/contacts/")}><Field name="name" label="Contact name"/>
        <label>Contact type<select name="kind"><option>customer</option><option>supplier</option></select></label>
        <Field name="phone" label="Phone" required={false}/>
        <Field name="address" label="Billing address (optional)" required={false}/>
        <Field name="gstin" label="GSTIN (optional)" required={false}/>
        <button disabled={busy} className="button">Save contact</button></form></article></>}
    {tab==="Transactions" && <article className="profile-card"><h2>{draft?"Review transaction":"Record a transaction"}</h2>
      <form hidden={!!draft} onSubmit={preview}><label>Transaction type<select value={kind} onChange={e=>{setKind(e.target.value);setLines(1);}}>{(finance?kinds:["sale","receipt"]).map(k=><option key={k} value={k}>{title(k)}</option>)}</select></label>
      <div key={kind} className="setup-fields"><label>Settlement<select name="settlement">{(goods?["cash","bank","upi","credit"]:["cash","bank","upi"]).map(s=><option key={s}>{s}</option>)}</select></label>
      {goods && <label>Contact<select name="contact"><option value="">Walk-in / unnamed</option>{books.contacts.filter(c=>c.kind===(kind==="sale"?"customer":"supplier")).map(c=><option value={c.id} key={c.id}>{c.name}</option>)}</select></label>}
      {(kind==="receipt"||kind==="payment") && <Outstanding root={root} kind={kind} currency={books.currency}/>}
      {!goods && <Field name="amount" label="Amount" type="number" step=".01"/>}</div>
      {goods && <><label>Domestic GST treatment<select name="tax_treatment"><option value="none">No GST charged</option>
        <option value="interstate">Interstate · IGST</option><option value="intrastate">Intrastate · CGST and SGST</option>
        <option value="ut">Intraterritory · CGST and UTGST</option></select></label>
        {Array.from({length:lines},(_,i)=><fieldset className="setup-fields" key={i}><BillingProduct products={books.products} purchasing={kind==="purchase"}/>
      <Field name="quantity" label="Quantity" type="number" step=".001"/><Field name="unit_price" label="Unit price" type="number" step=".01"/>
      <label>Line discount<input name="discount" type="number" min="0" step=".01" defaultValue="0"/></label>
      <label>Applicable GST rate (%)<input name="gst_rate" type="number" min="0" max="100" step=".01" defaultValue="0"/></label>
      <label>Unit pricing<select name="pricing"><option value="exclusive">Excludes GST</option><option value="inclusive">Includes GST</option></select></label></fieldset>)}
      <div className="actions"><button type="button" onClick={()=>setLines(lines+1)}>Add line</button>{lines>1&&<button type="button" onClick={()=>setLines(lines-1)}>Remove last line</button>}</div></>}
      <Field name="memo" label="Description" required={kind==="expense"}/>
      {goods && <Field name="due_date" label="Due date (optional)" type="date" required={false}/>}
      <button disabled={busy} className="button">Review transaction</button></form>
      {draft && <><p>{title(kind)} · {String(draft.data.settlement)} · <strong>{amount(draft.total)}</strong></p>
      <p>{draft.date} · {draft.contact||"No named contact"}</p><p>{draft.memo}</p>
      <ul className="book-list">{draft.lines.map((line,i)=><li key={i}><strong>{line.name}{line.batch&&" · Batch "+line.batch}</strong><span>{line.qty} × {line.price} · Discount {line.discount} · GST {line.tax}</span></li>)}</ul>
      <div className="actions"><button className="button" disabled={busy} onClick={confirm}>Confirm and post</button><button disabled={busy} onClick={()=>setDraft(null)}>Back to edit</button></div></>}</article>}
    {tab==="Records" && <article className="profile-card"><h2>Recent records</h2><ul className="book-list">{books.entries.map(e=><li key={e.id}><Link href={"/books/"+books.id+"/documents/"+e.id}>{e.invoice_number||"#"+e.id} · {title(e.kind)} · {e.contact_name||e.memo||e.date}</Link>
      <span>{amount(e.total)}{Number(e.outstanding)>0 && " · Due "+amount(e.outstanding)}</span></li>)}</ul>
      {finance&&<details><summary>Reverse a posted transaction</summary><form onSubmit={e=>{e.preventDefault();const form=new FormData(e.currentTarget);
        void run(async()=>{const result=await request("documents/"+form.get("record")+"/reverse/",{reason:form.get("reason")});
          setBooks(await request(""));setMessage("Reversal recorded as #"+result.id+".");});}}>
        <label>Original record<select name="record" required><option value="">Choose a transaction</option>{books.entries.filter(e=>[...kinds,"sale return","purchase return"].includes(e.kind)).map(e=><option key={e.id} value={e.id}>#{e.id} · {e.kind} · {amount(e.total)}</option>)}</select></label>
        <Field name="reason" label="Reason for reversal"/><label><input type="checkbox" required/> Confirm the reversing journal and stock movements.</label><button disabled={busy}>Post reversal</button>
      </form></details>}</article>}
    {tab==="Trial balance" && <article className="profile-card"><h2>Trial balance</h2><p>Positive balances are debits. Negative balances are credits.</p>
      <ul className="book-list">{Object.entries(books.balances).map(([a,v])=><li key={a}><strong>{title(a)}</strong><span>{amount(v)}</span></li>)}</ul></article>}
    {tab==="Team" && <article className="profile-card"><h2>Team access</h2><ul className="book-list">{members.map(m=><li key={m.user__username}><span>{m.user__username} · {m.role}</span>
      <button disabled={busy} onClick={()=>void run(async()=>{await request("members/",{username:m.user__username},"DELETE");setMembers(await request("members/"));})}>Remove access</button></li>)}</ul>
      <form onSubmit={e=>save(e,"members/")}><Field name="username" label="Existing account username"/><label>Role<select name="role">{["manager","accountant","cashier","stock","employee"].map(r=><option key={r}>{r}</option>)}</select></label>
      <button className="button" disabled={busy}>Save access</button></form></article>}
  </>;
}
