export async function bookRequest(root:string,path:string,data?:Record<string,unknown>,method="POST") {
  let csrf="";
  if(data) {
    const session=await fetch("/api/session/",{cache:"no-store"});
    if(!session.ok)throw new Error("Could not open your session. Please sign in again.");
    csrf=(await session.json()).csrf;
  }
  const response=await fetch(root+path,{cache:"no-store",method:data?method:"GET",headers:{"Content-Type":"application/json","X-CSRFToken":csrf},
    body:data?JSON.stringify(data):undefined});
  const body=await response.json().catch(()=>null);
  if(!response.ok)throw new Error(body&&typeof body==="object"?Object.values(body).flat().join(" "):"Request failed.");
  return body;
}
