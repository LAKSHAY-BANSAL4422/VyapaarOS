export type OfflineExpense={id:string;business:number;username:string;amount:string;memo:string;date:string;settlement:string;status:"Pending"|"Synchronising"|"Synchronised"|"Failed"|"Conflict";detail:string};
function database():Promise<IDBDatabase>{
  return new Promise((resolve,reject)=>{const open=indexedDB.open("vyapaaros-expenses",1);
    open.onupgradeneeded=()=>open.result.createObjectStore("expenses",{keyPath:"id"});
    open.onsuccess=()=>resolve(open.result);open.onerror=()=>reject(open.error);});
}
export async function localExpenses():Promise<OfflineExpense[]>{
  const db=await database();
  try{return await new Promise((resolve,reject)=>{const req=db.transaction("expenses").objectStore("expenses").getAll();
    req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);});}finally{db.close();}
}
export async function writeExpense(item:OfflineExpense|string) {
  const db=await database();
  try{await new Promise<void>((resolve,reject)=>{const tx=db.transaction("expenses","readwrite");
    const store=tx.objectStore("expenses");if(typeof item==="string")store.delete(item);else store.put(item);
    tx.oncomplete=()=>resolve();tx.onabort=()=>reject(tx.error);tx.onerror=()=>reject(tx.error);});}finally{db.close();}
}
