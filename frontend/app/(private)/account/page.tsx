import { cookies } from "next/headers";
import AccountForm from "../../account-form";
import { API_INTERNAL_URL } from "../../api-url";

export default async function Page() {
  const response = await fetch(`${API_INTERNAL_URL}/api/session/`, {cache:"no-store",headers:{cookie:(await cookies()).toString()}});
  if (!response.ok) throw new Error("Unable to load account settings.");
  const {recovery_email} = await response.json();
  return <><h1>Account settings</h1><article className="profile-card"><h2>Recovery email</h2>
    <p className="mb-4">{recovery_email ? "Verified address: "+recovery_email : "Verify an email address to enable password recovery."}</p>
    <AccountForm action="email"/></article></>;
}
