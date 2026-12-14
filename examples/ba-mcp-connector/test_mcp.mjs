import assert from 'node:assert/strict';
import test from 'node:test';
import {Client} from '@modelcontextprotocol/sdk/client/index.js';
import {StdioClientTransport} from '@modelcontextprotocol/sdk/client/stdio.js';
import {readFile,readdir,stat} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
const ROOT=fileURLToPath(new URL('.',import.meta.url));
const origin=JSON.parse(await readFile(join(ROOT,'upstream.json'),'utf8'));
const digest=data=>createHash('sha256').update(data).digest('hex');
async function snapshot(base,prefix=''){
  const output={};
  for(const entry of await readdir(base,{withFileTypes:true})){
    const name=prefix+entry.name;
    const path=join(base,entry.name);
    if(entry.isDirectory()) Object.assign(output,await snapshot(path,name+'/'));
    else output[name]={sha256:digest(await readFile(path)),mtime:(await stat(path)).mtimeMs};
  }
  return output;
}
async function connect(fn){
  const transport=new StdioClientTransport({command:process.execPath,args:[join(ROOT,'server.mjs')],cwd:ROOT,stderr:'pipe'});
  const client=new Client({name:'ba-lab-verification',version:'0.2.0'},{capabilities:{}});
  try { await client.connect(transport,{timeout:5000}); return await fn(client); }
  finally {await client.close();}
}
async function invoke(client,args,tool='read_case'){
  return client.callTool({name:tool,arguments:args},undefined,{timeout:5000});
}
test('official initialize + tools/list + calls + clean subprocess restart + fixture immutability',{timeout:25000},async()=>{
  const base=join(ROOT,'fixtures');
  const before=await snapshot(base);
  assert.deepEqual(Object.fromEntries(Object.entries(before).map(([k,v])=>[k,v.sha256])),origin.fixtures);
  let first;
  await connect(async client=>{
    assert.equal(client.getServerVersion().name,'ba-lab-synthetic-review');
    assert.equal(client.getServerVersion().version,'0.2.0-candidate.1');
    assert.ok(client.getServerCapabilities().tools);
    const {tools}=await client.listTools();
    assert.equal(tools.length,1);
    assert.deepEqual(tools[0].inputSchema.properties.case_id.enum,['TEST-01','TEST-02']);
    assert.equal(tools[0].inputSchema.additionalProperties,false);
    assert.equal(tools[0].annotations.readOnlyHint,true);
    const good=await invoke(client,{case_id:'TEST-01'});
    assert.notEqual(good.isError,true);
    first=good.structuredContent;
    assert.deepEqual(JSON.parse(good.content[0].text),first);
    assert.equal(first.registry.version,'synthetic-registry-v1');
    assert.equal(first.registry.sha256,origin.fixtures['registry.json']);
    assert.equal(first.documents[0].sha256,origin.fixtures['TEST-01/NAME.txt']);
    assert.equal(first.upstream.archive_sha256,origin.archive_sha256);
    assert.deepEqual(first.missing,['PROOF']);
    const complete=await invoke(client,{case_id:'TEST-02'});
    assert.deepEqual(complete.structuredContent.missing,[]);
    const refused=await Promise.all([
      invoke(client,{case_id:'TEST-99'}),invoke(client,{case_id:'../registry.json'}),
      invoke(client,{case_id:'TEST-01',path:'any.txt'}),invoke(client,{case_id:'TEST-01\nunexpected'}),
      invoke(client,{case_id:'TEST-01',literal:'unapproved text'}),invoke(client,{case_id:'TEST-01',url:'https://example.invalid/'}),
      invoke(client,{case_id:'TEST-01',sql:'select 1'}),invoke(client,{case_id:'TEST-01'},'write_case')
    ]);
    for(const result of refused){
      assert.equal(result.isError,true);
      assert.equal(result.structuredContent,undefined);
      assert.match(result.content[0].text,/DENIED_INPUT|UNKNOWN_TOOL/);
    }
  });
  await connect(async client=>{const second=await invoke(client,{case_id:'TEST-01'}); assert.deepEqual(second.structuredContent,first);});
  assert.deepEqual(await snapshot(base),before);
});
