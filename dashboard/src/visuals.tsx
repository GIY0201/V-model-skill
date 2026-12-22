// SPDX-License-Identifier: MPL-2.0
import React from 'react'
import {p,parts,verdictLabel,diagramNode,definitions,linkText,label,short,actorNames,Feature,Scenario,Mode,Step} from './model'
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
export const trail=(key:string)=>lineage(key).map(label).join(' › ')
export function members(key:string){return key==='root'?parts:parts.filter(k=>lineage(k).includes(key))}
export function architecture(depth:number){
  const at=(k:string)=>k.startsWith('@')?k:depth===0?'root':lineage(k).slice(0,depth).at(-1)!
  const visible=Array.from(new Set(parts.map(at)))
  // Preserve the document's order within each group.
  const order=[...groups,...parts]
  visible.sort((a,b)=>order.indexOf(lineage(a)[0])-order.indexOf(lineage(b)[0]))
  const edges=p.links.map(e=>({...e,src:at(e.src),dst:at(e.dst)})).filter(e=>e.src!==e.dst)
  for(const m of edges)for(const k of [m.src,m.dst])if(k.startsWith('@')&&!visible.includes(k))visible.push(k)
  return {visible,edges}
}

// Reserve space for complete phrases, including terms. Only break a word if it
// cannot fit on a line by itself. Measurements here are in SVG viewBox units.
function wrap(text:string,width:number,size:number){
  const lines:string[]=[]
  let line='',used=0
  const advance=(ch:string)=>size*(ch===' '?0.3:/[a-z0-9]/.test(ch)?0.66:1)
  const measure=(s:string)=>Array.from(s).reduce((n,c)=>n+advance(c),0)
  const flush=()=>{if(line)lines.push(line);line='';used=0}
  for(const word of text.split(/\s+/).filter(Boolean)){
    const chars=Array.from(word)
    if(used+advance(' ')+measure(word)>width)flush()
    if(line){line+=' ';used+=advance(' ')}
    for(const ch of chars){
      if(used+advance(ch)>width)flush()
      line+=ch
      used+=advance(ch)
    }
  }
  flush()
  // Balance two-line captions instead of leaving one word by itself.
  if(lines.length===2){
    const words=lines[0].split(' ')
    while(words.length>1){
      const next=words.at(-1)+' '+lines[1]
      if(measure(next)>width||measure(next)>=measure(lines[0]))break
      words.pop()
      lines[0]=words.join(' ')
      lines[1]=next
    }
  }
  return lines
}
function diagramBox(top:number,width:number,name:string,purpose:string){
  const meanings=definitions(name+' '+purpose)
  const title=wrap(name,width-26,18)
  const body=wrap(purpose,width-26,15)
  const notes=meanings.flatMap(s=>wrap(s,width-26,14))
  const rule=14+title.length*23+body.length*21
  const height=rule+(notes.length?12+notes.length*20:0)+12
  return {top,width,height,center:top+height/2,title,body,rule,notes,name,description:[purpose,...meanings].join(' ')}
}
function DiagramBox({x,box,active}:{x:number;box:ReturnType<typeof diagramBox>;active:boolean}){
  const {top,width,height,title,body,rule,notes}=box
  const color=active?blue:ink
  return <g transform={'translate('+x+' '+top+')'}>
    <rect width={width} height={height} rx={10} fill={active?tint(blue,6):'Canvas'} stroke={active?blue:tint(ink,33)} strokeWidth={active?2.5:1.4}/>
    {title.map((t,i)=><Caption key={i} x={width/2} y={29+i*23} t={t} c={color} size={18}/>)}
    {body.map((t,i)=><text key={i} x={width/2} y={28+title.length*23+i*21} textAnchor="middle" fill={tint(ink,79)} fontSize={15}>{t}</text>)}
    {!!notes.length&&<path d={'M14 '+rule+' h'+(width-28)} stroke={tint(ink,20)}/>}
    {notes.map((t,i)=><text key={i} x={width/2} y={rule+23+i*20} textAnchor="middle" fill={tint(ink,75)} fontSize={14}>{t}</text>)}
  </g>
}
export const direction=(e:{src:string;dst:string;unknown?:boolean})=>
  label(e.src)+(e.unknown?' — ':' → ')+label(e.dst)+(e.unknown?' (방향을 알 수 없음)':'')

