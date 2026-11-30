import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import WorkspaceNav from "./workspace-nav";
import {getBusinesses} from "./businesses";
import type {ReactNode} from "react";
import { API_INTERNAL_URL } from "../api-url";

export const metadata = {robots:{index:false,follow:false}};
export default async function PrivateLayout({children}:{children:ReactNode}) {
  const jar=await cookies();
  const [session,records]=await Promise.all([
    fetch(`${API_INTERNAL_URL}/api/session/`,{cache:"no-store",headers:{cookie:jar.toString()}}),getBusinesses()
  ]);
  if(!session.ok) throw new Error("Session unavailable");
  const {username}=await session.json();
  if(!username) redirect("/login");
  return <div className="workspace"><WorkspaceNav username={username} records={records}/>
    <section className="workspace-content">{children}</section></div>;
}
