#!/usr/bin/env node
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const SKIP_DIRS = new Set(['.git','.svn','node_modules','build','dist','out','output','objects','obj','third_party','third-party','vendor','sdk','libraries','lib','__pycache__']);
const SOURCE_EXT = new Set(['.c','.h','.cc','.cpp','.hpp','.s','.asm']);
const CONFIG_EXT = new Set(['.uvprojx','.uvoptx','.cproject','.mk','.cmake','.ini','.json','.yml','.yaml']);
function walk(root) {
  const files=[];
  function visit(dir) {
    for(const entry of fs.readdirSync(dir,{withFileTypes:true})) {
      if(entry.isSymbolicLink()) continue;
      const full=path.join(dir,entry.name);
      if(entry.isDirectory()) { if(!SKIP_DIRS.has(entry.name.toLowerCase())) visit(full); }
      else { const ext=path.extname(entry.name).toLowerCase(); if(SOURCE_EXT.has(ext)||CONFIG_EXT.has(ext)) files.push(full); }
    }
  }
  visit(root); return files;
}
function scan(projectRoot) {
  const root=path.resolve(projectRoot);
  if(!fs.existsSync(root)||!fs.statSync(root).isDirectory()) throw new Error('PROJECT_ROOT must be an existing directory');
  const policyPath=path.join(root,'WDT_POLICY.json');
  const files=walk(root);
  const sourceFiles=files.filter(f=>SOURCE_EXT.has(path.extname(f).toLowerCase()));
  const configFiles=files.filter(f=>CONFIG_EXT.has(path.extname(f).toLowerCase()));
  const contents=new Map(files.map(f=>[f,fs.readFileSync(f,'utf8')]));
  const rel=f=>path.relative(root,f).replace(/\\/g,'/');
  const findings=[];
  const add=(severity,code,detail,file=null)=>findings.push({severity,code,detail,file:file?rel(file):null});
  const allSource=sourceFiles.map(f=>contents.get(f)).join('\n');
  const allConfig=configFiles.map(f=>contents.get(f)).join('\n');
  const sourceText=allSource.replace(/\/\*[\s\S]*?\*\/|\/\/[^\r\n]*|"(?:\\[\s\S]|[^"\\])*"|'(?:\\[\s\S]|[^'\\])*'/g,' ');
  const disabledPatterns=[
    /\b(?:DISABLE_WDT|WDT_DISABLE|NO_WDT|WATCHDOG_DISABLE)\b/gi,
    /^\s*#\s*define\s+(?:WDT_ENABLE|WATCHDOG_ENABLE|CONFIG_WDT|USE_WDT)\s+0\b/gim,
    /\b(?:WDT_ENABLE|WATCHDOG_ENABLE|CONFIG_WDT|USE_WDT)\s*[:=]\s*0\b/gi,
    /<Define>[^<]*(?:DISABLE_WDT|WDT_DISABLE|NO_WDT)[^<]*<\/Define>/gi
  ];
  for(const pattern of disabledPatterns) for(const match of (allSource+'\n'+allConfig).matchAll(pattern))
    add('BLOCKER','WDT_DISABLED_CONFIGURATION','Possible WDT disable/zero configuration: '+match[0].trim());
  const wdtMentions=[...sourceText.matchAll(/\b(?:WDT|WWDG|IWDG|WATCHDOG)\w*\b/gi)];
  const callNames=[...sourceText.matchAll(/\b([A-Za-z_]\w*)\s*\(/g)].map(m=>m[1]);
  const initCandidates=callNames.filter(name=>/(wdt|watchdog|wwdg|iwdg)/i.test(name)&&/(init|enable|start|config|setup)/i.test(name));
  const feedCandidates=callNames.filter(name=>/(wdt|watchdog|wwdg|iwdg)/i.test(name)&&/(feed|reload|kick|refresh|clear)/i.test(name));
  if(!wdtMentions.length) add('BLOCKER','NO_WDT_SOURCE_REFERENCE','No WDT/watchdog reference found in scanned application source.');
  if(!initCandidates.length) add('REVIEW_REQUIRED','NO_WDT_INIT_CANDIDATE','No conventional WDT initialization API candidate found; register-level implementations require explicit policy mapping.');
  if(!feedCandidates.length) add('REVIEW_REQUIRED','NO_WDT_FEED_CANDIDATE','No conventional WDT feed/reload API candidate found; register-level implementations require explicit policy mapping.');
  let policy=null;
  if(!fs.existsSync(policyPath)) add('BLOCKER','WDT_POLICY_MISSING','Create WDT_POLICY.json from WDT_POLICY.template.json and document every build profile and verification evidence.');
  else { try { policy=JSON.parse(fs.readFileSync(policyPath,'utf8')); } catch(error) { add('BLOCKER','WDT_POLICY_INVALID_JSON',error.message); } }
  if(policy) {
    if(policy.schema_version!==1) add('BLOCKER','WDT_POLICY_SCHEMA','schema_version must be 1.');
    if(policy.wdt_enabled!==true) add('BLOCKER','WDT_NOT_DECLARED_ENABLED','wdt_enabled must be true.');
    if(policy.feed_health_gated!==true) add('BLOCKER','WDT_FEED_NOT_HEALTH_GATED','feed_health_gated must be true after code review.');
    if(policy.isr_unconditional_feed!==false) add('BLOCKER','WDT_ISR_FEED_RISK','isr_unconditional_feed must be explicitly false.');
    if(policy.sleep_flash_ota_reviewed!==true) add('BLOCKER','WDT_LONG_OPERATION_REVIEW_MISSING','Sleep/Flash/OTA WDT coordination must be reviewed.');
    if(policy.reset_cause_reviewed!==true) add('REVIEW_REQUIRED','WDT_RESET_CAUSE_REVIEW_MISSING','WDT reset-cause capture must be reviewed.');
    if(!Array.isArray(policy.build_profiles)||!policy.build_profiles.length) add('BLOCKER','WDT_BUILD_PROFILES_MISSING','List every debug/test/factory/customer/production build profile.');
    else for(const profile of policy.build_profiles) {
      if(!profile||!profile.name||profile.wdt_enabled!==true) { add('BLOCKER','WDT_BUILD_PROFILE_DISABLED','Every build profile must explicitly declare wdt_enabled: true.'); continue; }
      if(!profile.config_file||!fs.existsSync(path.resolve(root,profile.config_file))) add('BLOCKER','WDT_BUILD_CONFIG_EVIDENCE_MISSING','Missing build configuration evidence for profile: '+profile.name);
    }
    const profileNames=Array.isArray(policy.build_profiles)?policy.build_profiles.map(profile=>(profile&&profile.name||'').toLowerCase()):[];
    for(const required of ['debug','test','factory','customer','production']) {
      if(!profileNames.some(name=>name.includes(required))) add('BLOCKER','WDT_REQUIRED_PROFILE_MISSING','Missing mandatory build profile category: '+required);
    }
    for(const item of (policy.api_mapping||[])) {
      if(!item||!item.symbol||!item.kind) { add('BLOCKER','WDT_API_MAPPING_INVALID','Each api_mapping item requires symbol and kind.'); continue; }
      if(!sourceText.includes(item.symbol)) add('BLOCKER','WDT_API_SYMBOL_NOT_FOUND','Mapped WDT API symbol not found in scanned source: '+item.symbol);
    }
    const evidence=policy.evidence||{};
    for(const key of ['normal_run','fault_injection_reset','build_profiles_review']) {
      const item=evidence[key];
      if(!item||item.passed!==true||!item.artifact||!fs.existsSync(path.resolve(root,item.artifact)))
        add('REVIEW_REQUIRED','WDT_EVIDENCE_MISSING','Missing passing evidence artifact for: '+key);
    }
  }
  const blockers=findings.filter(x=>x.severity==='BLOCKER').length;
  const review=findings.filter(x=>x.severity==='REVIEW_REQUIRED').length;
  const verdict=blockers?'FAIL':review?'BLOCKED':'PASS';
  return {schema_version:1,rule:'R30',verdict,scope:'Application source and build configuration candidates; static analysis does not prove hardware watchdog behavior.',project_root:root,scanned_source_files:sourceFiles.map(rel),scanned_config_files:configFiles.map(rel),candidates:{wdt_references:wdtMentions.length,init_api_candidates:initCandidates.length,feed_api_candidates:feedCandidates.length},build_profiles:policy&&Array.isArray(policy.build_profiles)?policy.build_profiles:[],findings,limitations:['This is a fail-closed evidence gate, not a C/C++ semantic parser.','Register-level WDT implementations and vendor-specific APIs must be mapped explicitly in WDT_POLICY.json.','PASS requires human-reviewed policy and existing evidence artifacts; it does not independently execute hardware fault injection.']};
}
if(require.main===module) {
  try {
    const project=process.argv[2],output=process.argv[3];
    if(!project||!output) throw new Error('Usage: node audit-wdt.cjs PROJECT_ROOT OUTPUT_JSON');
    const result=scan(project),out=path.resolve(output);
    fs.mkdirSync(path.dirname(out),{recursive:true});
    fs.writeFileSync(out,JSON.stringify(result,null,2)+'\n');
    console.log('R30 WDT audit: '+result.verdict+' ('+result.findings.length+' findings)');
    console.log(out);
    if(result.verdict!=='PASS') process.exitCode=2;
  } catch(error) { console.error(error.message); process.exitCode=1; }
}
module.exports={scan};
