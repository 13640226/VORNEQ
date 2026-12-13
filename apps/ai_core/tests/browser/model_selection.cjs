// Test the real picker functions with an isolated DOM-like fixture; no browser traffic.
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
const src=fs.readFileSync(path.resolve(__dirname,"../../../../assets/js/phase-c-chat.js"),"utf8");
const first=src.indexOf("    function paintModel()");
const last=src.indexOf('    if (modelSelect) modelSelect.addEventListener("change", paintModel);',first);
assert(first>=0&&last>first);
const option=(value,disabled=false)=>({value,disabled,dataset:{capabilities:"Text"}});
const options=[option(""),option("gpt-5-mini"),option("claude-sonnet-5-5",true)];
const select={value:"",options,disabled:false,dataset:{stored:"Saved",changed:"Model unavailable"},
  get selectedOptions(){return this.options.filter(x=>x.value===this.value);},
  querySelectorAll(){return this.options.filter(x=>x.dataset.vqStoredModel);},
  appendChild(x){this.options.push(x);}};
const capabilities={textContent:""};
const ctx={modelSelect:select,modelCapabilities:capabilities,historyOnly:false,busy:false,
  modelLocked:false,modelStale:false,modelLoading:false,
  document:{createElement(tag){assert.equal(tag,"option");return {dataset:{},remove(){options.splice(options.indexOf(this),1);}};}},
  update(){ctx.paintModel();}};
vm.createContext(ctx);
vm.runInContext(src.slice(first,last),ctx);
ctx.setModelForConversation(null);
assert.equal(select.disabled,false);assert.equal(select.value,"");
ctx.setModelForConversation({selected_model:"gpt-5-mini"});
assert.equal(select.disabled,true);assert.equal(select.value,"gpt-5-mini");assert.equal(ctx.modelStale,false);
ctx.setModelForConversation({selected_model:"obsolete-model"});
assert.equal(select.disabled,true);assert.equal(select.value,"obsolete-model");assert.equal(ctx.modelStale,true);
assert.equal(capabilities.textContent,"Model unavailable");
assert.equal(options.find(x=>x.value==="obsolete-model").textContent,"Saved · obsolete-model");
ctx.setModelForConversation(null);
assert.equal(options.length,3);assert.equal(ctx.modelStale,false);assert.equal(select.value,"");
ctx.modelLoading=true;ctx.paintModel();assert.equal(select.disabled,true);
ctx.modelLoading=false;ctx.historyOnly=true;ctx.paintModel();assert.equal(select.disabled,true);
console.log("MODEL_SELECTION_HISTORY_DRIFT_PASS");
