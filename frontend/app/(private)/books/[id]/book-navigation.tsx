"use client";
import {useEffect,useRef,useState} from "react";
import {BookOpen, ChartColumn, ChevronDown, Search} from "lucide-react";

const groups = [
  {name:"Workspace", tabs:["Overview","Voice assistant","Alerts","Team"]},
  {name:"Finance",tabs:["Transactions","Records","Payments","Trial balance","Reports","Tax check","Offline"]},
  {name:"Operations",tabs:["Stock","Contacts","Operations","Documents"]}
];
type Hit={label:string;tab:string;href?:string};

export default function BookNavigation({tabs,tab,change,busy,items}:{tabs:string[];tab:string;change:(s:string)=>void;busy:boolean;items:Hit[]}){
  const dialog=useRef<HTMLDialogElement>(null);
  const dropdown=useRef<HTMLDivElement>(null);
  const [search,setSearch]=useState("");
  const [open,setOpen]=useState(false);

  useEffect(()=>{const press=(e:KeyboardEvent)=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){e.preventDefault();dialog.current?.showModal();}};
    window.addEventListener("keydown",press);return ()=>window.removeEventListener("keydown",press);},[]);

  useEffect(()=>{if(!open)return;
    const close=(e:MouseEvent)=>{if(dropdown.current&&!dropdown.current.contains(e.target as Node))setOpen(false);};
    document.addEventListener("mousedown",close);return ()=>document.removeEventListener("mousedown",close);},[open]);

  const displayLabel=tab==="Reports"?"Reports & Analytics":tab;

  const matches=[...tabs.map(label=>({label,tab:label} as Hit)),...items]
    .filter(i=>i.label.toLowerCase().includes(search.trim().toLowerCase())).slice(0,24);

  return <><nav className="books-toolbar" aria-label="Business books">
    <div className="book-picker-wrap" ref={dropdown}>
      <button type="button" className="book-picker-btn" disabled={busy} onClick={()=>setOpen(!open)} aria-expanded={open} aria-haspopup="listbox">
        <BookOpen size={17}/>
        <span>{displayLabel}</span>
        <ChevronDown size={14} className={open?"chevron-flip":""}/>
      </button>
      {open&&<div className="book-dropdown" role="listbox" aria-label="Book section">
        {groups.map(group=>{
          const available=group.tabs.filter(t=>tabs.includes(t));
          if(!available.length)return null;
          return <div key={group.name} className="book-dropdown-group">
            <span className="book-dropdown-label">{group.name}</span>
            {available.map(t=><button key={t} role="option" aria-selected={t===tab}
              className={"book-dropdown-item"+(t===tab?" active":"")} disabled={busy}
              onClick={()=>{change(t);setOpen(false);}}>
              {t==="Reports"?"Reports & Analytics":t}
            </button>)}
          </div>;
        })}
      </div>}
    </div>
    {tabs.includes("Reports")&&tab!=="Reports"&&<button className="books-chart-link" disabled={busy} onClick={()=>change("Reports")}><ChartColumn size={16}/>Analytics</button>}
    <button className="book-search" onClick={()=>dialog.current?.showModal()} aria-label="Search books"><Search size={16}/><span>Search books</span><kbd>Ctrl K</kbd></button></nav>
    <dialog ref={dialog} className="book-dialog" aria-label="Search business books" onClose={()=>setSearch("")}><h2>Search business books</h2>
    <label>Search pages, products, contacts and records<input autoFocus value={search} onChange={e=>setSearch(e.target.value)}/></label>
    <ul>{matches.map((m,i)=><li key={i}>{m.href?<a href={m.href}>{m.label}</a>:<button disabled={busy} onClick={()=>{dialog.current?.close();change(m.tab)}}>{m.label}</button>}</li>)}</ul>
    {!matches.length&&<p>No matching records.</p>}<button onClick={()=>dialog.current?.close()}>Close</button></dialog></>;
}
