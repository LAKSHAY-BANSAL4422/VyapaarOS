import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";
import SetupForm, { type Profile } from "./setup-form";

export default async function Page({searchParams}:{searchParams:Promise<{business?:string}>}) {
  const {business} = await searchParams;
  let profile:Profile = {};
  if (business !== undefined) {
    if (!/^\d+$/.test(business)) notFound();
    const response = await fetch("http://api:8000/api/onboarding/"+business+"/", {
      cache:"no-store", headers:{cookie:(await cookies()).toString()}
    });
    if (response.status === 403) redirect("/login");
    if (response.status === 404) notFound();
    if (!response.ok) throw new Error("Unable to load business setup.");
    profile = await response.json();
  }
  return <><h1>{business ? "Business setup":"Add a business"}</h1>
    <article className="profile-card"><SetupForm key={business ?? "new"} profile={profile}/></article></>;
}
