import Link from "next/link";
import {ArrowUpRight, MapPin, Settings2, Store} from "lucide-react";
import {canSeeFinance,getBusinesses} from "../businesses";
import BusinessSelect from "./business-select";
import Summary from "./summary";
import WorkspaceVoice from "./voice";

export default async function Page({searchParams}:{searchParams:Promise<{business?:string}>}) {
  const [records,{business}]=await Promise.all([getBusinesses(),searchParams]);
  const selected=records.find(b=>String(b.id)===business)??records[0];
  if(!selected)return <div className="panel"><Store/><h1>Set up your workspace</h1><p>Add your business to start working with stock, sales and voice commands.</p><Link className="button" href="/onboarding">Add a business</Link></div>;
  const finance=canSeeFinance(selected.role);
  return <div className="dashboard"><div className="business-heading"><div><h1>{selected.name}</h1>
    <p><Store size={15}/>{selected.category}<span>·</span><MapPin size={15}/>{selected.state}<span>·</span>{selected.language}</p></div>
    <BusinessSelect id={selected.id} records={records}/></div>
    {(finance||selected.role==="cashier")&&<WorkspaceVoice key={selected.id} id={selected.id} finance={finance} language={selected.language}/>}
    <Summary id={selected.id}/>
    <div className="dashboard-actions"><Link className="secondary-button" href={"/books/"+selected.id}>Open business books <ArrowUpRight size={16}/></Link>
    {selected.owned&&<Link className="text-action" href={"/onboarding?business="+selected.id}><Settings2 size={16}/>Edit business setup</Link>}</div></div>;
}
