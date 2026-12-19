// SPDX-License-Identifier: MPL-2.0
import React from 'react'
import {p,parts,verdictLabel,desc,label,short,actorNames,Feature,Scenario,Mode,Step} from './model'
const ink='var(--color-accent, CanvasText)', blue='var(--color-icon-info, royalblue)'
const ochre='var(--color-data-orange-4, saddlebrown)', sea='var(--color-data-teal-4, teal)'
const tint=(color:string,n:number)=>'color-mix(in srgb, '+color+' '+n+'%, Canvas)'
const gray=tint(ink,65)
const swatches=[sea,blue,ochre,'var(--color-data-purple-4, indigo)']
function action(name:string,on:boolean,select:()=>void){
  return {role:'button',tabIndex:0,'aria-label':name,'aria-pressed':on,cursor:'pointer',
    onClick:select,onKeyDown:(e:React.KeyboardEvent)=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select()}}}
}
function Arrows(){
  return <defs>{[gray,blue].map((c,i)=><marker key={c} id={'arrow'+i} markerUnits="userSpaceOnUse" markerWidth={14} markerHeight={14} refX={12} refY={7} orient="auto"><path d="M0 1L12 7L0 13Z" fill={c}/></marker>)}</defs>
}
function Arrow({line,active=false,unknown=false,external=false}:{line:string;active?:boolean;unknown?:boolean;external?:boolean}){
  return <path d={line} fill="none" stroke={active?blue:gray} strokeWidth={active?3.3:1.9} strokeLinejoin="round" strokeDasharray={external?'7 4':unknown?'5 4':undefined} markerEnd={unknown?undefined:'url(#arrow'+Number(active)+')'}/>
}
function Caption({x,y,t,c=ink,size=17}:{x:number;y:number;t:string;c?:string;size?:number}){
  return <text x={x} y={y} fill={c} fontSize={size} fontWeight={600} textAnchor="middle">{t}</text>
}
function Box({x,y,title,note,active=false,color=ink,diamond=false,w=230,round=10}:{x:number;y:number;title:string;note:string;active?:boolean;color?:string;diamond?:boolean;w?:number;round?:number}){
  const c=active?blue:color
  const paint={fill:tint(c,active?9:4),stroke:tint(c,active?100:43),strokeWidth:active?3:1.5}
  return <g transform={'translate('+x+' '+y+')'}>
    <title>{title+' · '+note}</title>
    {diamond?<path d="M0 -46 L140 0 L0 46 L-140 0 Z" {...paint}/>:<rect x={-w/2} y={-32} width={w} height={64} rx={round} {...paint}/>}
    <Caption x={0} y={note?-3:6} t={short(title,diamond?12:Math.floor(w/18)-1)} c={c} size={18}/>
    {note&&<Caption x={0} y={18} t={short(note,diamond?9:Math.floor(w/15)-1)} size={14} c={gray}/>}
  </g>
}
export function Sequence({scenario,index,pick}:{scenario:Scenario;index:number;pick:(i:number)=>void}){
  const actors=actorNames(scenario)
  const width=Math.max(810,actors.length*225+52), height=100+scenario.steps.length*81
  const center=(id:string)=>144+(width-264)*actors.indexOf(id)/Math.max(actors.length-1,1)
  return <svg width="100%" viewBox={'0 0 '+width+' '+height} role="group" aria-label={scenario.name+' 시퀀스 다이어그램'}>
    <desc>위에서 아래로 진행합니다. 응답은 점선, 누락은 화살표 없는 상자로 표시합니다.</desc>
    {actors.map((id,i)=><g key={id}>
      <path d={'M'+center(id)+' 80 V'+(height-5)} stroke={tint(ink,42)} strokeWidth={1.4} strokeDasharray="5 6"/>
      <Box x={center(id)} y={44} title={label(id)} note={id.startsWith('@')?'외부 참여자':id} color={swatches[i%4]} w={194}/>
    </g>)}
    {scenario.steps.map((q,i)=>{
      const x1=center(q.src),x2=center(q.dst),y=149+81*i,m=(x1+x2)/2
      const gap=q.kind==='missing'||q.kind==='unsent',on=index===i,c=gap?ochre:on?blue:tint(ink,85)
      return <g key={i} data-message={q.kind} {...action((i+1)+'단계 '+q.event,on,()=>pick(i))}>
        <title>{q.event}</title>
        <rect x={2} y={y-56} width={width-4} height={75} rx={9} fill={on?tint(c,6):'transparent'} fillOpacity={0.84}/>
        <circle cx={23} cy={y-18} r={15} stroke={c} fill={on?c:'Canvas'}/>
        <Caption x={23} y={y-12} c={on?'Canvas':c} t={String(i+1)}/>
        {gap||q.kind==='local'?<g>
          <rect x={m-102} y={y-49} width={204} height={60} rx={9} fill="Canvas" stroke={c} strokeWidth={1.8} strokeDasharray={gap?'5 4':undefined}/>
          <Caption x={m} y={y-23} t={short(q.event,11)} c={c}/>
          <Caption x={m} y={y-3} t={(q.kind==='unsent'?'미전송':gap?'신호 없음':'내부 처리')+' · '+short(verdictLabel(q),13)} c={c} size={14}/>
        </g>:<g>
          <path d={'M'+x1+' '+y+' H'+x2} stroke={c} strokeWidth={on?3.5:2} strokeDasharray={q.kind==='reply'?'9 5':undefined}/>
          <path transform={'translate('+x2+' '+y+') scale('+(x1>x2?-1:1)+' 1)'} d="M0 0 L-14 -7 L-14 7 Z" fill={c}/>
          <rect x={m-97} y={y-47} width={194} height={42} rx={3} fill={on?tint(c,5):'Canvas'}/>
          <Caption x={m} y={y-26} t={short(q.event,11)} c={c} size={18}/>
          <Caption x={m} y={y-7} t={short(verdictLabel(q),16)} c={c} size={14}/>
        </g>}
      </g>
    })}
  </svg>
}

