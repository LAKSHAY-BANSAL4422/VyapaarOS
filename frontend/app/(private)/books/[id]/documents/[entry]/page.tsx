import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";
import Link from "next/link";
import Print from "./print";
import ReturnForm from "./return-form";
import { API_INTERNAL_URL } from "../../../../../api-url";

export default async function Page({params}:{params:Promise<{id:string;entry:string}>}){
  const {id,entry}=await params;
  if(!/^\d+$/.test(id)||!/^\d+$/.test(entry))notFound();
  const response=await fetch(`${API_INTERNAL_URL}/api/books/${id}/documents/${entry}/`,{cache:"no-store",headers:{cookie:(await cookies()).toString()}});
  if(response.status===403)redirect("/workspace");
  if(response.status===404)notFound();
  if(!response.ok)throw new Error("Unable to load document");
  const doc=await response.json() as {kind:string;business:string;contact:string;number:string;date:string;currency:string;total:string;memo:string;
    seller_address:string;seller_gstin:string;buyer_address:string;buyer_gstin:string;due_date:string|null;settlement:string;tax_parts:Record<string,string>;
    reference:number|null;can_return:boolean;settlement_parts:Record<string,string>;returns:{id:number;date:string;total:string;reversal__id:number|null}[];
    payslip:{period:string;employee:string;code:string;gross:string;deductions:string;earnings:Record<string,string>|null}|null;
    lines:{id:number;name:string;available:string;quantity:string;unit_price:string;subtotal:string;discount:string;gst_rate:string;gst_amount:string;batch__code:string|null;batch__expiry:string|null}[]};
  const slip=doc.payslip;
  const earnings=slip?.earnings;
  const purchasing=doc.kind.startsWith("purchase");
  const ownAddress=purchasing?doc.buyer_address:doc.seller_address;
  const ownGstin=purchasing?doc.buyer_gstin:doc.seller_gstin;
  const partyAddress=purchasing?doc.seller_address:doc.buyer_address;
  const partyGstin=purchasing?doc.seller_gstin:doc.buyer_gstin;
  return <article className="profile-card invoice"><p className="eyebrow">{doc.business}</p><h1>{slip?"Payslip":doc.kind==="sale"?"Invoice":doc.kind} {doc.number||"#"+entry}</h1>
    <p>Issued {doc.date}{doc.due_date&&" · Due "+doc.due_date}{doc.settlement&&" · "+doc.settlement}</p>
    {ownAddress&&<p>{ownAddress}</p>}{ownGstin&&<p>Business GSTIN · {ownGstin}</p>}
    {doc.contact&&<section><h2>{purchasing?"Supplier":doc.kind.startsWith("sale")?"Billed to":"Contact"}</h2><p>{doc.contact}</p>
      {partyAddress&&<p>{partyAddress}</p>}{partyGstin&&<p>{purchasing?"Supplier":"Customer"} GSTIN · {partyGstin}</p>}</section>}
    {doc.memo&&!slip&&<p>{doc.memo}</p>}
    {slip&&<section><h2>{slip.employee}</h2><p>Pay month {slip.period}{slip.code&&" · Employee "+slip.code}</p>
      {earnings&&<dl>{[["Basic pay","basic_pay"],["Allowance","allowance"],["Bonus","bonus"],["Overtime pay","overtime_pay"]].map(([label,key])=>
        <div key={key}><dt>{label}</dt><dd>{doc.currency} {earnings[key]}</dd></div>)}</dl>}
      {earnings&&Number(earnings.overtime_hours)>0&&<p>{earnings.overtime_hours} overtime hours at {doc.currency} {earnings.overtime_rate} per hour</p>}
      <dl><div><dt>Gross pay</dt><dd>{doc.currency} {slip.gross}</dd></div><div><dt>Deductions</dt><dd>{doc.currency} {slip.deductions}</dd></div></dl></section>}
    {doc.reference&&<p><Link href={"/books/"+id+"/documents/"+doc.reference}>Original document #{doc.reference}</Link></p>}
    {doc.lines.length>0&&<div className="invoice-table"><table><caption>Amounts in {doc.currency}</caption>
      <thead><tr>{["Item","Qty","Unit price","Discount","Net before GST","GST"].map(h=><th key={h} scope="col">{h}</th>)}</tr></thead>
      <tbody>{doc.lines.map(line=><tr key={line.id}><th scope="row">{line.name}{line.batch__code&&<small className="block">Batch {line.batch__code}{line.batch__expiry&&" · Expiry "+line.batch__expiry}</small>}</th><td>{line.quantity}</td><td>{line.unit_price}</td>
        <td>{line.discount}</td><td>{line.subtotal}</td><td>{line.gst_amount} ({line.gst_rate}%)</td></tr>)}</tbody></table></div>}
    {Object.entries(doc.tax_parts).map(([tax,amount])=><p key={tax}>{tax} · {doc.currency} {amount}</p>)}
    {Object.entries(doc.settlement_parts).map(([account,amount])=><p key={account}>{account==="receivables"||account==="payables"?"Applied to outstanding balance":"Refund · "+account} · {doc.currency} {amount}</p>)}
    {doc.returns.length>0&&<section><h2>Returns</h2><ul>{doc.returns.map(note=><li key={note.id}>
      <Link href={"/books/"+id+"/documents/"+note.id}>Return #{note.id}</Link> · {note.date} · {doc.currency} {note.total}{note.reversal__id&&" · Reversed"}</li>)}</ul></section>}
    <h2>{slip?"Net pay":"Total"} {doc.currency} {doc.total}</h2><div className="actions print-controls"><Print/><a className="secondary-button" href={"/api/books/"+id+"/documents/"+entry+"/?format_type=pdf"} download>Download PDF</a><Link href={"/books/"+id}>Business books</Link></div>
    {doc.can_return&&<ReturnForm business={id} entry={entry} kind={doc.kind} currency={doc.currency} lines={doc.lines}/>}</article>;
}
