import {Server} from '@modelcontextprotocol/sdk/server/index.js';
import {StdioServerTransport} from '@modelcontextprotocol/sdk/server/stdio.js';
import {CallToolRequestSchema,ListToolsRequestSchema} from '@modelcontextprotocol/sdk/types.js';
import {readCase,CASES,VERSION} from './synthetic.mjs';

const server = new Server({name:'ba-lab-synthetic-review',version:VERSION},{capabilities:{tools:{listChanged:false}}});
const TOOL = {
  name:'read_case',
  title:'Проверить синтетическую заявку',
  description:'Возвращает только сводку по одному разрешённому учебному ID, наличие документов и хеши источников. Не принимает пути и не раскрывает содержимое файлов.',
  inputSchema:{type:'object',properties:{case_id:{type:'string',enum:[...CASES]}},required:['case_id'],additionalProperties:false},
  annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:false}
};
const refusal = (code) => ({isError:true,content:[{type:'text',text:JSON.stringify({error:code})}]});
server.setRequestHandler(ListToolsRequestSchema,async()=>({tools:[TOOL]}));
server.setRequestHandler(CallToolRequestSchema,async({params})=>{
  if(params.name!==TOOL.name) return refusal('UNKNOWN_TOOL');
  const args=params.arguments;
  if(!args || Array.isArray(args) || Object.keys(args).length!==1 || !Object.hasOwn(args,'case_id') || !CASES.includes(args.case_id)){
    return refusal('DENIED_INPUT');
  }
  try {
    const data=await readCase(args.case_id);
    return {content:[{type:'text',text:JSON.stringify(data)}],structuredContent:data};
  } catch {
    return refusal('FIXTURE_INTEGRITY_FAILURE');
  }
});
await server.connect(new StdioServerTransport());
