"use client";
import Link from "next/link";
import {usePathname,useSearchParams} from "next/navigation";
import {BookOpen, Boxes, ChartColumn, ChevronDown, CirclePlus, LayoutDashboard, Menu, Settings} from "lucide-react";
import {useRef} from "react";
import type {Business} from "./businesses";
import {BusinessForm} from "../forms";
import PwaInstall from "../pwa-install";

export default function WorkspaceNav({records,username}:{records:Business[];username:string}) {
  const path=usePathname(), params=useSearchParams();
  const selectedId=path.match(/^\/books\/(\d+)/)?.[1]??params.get("business");
  const business=records.find(b=>String(b.id)===selectedId)??records[0];
  const detail=useRef<HTMLDetailsElement>(null);
  const close=()=>{if(detail.current)detail.current.open=false;};
  const root="/books/"+business?.id;
  const view=params.get("view");
  const items=[
    {name:"Business overview",href:business?"/workspace?business="+business.id:"/workspace",icon:LayoutDashboard,current:path==="/workspace"},
    ...(business?[{name:"Business books",href:root,icon:BookOpen,current:path.startsWith(root+"/")||path===root&&view!=="Stock"&&view!=="Reports"},
      {name:"Stock",href:root+"?view=Stock",icon:Boxes,current:path===root&&view==="Stock"},
      ...(["owner","manager","accountant"].includes(business.role)?[{name:"Reports",href:root+"?view=Reports",icon:ChartColumn,current:path===root&&view==="Reports"}]:[])]:[]),
    {name:"Add a business",href:"/onboarding",icon:CirclePlus,current:path==="/onboarding"&&!selectedId}
  ];
  function content() {return <><nav aria-label="Workspace navigation">{items.map(({name,href,icon:Icon,current})=>
    <Link href={href} key={name} onClick={close} aria-current={current?"page":undefined}><Icon size={18}/>{name}</Link>)}</nav>
    <div className="rail-account"><PwaInstall/><Link className="account-link" href="/account" onClick={close}>
      <span className="avatar">{username.slice(0,1).toUpperCase()}</span><span className="account-name">{username}<small>Account settings</small></span><Settings size={16}/></Link>
      <BusinessForm action="logout"/></div></>;}
  return <aside className="sidebar"><div className="rail-full">{content()}</div>
    <details className="mobile-menu" ref={detail}><summary><Menu size={17}/>Workspace menu<ChevronDown size={15}/></summary>{content()}</details></aside>;
}
