"use client";
import { FormEvent, useEffect, useRef, useState } from "react";
import Link from "next/link";

type Action = "register" | "login" | "logout";
export function BusinessForm({ action }: { action: Action }) {
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [ready, setReady] = useState(false);
  const userRef = useRef<HTMLInputElement>(null);
  const passRef = useRef<HTMLInputElement>(null);
  useEffect(() => setReady(true), []);
  const auth = action === "login" || action === "register";
  const label = {login:"Sign in", register:"Create account", logout:"Sign out"}[action];
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    setPending(true);
    setError("");
    try {
      const session = await fetch("/api/session/", {cache:"no-store"});
      if (!session.ok) throw new Error("Could not open a session. Try again.");
      const { csrf,username } = await session.json();
      let clearDeviceCopies = async () => {};
      if(action==="logout" && "indexedDB" in window){
        const {localExpenses,writeExpense}=await import("./offline-db");
        const copies=(await localExpenses()).filter(row=>row.username===username);
        if(copies.some(r=>r.status!=="Synchronised") && !window.confirm("Signing out will remove pending expenses from this device. Sign out anyway?")){
          setPending(false);return;
        }
        clearDeviceCopies=async()=>{for(const row of copies)await writeExpense(row.id);};
      }
      const result = await fetch("/api/" + action + "/", {method:"POST",
        headers: {"Content-Type":"application/json", "X-CSRFToken":csrf}, body:JSON.stringify(data)});
      if (!result.ok) {
        const details = await result.json().catch(() => ({}));
        throw new Error(Object.values(details).flat().join(" ") || "Request failed. Try again.");
      }
      await clearDeviceCopies();
      const business = new URLSearchParams(window.location.search).get("business");
      const workspace = business && /^\d+$/.test(business) ? "/workspace?business="+business : "/workspace";
      window.location.assign(action === "logout" ? "/" : action === "register" ? "/onboarding" : workspace);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Please try again.");
      setPending(false);
    }
  }
  return <form method="post" onSubmit={submit} className={auth?"auth-form":undefined}>{auth && <>
    <label>Username<input ref={userRef} name="username" autoComplete="username" placeholder="Enter your username" maxLength={150} required/></label>
    <label>Password<input ref={passRef} name="password" type="password" autoComplete={action === "register" ? "new-password":"current-password"} placeholder="Enter your password" required/></label>
    {action === "register" && <small className="auth-hint">Use at least eight characters. Avoid common passwords.</small>}</>}
    {error && <p role="alert" className="auth-error">{error}</p>}
    <button className={action === "logout" ? "quiet":"button auth-submit"} disabled={!ready || pending}>{pending ? "Please wait…" : label}</button>
    {action === "login" && <div className="notice" style={{marginTop:"0.75rem",fontSize:"0.86rem",display:"flex",justifyContent:"space-between",alignItems:"center",gap:"0.6rem",flexWrap:"wrap"}}>
      <span><strong>Evaluator Demo:</strong> <code>evaluator</code> / <code>VyapaarDemo@2026</code></span>
      <button type="button" className="secondary-button" style={{padding:"0.3rem 0.7rem",fontSize:"0.8rem"}} onClick={()=>{
        if(userRef.current)userRef.current.value="evaluator";
        if(passRef.current)passRef.current.value="VyapaarDemo@2026";
      }}>Fill demo</button>
    </div>}
    {auth && <div className="auth-links">
      {action === "login" && <Link href="/forgot-password">Forgot password?</Link>}
      <Link href={action === "login" ? "/register" : "/login"}>{action === "login" ? "Create an account":"Already registered? Sign in"}</Link>
    </div>}</form>;
}