export function Architecture({depth,selected,pick,stacked=false}:{depth:number;selected:string;pick:(s:string,via?:string)=>void;stacked?:boolean}){
  const {visible,edges}=architecture(depth)
  const selectedParts=members(selected)
  const chosen=(k:string)=>k===selected||selectedParts.includes(k)
  const width=stacked?286:880
  const left=stacked?10:24,nodeWidth=stacked?width-20:334
  const right=stacked?left:548,linkWidth=width-right-10
  const nodes=new Map<string,ReturnType<typeof diagramBox>>()
  let top=48,insideEnd=0
  for(const key of visible){
    if(key.startsWith('@')&&!insideEnd){
      insideEnd=top
      top+=48
    }
    const {name,purpose}=diagramNode(key)
    const box=diagramBox(top,nodeWidth,name,purpose)
    nodes.set(key,box)
    top+=box.height+18
  }
  const linkStart=stacked?top+6:0
  let next=linkStart+48
  const links=edges.map(e=>{
    const box=diagramBox(next,linkWidth,linkText(e.label),direction(e))
    next+=box.height+16
    return box
  })
  const port=(id:string,i:number)=>{
    const list=edges.filter(e=>e.src===id||e.dst===id)
    const node=nodes.get(id)!
    return node.center+((list.indexOf(edges[i])+1)/(list.length+1)-0.5)*(node.height-14)
  }
  const height=Math.max(top,edges.length?next:linkStart+88)
  return <svg width="100%" viewBox={'0 0 '+width+' '+height} role="group" aria-label="기능과 연결" style={stacked?{maxWidth:'22rem',marginInline:'auto'}:undefined}>
    <Arrows/>
    <rect x={3} y={3} width={nodeWidth+left*2-6} height={(insideEnd||top)-5} fill={tint(blue,2)} stroke={tint(blue,40)} strokeDasharray="6 4" rx={15}/>
    <Caption x={left+nodeWidth/2} y={31} t="기능" size={16}/>
    {!!insideEnd&&<Caption x={left+nodeWidth/2} y={insideEnd+30} t="함께 쓰는 사람과 외부 서비스" size={16}/>}
    {[...nodes].map(([key,box])=>
      <g key={key} {...action(box.name,chosen(key),()=>pick(key))} aria-description={box.description}>
        <DiagramBox x={left} box={box} active={chosen(key)}/>
      </g>
    )}
    {edges.length>0&&<Caption x={right+linkWidth/2} y={linkStart+31} t="주고받는 내용" size={16}/>}
    {edges.map((e,i)=>{
      const x=398+i*125/Math.max(1,edges.length-1),y1=port(e.src,i),y2=port(e.dst,i)
      const box=links[i],active=chosen(e.src)||chosen(e.dst)
      return <g key={i} {...action(box.name,active,()=>pick(e.src,e.via))} aria-description={box.description}>
        {!stacked&&<>
          <Arrow line={'M'+(left+nodeWidth)+' '+y1+' H'+x+' V'+y2+' H'+(left+nodeWidth)} active={active} unknown={e.unknown} external={e.src.startsWith('@')||e.dst.startsWith('@')}/>
          <path d={'M'+x+' '+((y1+y2)/2)+' L'+right+' '+box.center} stroke={active?blue:gray} fill="none" strokeDasharray="3 4"/>
        </>}
        <DiagramBox x={right} box={box} active={active}/>
      </g>
    })}
    {!edges.length&&<Caption x={right+linkWidth/2} y={linkStart+52} t={depth<levels&&p.links.length?'자세한 보기에서 연결을 확인하세요.':'표시할 연결이 없습니다.'} size={15} c={gray}/>}
  </svg>
}
