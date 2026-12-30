/* Optional Node smoke test. Exercise the offline replay's actual rendering loop. */
const fs = require("node:fs"), path=require("node:path"), vm=require("node:vm");
const html=fs.readFileSync(path.join(__dirname,"../evidence-step11/demo.html"),"utf8");
const script=html.split("<script>")[1].split("</script>")[0];
const map=new Map();
const canvas=new Proxy({}, {get:()=>()=>{}});
const document={getElementById(id){
 if(!map.has(id))map.set(id,{value:"",textContent:"",innerHTML:"",insertAdjacentHTML(){},getContext:()=>canvas});
 return map.get(id)},querySelectorAll:()=>[]};
const ctx=vm.createContext({document,setInterval,clearInterval});
vm.runInContext(script,ctx);
vm.runInContext("for(let n=1;n<=240;n++)show(n)",ctx);
for(const [id,text] of [["aN0","Đã ra EXIT"],["aN4","Cạn pin"],["aN2","2.39%"],["time","240"]]){
 if(!map.get(id).textContent.includes(text))throw Error(id)
}
vm.runInContext("show(172)",ctx);
if(!map.get("dN2").innerHTML.includes("17 / 17"))throw Error("N2");
console.log("PASS: 240 synchronized states, three final robot states, N2 receipt at t=171. DOM and canvas simulated.");