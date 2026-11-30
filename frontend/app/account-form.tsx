"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";

type Action = "email" | "verify" | "forgot" | "reset";
const labels = {email:"Send verification email", verify:"Verify email", forgot:"Request reset link", reset:"Save new password"};
const messages = {
  email:"Verification requested. Open the email and confirm your address.",
  verify:"Email verified. You can now use this address for password recovery.",
  forgot:"If this username has a verified email address, a reset link has been sent.",
  reset:"Password updated. Sign in with your new password."
};

export default function AccountForm({action}:{action:Action}) {
  const [token,setToken] = useState("");
  const [ready,setReady] = useState(false);
  const [busy,setBusy] = useState(false);
  const [done,setDone] = useState(false);
  const [error,setError] = useState("");
  const needsLink = action === "verify" || action === "reset";
  useEffect(() => {
    setToken(new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "");
    setReady(true);
  }, []);
  async function submit(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true);
    setError("");
    try {
      const session = await fetch("/api/session/", {cache:"no-store"});
      if (!session.ok) throw new Error("Could not open a session. Try again.");
      const {csrf} = await session.json();
      const response = await fetch("/api/account/"+action+"/", {method:"POST",
        headers:{"Content-Type":"application/json","X-CSRFToken":csrf},body:JSON.stringify({...fields,token})});
      if (!response.ok) {
        const detail = await response.json().catch(()=>null);
        throw new Error((Array.isArray(detail) ? detail.join(" ") : detail?.detail) || "Request failed. Please try again.");
      }
      if (needsLink) history.replaceState(null,"",window.location.pathname);
      setDone(true);
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Request failed.");
    } finally {setBusy(false);}
  }
  if (done) return <><p role="status">{messages[action]}</p>
    <Link href={action==="reset" || action==="forgot" ? "/login":"/workspace"}>{action==="reset" || action==="forgot" ? "Sign in":"Open workspace"}</Link></>;
  if (ready && needsLink && !token) return <p role="alert">Open the complete link from your email.</p>;
  return <form method="post" onSubmit={submit}>
    <fieldset className="grid gap-4" disabled={!ready || busy}>
    {action==="email" && <><label>Recovery email<input type="email" autoComplete="email" name="email" maxLength={254} required/></label>
      <label>Current password<input type="password" autoComplete="current-password" name="password" required/></label></>}
    {action==="forgot" && <label>Username<input name="username" autoComplete="username" maxLength={150} required/></label>}
    {action==="reset" && <><label>New password<input type="password" name="password" autoComplete="new-password" required/></label>
      <label>Confirm new password<input type="password" name="confirm" autoComplete="new-password" required/></label></>}
    </fieldset>
    {error && <p role="alert">{error}</p>}
    <button className="button" disabled={!ready || busy}>{busy ? "Please wait…" : labels[action]}</button>
  </form>;
}