// Keep the selected route on the left. Alternatives open their own route instead
// of implying that mutually exclusive events occur in the same run.
export function Branch({feature,scenario,mode,index,jump}:{feature:Feature;scenario:Scenario;mode:Mode;index:number;jump:(s:Scenario,i:number)=>void}){
  const state=mode==='state',key=state?'change':'decision'
  const alternatives=(s:Step)=>{
    const options=new Map<string,{c:Scenario;q:Step;i:number}>()
    // A transition reached after another fault is not a recovery path for this fault.
    const prefix=(c:Scenario,i:number)=>JSON.stringify(c.steps.slice(0,i)
      .filter(q=>q[key].length).map(q=>state?[q.change,q.event,q.via]:q.decision))
    const history=prefix(scenario,scenario.steps.indexOf(s))
    for(const c of feature.cases) c.steps.forEach((q,i)=>{
      const pair=q[key]
      if(pair.length && pair[0]===s[key][0] && pair[1]!==s[key][1] && c.modes.includes(mode)
        && prefix(c,i)===history && !options.has(pair[1])) options.set(pair[1],{c,q,i})
    })
    return [...options.values()]
  }
  let height=14
  const stages=scenario.steps.flatMap((s,i)=>{
    if(!s[key].length)return []
    const others=alternatives(s),y=height
    height+=Math.max(state?184:226,98+others.length*90)
    return [{s,i,y,others}]
  })
  const first=stages[0]
  if(!first)return null
  const topX=stages.some(({others})=>others.length)?182:395
  const h=height+(state?44:6)
  return <svg width="100%" viewBox={'0 0 790 '+h} aria-label={scenario.name+(state?' 상태 다이어그램':' 활동 다이어그램')} role="group">
    <Arrows/>
    {stages.map(({s,i,y,others},idx)=>{
      const [start,end]=s[key],x=topX,on=i===index,next=stages[idx+1]
      const showStart=!state||idx===0
      const startY=y+46,endY=(next?.y??height)
      const active=()=>jump(scenario,i)
      return <g key={i}>
        {showStart&&<g {...action(start+' 조건',on,active)}>
          <Box x={x} y={startY} title={start} note={state?'시작 상태':'판단'} color={state?sea:ink} diamond={!state} round={22}/>
        </g>}
        {!state&&idx>0&&<Arrow line={'M'+x+' '+(y-14)+' V'+y} active/>}
        <Arrow line={'M'+x+' '+(showStart?startY+(state?32:46):y+32)+' V'+(endY-(state?32:78))} active/>
        <Caption x={x-79} y={(y+endY)/2+(showStart?17:4)} t={short(state?s.event:end,8)} size={16} c={blue}/>
        <g {...action('선택 경로 '+s.event,on,active)}>
          <Box x={x} y={endY-(state?0:46)} title={state?end:s.event} note={verdictLabel(s)} active={on} round={state?22:10} color={blue} w={282}/>
        </g>
        {others.map(({c,q,i:stepNo},j)=>{
          const row=startY+90*j
          const y0=showStart?startY:y
          return <g key={j} {...action('다른 경로 '+c.name+' '+q.event,false,()=>jump(c,stepNo))}>
            <Arrow line={'M'+(x+(!showStart||!state?141:115))+' '+y0+' H362 V'+row+' H504'}/>
            <Caption x={432} y={row-13} t={short(state?q.event:q.decision[1],8)} c={gray} size={16}/>
            <Box x={642} y={row} w={276} title={state?q.change[1]:q.event} note={c.name+' · '+verdictLabel(q)} color={ochre} round={state?22:10}/>
          </g>
        })}
      </g>
    })}
  </svg>
}

