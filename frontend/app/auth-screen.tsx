import {ArrowUpRight, AudioLines, CheckCircle2, ShieldCheck} from "lucide-react";
import Link from "next/link";
import Waveform from "./waveform";
import {BusinessForm} from "./forms";

export default function AuthScreen({action}:{action:"login"|"register"}) {
  const login=action==="login";
  return <section className="auth-shell">
    <div className="auth-art sound-surface">
      <div className="auth-art-top">
        <span className="sound-label"><AudioLines size={17}/> VyapaarOS · Voice workspace</span>
        <h2>Your business,<br/>in your voice.</h2>
        <p>Run billing, udhaar khata, GST checks, stock reorders, and P&amp;L reports in English, Hindi, or Hinglish.</p>
        <ul className="auth-highlights">
          <li><CheckCircle2 size={16}/><span>Voice-first sales, expenses, purchases &amp; navigation</span></li>
          <li><CheckCircle2 size={16}/><span>Double-entry ledger, GST &amp; batch inventory</span></li>
          <li><ShieldCheck size={16}/><span>Private tenant-isolated workspace</span></li>
        </ul>
      </div>
      <div className="auth-art-footer">
        <Link className="demo-invite" href="/demo">Try the live voice demo <ArrowUpRight size={16}/></Link>
      </div>
      <Waveform/>
    </div>
    <div className="auth-fields">
      <div className="auth-fields-header">
        <span className="auth-eyebrow">{login?"Sign in":"Get started"}</span>
        <h1>{login?"Welcome back":"Create your account"}</h1>
        <p>{login?"Sign in to manage your business books and voice assistant.":"Set up a private workspace for your business in seconds."}</p>
      </div>
      <BusinessForm action={action}/>
    </div>
  </section>;
}
