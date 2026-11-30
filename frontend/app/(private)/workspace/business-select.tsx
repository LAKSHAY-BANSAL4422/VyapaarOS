"use client";
import {useRouter} from "next/navigation";
import {Building2, ChevronDown} from "lucide-react";
export default function BusinessSelect({id,records}:{id:number;records:{id:number;name:string}[]}) {
  const router=useRouter();
  if(records.length<2)return null;
  return <label className="business-select"><Building2 size={16}/><select aria-label="Select business" value={id}
    onChange={e=>router.push("/workspace?business="+e.target.value)}>{records.map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select><ChevronDown size={15}/></label>;
}