const groups=Object.keys(p.groups)
const parent=new Map(groups.flatMap(id=>p.groups[id].children.map(k=>[k,id] as [string,string])))
const lineage=(key:string)=>{
  const chain=[key]
  while(parent.has(chain[0]))chain.unshift(parent.get(chain[0])!)
  return chain
}
export const levels=Math.max(0,...parts.map(k=>lineage(k).length))
export function members(key:string){return key==='root'?parts:parts.filter(k=>lineage(k).includes(key))}
export function architecture(depth:number){
  const at=(k:string)=>k.startsWith('@')?k:depth===0?'root':lineage(k).slice(0,depth).at(-1)!
  const visible=Array.from(new Set(parts.map(at)))
  visible.sort((a,b)=>lineage(a).join('/').localeCompare(lineage(b).join('/')))
  const edges=p.links.map(e=>({...e,src:at(e.src),dst:at(e.dst)})).filter(e=>e.src!==e.dst)
  for(const m of edges)for(const k of [m.src,m.dst])if(k.startsWith('@')&&!visible.includes(k))visible.push(k)
  return {visible,edges}
}
export function Architecture({depth,selected,pick}:{depth:number;selected:string;pick:(s:string,via?:string)=>void}){
  const {visible,edges}=architecture(depth)
  const isGroup=(id:string)=>id==='root'||!!p.groups[id]
  const internal=visible.filter(id=>!id.startsWith('@'))
  const external=visible.filter(id=>id.startsWith('@'))
  const y=(id:string)=>86+visible.indexOf(id)*101+(id.startsWith('@')?36:0)
  const port=(id:string,i:number)=>{
    const list=edges.map((e,n)=>[e,n] as const).filter(([e])=>e.src===id||e.dst===id)
    return y(id)+((list.findIndex(([,n])=>n===i)+1)/(list.length+1)-0.5)*50
  }
  const height=Math.max(y(visible.at(-1)!)+60,90+edges.length*76)
  const chosen=(k:string)=>k===selected||members(selected).includes(k)
  const display=(k:string)=>k==='root'||k.startsWith('@')?desc(k):k
  const active=(i:number)=>chosen(edges[i].src)||chosen(edges[i].dst)
  return <svg width="100%" viewBox={'0 0 880 '+height} role="group" aria-label="시스템 아키텍처">
    <Arrows/>
    <rect x={8} y={8} width={357} height={internal.length*101+37} fill={tint(blue,2)} stroke={tint(blue,40)} strokeDasharray="6 4" rx={15}/>
    <Caption x={185} y={35} t={'L'+depth+'  /  '+short(p.project,16)} size={16} c={blue}/>
    {visible.map((key,i)=>{
      const title=key==='root'?p.project:label(key)
      const note=key.startsWith('@')?'외부 참여자':isGroup(key)?'구성요소 '+members(key).length+'개':(parent.has(key)?desc(parent.get(key)!)+' · ':'')+key
      return <g key={key} {...action(title,chosen(key),()=>pick(key))}>
        <Box x={187} y={y(key)} title={title} note={note} active={chosen(key)} w={306} color={key.startsWith('@')?gray:swatches[i%4]}/>
      </g>
    })}
    {external.length>0&&<Caption x={186} y={y(external[0])-50} t="시스템 외부" size={15} c={gray}/>}
    {edges.map((e,i)=>{
      const x=395+Math.min(190,i*190/Math.max(1,edges.length-1)), y1=port(e.src,i),y2=port(e.dst,i)
      const mid=63+i*76
      return <g key={i} {...action((e.via||'외부')+' '+e.label,active(i),()=>pick(e.src,e.via))}>
        <title>{display(e.src)+' '+(e.unknown?'방향 미확정':'→')+' '+display(e.dst)+' · '+e.label}</title>
        <Arrow line={'M340 '+y1+' H'+x+' V'+y2+' H340'} active={active(i)} unknown={e.unknown} external={e.src.startsWith('@')||e.dst.startsWith('@')}/>
        <path d={'M'+x+' '+((y1+y2)/2)+' L609 '+mid} stroke={active(i)?blue:gray} fill="none" strokeDasharray="3 4"/>
        <Box x={740} y={mid} title={e.label} note={e.unknown?'방향 미확정':short(display(e.src),6)+' → '+short(display(e.dst),6)} w={262} active={active(i)}/>
      </g>
    })}
    {!edges.length&&<Caption x={610} y={88} t={depth<levels?'하위 수준에서 내부 연결 보기':'확인된 외부 연결 없음'} c={gray}/>}
  </svg>
}
