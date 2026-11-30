import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";
import Books from "./books";
import { API_INTERNAL_URL } from "../../../api-url";

export default async function Page({params,searchParams}:{params:Promise<{id:string}>;searchParams:Promise<{view?:string}>}) {
  const {id} = await params;
  if (!/^\d+$/.test(id)) notFound();
  const response = await fetch(`${API_INTERNAL_URL}/api/books/${id}/`, {cache:"no-store",headers:{cookie:(await cookies()).toString()}});
  if(response.status===403) redirect("/login");
  if(response.status===404) notFound();
  if(!response.ok) throw new Error("Unable to open business books");
  const {view}=await searchParams;
  return <Books key={id+":"+view} initial={await response.json()} initialTab={view}/>;
}
