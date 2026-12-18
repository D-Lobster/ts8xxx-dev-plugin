const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict');
const {scan}=require('./audit-wdt.cjs');
const root=fs.mkdtempSync(path.join(os.tmpdir(),'ts8xxx-wdt-'));
function put(file,content){const p=path.join(root,file);fs.mkdirSync(path.dirname(p),{recursive:true});fs.writeFileSync(p,content);}
try{
  put('APP/main.c','void WDT_Init(void) {}\\nvoid WDT_Feed(void) {}\\nvoid app_loop(void) { WDT_Feed(); }\\n');
  put('debug.uvprojx','<Project><Define>WDT_ENABLE=1</Define></Project>');
  put('test.uvprojx','<Project><Define>WDT_ENABLE=1</Define></Project>');
  put('factory.uvprojx','<Project><Define>WDT_ENABLE=1</Define></Project>');
  put('customer-validation.uvprojx','<Project><Define>WDT_ENABLE=1</Define></Project>');
  put('production.uvprojx','<Project><Define>WDT_ENABLE=1</Define></Project>');
  assert.equal(scan(root).verdict,'FAIL','missing policy must fail closed');
  put('WDT_POLICY.json',JSON.stringify({
    schema_version:1,wdt_enabled:true,feed_health_gated:true,isr_unconditional_feed:false,
    sleep_flash_ota_reviewed:true,reset_cause_reviewed:true,
    api_mapping:[{kind:'init',symbol:'WDT_Init'},{kind:'feed',symbol:'WDT_Feed'}],
    build_profiles:['debug','test','factory','customer-validation','production'].map(name=>({name,wdt_enabled:true,config_file:name+'.uvprojx'})),
    evidence:Object.fromEntries(['normal_run','fault_injection_reset','build_profiles_review'].map(key=>[key,{passed:true,artifact:'reports/'+key+'.log'}]))
  }));
  for(const key of ['normal_run','fault_injection_reset','build_profiles_review'])put('reports/'+key+'.log','verified');
  assert.equal(scan(root).verdict,'PASS','complete policy and evidence should pass');
  put('test.uvprojx','<Project><Define>WDT_ENABLE=0</Define></Project>');
  assert.equal(scan(root).verdict,'FAIL','disabled test profile must fail');
  console.log('PASS: missing-policy, complete-evidence and disabled-build fixtures');
}finally{fs.rmSync(root,{recursive:true,force:true});}
