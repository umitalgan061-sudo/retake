import {readScan} from "./depth-scan.js";
self.onmessage=async({data})=>{
  try{const scan=await readScan(data.file,data.name);self.postMessage({ok:true,scan});}
  catch(e){self.postMessage({ok:false,error:String(e?.message||"Tarama okunamadı.")});}
};
