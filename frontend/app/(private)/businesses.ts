import {cookies} from "next/headers";
import {redirect} from "next/navigation";
import { API_INTERNAL_URL } from "../api-url";

export type Business = {id:number;name:string;category:string;state:string;language:string;owned:boolean;role:string};
export async function getBusinesses():Promise<Business[]> {
  const response=await fetch(`${API_INTERNAL_URL}/api/businesses/`,{cache:"no-store",headers:{cookie:(await cookies()).toString()}});
  if(response.status===403) redirect("/login");
  if(!response.ok) throw new Error("Could not load businesses");
  return response.json();
}
export function canSeeFinance(role:string) {return ["owner","manager","accountant"].includes(role);}
