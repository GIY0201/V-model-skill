// SPDX-License-Identifier: MPL-2.0
export type Mode='sequence'|'activity'|'state'|'steps'
export type Entry={text:string;refs:string[];component:boolean;level:string}
export type Step={src:string;dst:string;event:string;kind:'send'|'reply'|'missing'|'unsent'|'local';via:string;line:number;tests:string[];change:string[];decision:string[]}
export type Scenario={name:string;steps:Step[];modes:Mode[]}
export type Feature={name:string;cases:Scenario[]}
type Issue={key:string;text:string;release:string;blocks:{id:string;phase:string}[];owner:string;due:string;resolution:string;resolved:string}
type Verdict={status:string;need:string;target:string;env:string;basis:string;source:string;blocks:string[];effective:boolean;display:string;recorded:string;reasons:string[];observed:Record<string,string>}
export type Signal={src:string;dst:string;via:string;label:string;unknown?:boolean;failure?:string}
export type Project={project:string;rev:string;target:string;env:string;items:Record<string,Entry>;
  groups:Record<string,{name:string;children:string[]}>;links:Signal[];features:Feature[]
  conditions:Issue[];diagnostics:string[];risks:string[];acceptance:string
  context:{verified:boolean;example:boolean;live:{checkedAt?:string;status?:string;covered?:number;pending?:number;busy?:boolean}}
  counts:Record<string,Record<string,string[]>>;completion:{complete:boolean;reasons:string[]}
  work:Record<string,{requires:string[];tests:string[];owner:string;due:string;reasons:string[];status:string;outputs:Record<string,string>}>
  next:{id:string;action:string;tests:string[];reason:string}[]
  candidates:Record<string,{direct:string[];indirect:string[];paths:Record<string,string[]>;affected:string[];context:string[]}>;errors:string[];verdicts:Record<string,Verdict>;readAt:string;live?:boolean;digest:string}
export const p:Project=JSON.parse(document.getElementById('project-record')!.textContent!)
export const keys=(kind:string)=>Object.keys(p.items).filter(k=>k.startsWith(kind+'-'))
export const desc=(id:string)=>id==='root'?p.project:id.startsWith('@')?id.slice(1):p.items[id]?.text||p.groups[id]?.name||id
export const short=(txt:string,n:number)=>Array.from(txt).length>n?Array.from(txt).slice(0,n-1).join('')+'…':txt
export const label=(key:string)=>desc(key).split(/\s+·\s+/)[0]
export const parts=keys('D').filter(k=>p.items[k].component||keys('I').some(i=>p.items[i].refs.includes(k))||
  Object.values(p.groups).some(g=>g.children.includes(k))||p.features.some(f=>f.cases.some(c=>c.steps.some(s=>s.src===k||s.dst===k))))
export const modes={sequence:'시퀀스',state:'상태',activity:'활동',steps:'단계 설명'}
export const actorNames=(s:Scenario)=>[...new Set(s.steps.flatMap(q=>[q.src,q.dst]))]
export const status:Record<string,string>={pass:'통과',pending:'미실행',fail:'실패',blocked:'차단',skipped:'건너뜀',stale:'재검토',conflict:'충돌',unknown:'미확인'}
export function impact(seeds:string[]){
  const pick=(k:'direct'|'indirect'|'affected'|'context')=>[...new Set(seeds.flatMap(id=>p.candidates[id]?.[k]||[]))]
  const direct=pick('direct')
  return {direct,indirect:pick('indirect').filter(k=>!direct.includes(k)),
    related:[...new Set([...pick('affected'),...pick('context')])].filter(k=>!seeds.includes(k)&&!k.startsWith('V-'))}
}
export const verdictLabel=(s:Step)=>{
  const ids=[...s.tests].sort((a,b)=>Number(p.verdicts[a].effective)-Number(p.verdicts[b].effective))
  const x=ids[0],v=p.verdicts[x]
  return x?x+' '+status[v.display]+(v.blocks.length?' '+v.blocks.length:'')+(ids.length>1?' 외 '+(ids.length-1):''):'검증 미연결'
}
