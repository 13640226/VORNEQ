// Exercise the real private-file panel functions with a minimal DOM fixture.
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
const src=fs.readFileSync(path.resolve(__dirname,"../../../../assets/js/phase-c-chat.js"),"utf8");
const first=src.indexOf('      const filesPanel = root.querySelector("[data-vq-attachments]");');
const last=src.indexOf("      function setUrl(id)",first);
assert(first>=0&&last>first);
function element(){return {children:[],dataset:{},hidden:false,disabled:false,textContent:"",value:"",
  append(...nodes){this.children.push(...nodes)},replaceChildren(){this.children=[]},
  addEventListener(event,fn){this[event]=fn;}};}
const panel=element(),input=element(),upload=element(),status=element(),list=element(),preview=element();
panel.dataset={inspect:"Inspect",remove:"Remove",empty:"Empty",error:"Error",working:"Working"};
panel.querySelector=(key)=>({"[data-vq-file-input]":input,"[data-vq-file-upload]":upload,
  "[data-vq-file-status]":status,"[data-vq-file-list]":list,"[data-vq-file-preview]":preview})[key];
const id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",fileid="bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";
const conv={id,archived:false};
let resolveLate;
let requests=[];
const context={root:{querySelector(){return panel}},document:{createElement(){return element()}},
  uuidPattern:/^[0-9a-f-]{36}$/,detailUrl:(v)=>"/conversations/"+v+"/",
  current:conv,token:{value:"fixture"},fetch:async(url,options)=>{requests.push([url,options.method]);return {ok:true}},
  api:async(method,url)=>{
    requests.push([url,method]);
    if(url.endsWith(fileid+"/")) return {ok:true,data:{sections:[{locator:"page:1",text:"<img src=x onerror=alert(1)>"}]}};
    if(context.late) return new Promise(resolve=>{resolveLate=resolve});
    return {ok:true,data:{attachments:[{id:fileid,filename:"<script>file</script>.pdf"}]}};
  }};
vm.createContext(context);
vm.runInContext(src.slice(first,last),context);
(async()=>{
  await context.refreshFiles(conv);
  assert.equal(panel.hidden,false);
  assert.equal(list.children[0].children[0].textContent,"<script>file</script>.pdf");
  await list.children[0].children[1].click();
  assert.equal(preview.hidden,false);
  assert.equal(preview.textContent,"page:1\n<img src=x onerror=alert(1)>");
  await context.refreshFiles({...conv,archived:true});
  assert.equal(input.disabled,true);assert.equal(upload.disabled,true);
  context.late=true;
  const late=context.refreshFiles(conv);
  await context.refreshFiles(null);
  resolveLate({ok:true,data:{attachments:[{id:fileid,filename:"old private file"}]}});
  await late;
  assert.equal(panel.hidden,true);assert.equal(list.children.length,0);assert.equal(preview.textContent,"");
  console.log("PRIVATE_FILE_PANEL_TEXT_AND_STALE_RESPONSE_PASS");
})().catch(err=>{console.error(err);process.exitCode=1;});
