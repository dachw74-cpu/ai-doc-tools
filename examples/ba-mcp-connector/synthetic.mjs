import {createHash} from 'node:crypto';
import {lstat,realpath,readFile} from 'node:fs/promises';
import {join,resolve,relative} from 'node:path';
import {fileURLToPath} from 'node:url';
const ROOT=fileURLToPath(new URL('.',import.meta.url));
const FIXTURES=resolve(ROOT,'fixtures');
const rawOrigin=JSON.parse(await readFile(join(ROOT,'upstream.json'),'utf8'));
export const VERSION='0.2.0-candidate.1';
export const CASES=Object.freeze(['TEST-01','TEST-02']);
export const sha=data=>createHash('sha256').update(data).digest('hex');
const DOCUMENTS=Object.freeze(['NAME','PROOF']);
const allowedPaths=new Set(['registry.json','TEST-01/NAME.txt','TEST-02/NAME.txt','TEST-02/PROOF.txt']);
if(Object.keys(rawOrigin.fixtures).length!==allowedPaths.size || [...allowedPaths].some(name=>!rawOrigin.fixtures[name])) {
  throw new Error('Bad upstream fixture manifest');
}
async function trustedFile(name){
  if(!allowedPaths.has(name)) throw new Error('Not a fixture');
  const rootStat=await lstat(FIXTURES);
  if(!rootStat.isDirectory() || rootStat.isSymbolicLink()) throw new Error('Invalid fixture root');
  const rootReal=await realpath(FIXTURES);
  const parts=name.split('/');
  const path=join(rootReal,...parts);
  let current=rootReal;
  for(const part of parts){
    current=join(current,part);
    const stat=await lstat(current);
    if(stat.isSymbolicLink()) throw new Error('Invalid fixture link');
  }
  const real=await realpath(path);
  if(relative(rootReal,real)!==join(...parts)) throw new Error('Unexpected fixture path');
  const stat=await lstat(real);
  if(!stat.isFile() || stat.size>65536) throw new Error('Invalid fixture');
  const bytes=await readFile(real);
  if(sha(bytes)!==rawOrigin.fixtures[name]) throw new Error('Unexpected fixture hash');
  return bytes;
}
export async function readCase(case_id){
  if(!CASES.includes(case_id)) throw new Error('Denied');
  const registry=await trustedFile('registry.json');
  const reg=JSON.parse(registry.toString('utf8'));
  const required=reg.cases?.[case_id]?.required;
  if(typeof reg.revision!=='string' || !Array.isArray(required) || required.length===0 || new Set(required).size!==required.length || !required.every(doc=>DOCUMENTS.includes(doc))){
    throw new Error('Invalid registry');
  }
  const documents=[];
  for(const kind of [...required].sort()){
    const source=case_id+'/'+kind+'.txt';
    if(allowedPaths.has(source)){
      const bytes=await trustedFile(source);
      documents.push({kind,exists:true,source,sha256:sha(bytes)});
    } else {
      try {
        await lstat(join(FIXTURES,case_id,kind+'.txt'));
      } catch(error) {
        if(error.code==='ENOENT'){
          documents.push({kind,exists:false,source,sha256:null});
          continue;
        }
        throw error;
      }
      throw new Error('Unexpected fixture');
    }
  }
  return {
    case_id,
    schema:'ba-lab.case-source.v1',
    connector_version:VERSION,
    upstream:{version:rawOrigin.version,archive_sha256:rawOrigin.archive_sha256},
    registry:{source:'registry.json',version:reg.revision,sha256:sha(registry)},
    documents,
    missing:documents.filter(doc=>!doc.exists).map(doc=>doc.kind)
  };
}
