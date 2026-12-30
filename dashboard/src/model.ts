// SPDX-License-Identifier: MPL-2.0
export type Mode='sequence'|'activity'|'state'|'steps'
export type Entry={text:string;refs:string[];component:boolean;level:string}
export type Step={src:string;dst:string;event:string;kind:'send'|'reply'|'missing'|'unsent'|'local';via:string;line:number;tests:string[];change:string[];decision:string[]}
export type Scenario={name:string;steps:Step[];modes:Mode[]}
export type Feature={name:string;cases:Scenario[]}
type Issue={key:string;text:string;release:string;blocks:{id:string;phase:string}[];owner:string;due:string;resolution:string;resolved:string}
type Verdict={status:string;need:string;target:string;env:string;basis:string;source:string;blocks:string[];effective:boolean;display:string;recorded:string;reasons:string[]
  // The original measurement and the later currency judgement are kept apart: a reviewer
  // never replaces the performer, the original method or the measurement time.
  observed:Record<string,string>;applied:Record<string,string>
  currency:string;availability:boolean;recoverable:string;pinned:boolean;artifacts:string;artifactMismatch:boolean}
export type Signal={src:string;dst:string;via:string;label:string;unknown?:boolean;failure?:string}
type DiagramText={
  nodes:Record<string,{name:string;purpose:string}>
  links:Record<string,string>
  terms:Record<string,string>
  warning?:string
}
export type Project={project:string;rev:string;target:string;env:string;items:Record<string,Entry>;
  diagram:DiagramText
  verification?:{mode:string;executed:boolean;legacy?:boolean}
  behavior?:Record<string,{status:string;reason:string;mode:string}>
  groups:Record<string,{name:string;children:string[]}>;links:Signal[];features:Feature[]
  conditions:Issue[];diagnostics:string[];risks:string[];acceptance:string
  unreviewedClosures:string[];reviewCandidates:string[];drift:Record<string,string[]>
  forecast:Record<string,{group:string;why:string}>
  context:{verified:boolean;example:boolean;degraded?:boolean;schema?:number
    live:{checkedAt?:string;status?:string;covered?:number;pending?:number;busy?:boolean
      unknownScope?:string;unknownReasons?:string[];residual?:{task:string;effects:string}[]}}
  counts:Record<string,Record<string,string[]>>;completion:{complete:boolean;reasons:string[]}
  work:Record<string,{requires:string[];tests:string[];owner:string;due:string;reasons:string[];status:string;outputs:Record<string,string>
    startBlocks:string[];closeHolds:string[];residual:string[]}>
  next:{id:string;action:string;tests:string[];reason:string}[]
  candidates:Record<string,{direct:string[];indirect:string[];paths:Record<string,string[]>;affected:string[];context:string[]}>;errors:string[];verdicts:Record<string,Verdict>;readAt:string;live?:boolean;digest:string}
export const p:Project=JSON.parse(document.getElementById('project-record')!.textContent!)
// A running launcher may still be supplying the older snapshot to the new template.
p.diagram??={nodes:{},links:{},terms:{},warning:'쉬운 설명을 읽으려면 현황판 실행 파일을 다시 여세요.'}
export const keys=(kind:string)=>Object.keys(p.items).filter(k=>k.startsWith(kind+'-'))
export const desc=(id:string)=>id==='root'?p.project:id.startsWith('@')?id.slice(1):p.items[id]?.text||p.groups[id]?.name||id
export const short=(txt:string,n:number)=>Array.from(txt).length>n?Array.from(txt).slice(0,n-1).join('')+'…':txt
// Do not present a bare record ID, implementation name or action as a feature.
const opaque=(s:string)=>/^(?:[DINGRMV]-[\w-]+|L\d+|(?:\d+\s*)?단계|[\w.]+\(.*\)|[a-zA-Z]\w*_[\w]+|(?:처리|확인|저장|전달|검증|실행)(?:한다|합니다)?[.]?)$/.test(s)
// Keep the source text for traceability. Older designs may already separate a name and role.
export function diagramNode(key:string){
  const caption=p.diagram.nodes[key]
  if(caption)return caption
  const [source,...rest]=desc(key).split(/\s+·\s+/)
  const name=opaque(source)?'':source
  const purpose=rest.join(' · ')
  if(key==='root')return {name:name||'전체 기능',purpose:purpose||(keys('G').length===1?desc(keys('G')[0]):'')}
  if(key.startsWith('@'))return {name:name||'외부 연결',purpose}
  if(p.groups[key])return {name:name||'기능 묶음',purpose:purpose||'기능 '+p.groups[key].children.length+'개를 묶었습니다.'}
  if(name)return {name,purpose}
  // Use only documented context, never guess a role from an identifier.
  const features=p.features.filter(f=>!opaque(f.name)&&f.cases.some(c=>c.steps.some(s=>s.src===key||s.dst===key)))
  const context=features.length===1?features[0].name+' 관련 기능':'이름이 없는 기능'
  const requirement=p.items[key]?.refs.filter(k=>k.startsWith('R-')).map(desc).find(s=>!opaque(s))
  return {name:context,purpose:purpose||(requirement?'관련 조건 · '+requirement:'하는 일이 기록되지 않았습니다.')}
}
export const label=(key:string)=>diagramNode(key).name
const linkNames=new Map(Object.entries(p.diagram.links))
export const linkText=(text:string)=>linkNames.get(text)??(opaque(text)?'설명이 필요한 연결':text)
const terms=Object.entries({
  'API':'프로그램끼리 요청과 답을 주고받는 약속',
  '서버':'요청을 받아 결과를 보내는 컴퓨터나 프로그램',
  '센서':'주변의 변화를 감지하는 장치',
  '펌웨어':'기기 안에서 작동을 제어하는 프로그램',
  ...p.diagram.terms
})
export function definitions(text:string){
  return terms.filter(([term])=>{
    // Do not expand a short unit or abbreviation inside a longer word.
    let i=text.indexOf(term)
    while(i!==-1){
      const embedded=/^[a-z]/i.test(term)&&/[a-z]/i.test(text.charAt(i-1))||
        /[a-z]$/i.test(term)&&/[a-z]/i.test(text.charAt(i+term.length))
      if(!embedded)return true
      i=text.indexOf(term,i+1)
    }
    return false
  }).map(([term,meaning])=>term+' · '+meaning)
}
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
