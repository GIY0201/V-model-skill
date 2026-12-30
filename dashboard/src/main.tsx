// SPDX-License-Identifier: MPL-2.0
import React,{useState,useEffect} from 'react'
import {createRoot} from 'react-dom/client'
import '@astryxdesign/core/reset.css'
import '@astryxdesign/core/astryx.css'
import {Theme} from '@astryxdesign/core/theme'
import {useMediaQuery} from '@astryxdesign/core/hooks'
import {Layout,LayoutContent,LayoutPanel} from '@astryxdesign/core/Layout'
import {VStack} from '@astryxdesign/core/VStack'
import {HStack} from '@astryxdesign/core/HStack'
import {Stack} from '@astryxdesign/core/Stack'
import {Card} from '@astryxdesign/core/Card'
import {Button as BaseButton} from '@astryxdesign/core/Button'
import {Divider} from '@astryxdesign/core/Divider'
import {Text} from '@astryxdesign/core/Text'
import {Heading} from '@astryxdesign/core/Heading'
import {Icon} from '@astryxdesign/core/Icon'
import {HomeIcon,CpuChipIcon,ArrowsUpDownIcon,ClipboardDocumentCheckIcon} from '@heroicons/react/24/outline'
import {themes,defaultThemeSlug} from './astryx-themes'
import {p,keys,label,desc,short,impact,status,modes,parts,Mode,Scenario,diagramNode,linkText,definitions} from './model'
import {Sequence,Architecture,Branch,architecture,members,levels,direction,trail} from './visuals'

function Button(props:React.ComponentProps<typeof BaseButton>){
  const small=useMediaQuery('(max-width: 42rem)')
  return <BaseButton {...props} size={small?'lg':props.size} style={{maxWidth:'100%',minHeight:small?'2.75rem':undefined}}/>
}
function Figure({children}:{children:React.ReactNode|((stacked:boolean)=>React.ReactNode)}){
  const small=useMediaQuery('(max-width: 48rem)')
  const [zoom,setZoom]=useState(false)
  return <VStack gap={2} width="100%" style={{minWidth:0}}>
    <HStack><Button label={zoom?'그림 맞추기':'그림 확대'} aria-pressed={zoom} size="sm" onClick={()=>setZoom(!zoom)}/></HStack>
    <VStack isScrollable width="100%" tabIndex={0} style={{maxHeight:small?'45vh':'75vh'}}>
      <VStack style={{minWidth:zoom?'max(100%, 64rem)':undefined}}>{typeof children==='function'?children(small&&!zoom):children}</VStack>
    </VStack>
  </VStack>
}
type Selection={feature?:string; scenario?:string; step?:string; index?:number; mode?:Mode; picked?:string; via?:string; depth?:number; filter?:string; digest?:string; project?:string}
const memory:Selection=history.state?.vmodel?.project===p.project?history.state.vmodel:{}
function keep(values:Selection){
  Object.assign(memory,values,{digest:p.digest,project:p.project})
  history.replaceState({vmodel:memory},'')
}
const identity=(s:Scenario['steps'][number])=>JSON.stringify([s.src,s.via,s.dst,s.event,s.kind])
function findStep(c:Scenario){
  const hits=c.steps.flatMap((s,i)=>identity(s)===memory.step?[i]:[])
  if(memory.digest===p.digest&&hits.includes(memory.index??-1))return memory.index!
  return hits.length===1?hits[0]:-1
}
const firstChoice=memory.step&&(!p.features.find(f=>f.name===memory.feature)?.cases.some(c=>c.name===memory.scenario&&findStep(c)>=0))
let resetChoice=!!firstChoice
const focusTests=(ids:string[])=>keep({filter:ids.length?'@'+ids.join(','):'전체'})
const need:Record<string,string>={required:'필수',proposed:'필수 제안',optional:'참고'}
// Classification never depends on the wording of a reason, so translating one cannot move a row.
const method:Record<string,string>={simulation:'모의 시험',software:'소프트웨어',physical:'실물',inspection:'검사',use:'사용 확인'}
const reviewed:Record<string,string>={reuse:'재사용 검토',rejudge:'재판정',confirm:'확인',retest:'재시험 판단',withdraw:'철회'}
const nav=[['home','현황',HomeIcon],['system','구성도',CpuChipIcon],['diagram','동작 흐름',ArrowsUpDownIcon],['checks','검증 근거',ClipboardDocumentCheckIcon]] as const
const tests=keys('V')
const passed=(id:string)=>p.verdicts[id].effective
function Summary({title,body}:{title:string;body:string}){
  return <VStack gap={1}><Heading level={1}>{title}</Heading><Text color="secondary">{body}</Text></VStack>
}
function List({ids}:{ids:string[]}){
  return <VStack gap={3}>{ids.map(k=><HStack key={k} vAlign="start" gap={3}>
    <Text type="code" weight="semibold">{k}</Text><Text>{desc(k)}</Text>
  </HStack>)}</VStack>
}
function Tests({ids,full=false}:{ids:string[];full?:boolean}){
  return <VStack gap={3}>
    {!ids.length&&<Text color="secondary">{full?'해당하는 검증이 없습니다.':'직접 연결한 검증이 없습니다.'}</Text>}
    {ids.map(k=>{
      const v=p.verdicts[k]
      return <VStack key={k} gap={2}>
        <HStack gap={3} wrap="wrap" vAlign="center">
          <Text weight="bold" type="code">{k}</Text>
          <Text weight="semibold">{v.status==='pass'&&v.blocks.length?'통과 기록 · 판정 보류':status[v.display]}{v.blocks.length?' · 확인 필요 '+v.blocks.join(', '):''}</Text>
          <Text color="secondary">{need[v.need]} · {p.items[k].level} · {v.env}</Text>
          {v.observed.method==='simulation'&&<Text weight="semibold">모의 시험 · 실물 작동은 별도 확인</Text>}
        </HStack>
        <Text>{desc(k)}</Text>
        {p.behavior?.[k]&&<Text>행동 검증 · 저장 자료 대조 · {p.behavior[k].reason}</Text>}
        {full&&<Text color="secondary">대상 {v.target} · 기준 {v.basis} · 출처 {v.source||'기록 없음'} · {p.items[k].refs.join(', ')}</Text>}
        {v.reasons.map(r=><Text key={r}>{r}</Text>)}
        {v.blocks.map(key=>{
          const c=p.conditions.find(row=>row.key===key)!
          return <Text key={key}>{key} · {c.text} · 담당 {c.owner} · {c.release}</Text>
        })}
        {full&&<>
          <Text>원관측 · 당시 {status[v.observed.status]||'미확인'} · {v.observed.summary||'요약 미확인'}</Text>
          <Text color="secondary">{[method[v.observed.method]||v.observed.method,v.observed.target,v.observed.env,v.observed.basis,v.observed.by,v.observed.at,v.observed.run,v.observed.case].filter(Boolean).join(' · ')||'시험 시각과 실제 조건 미확인'}</Text>
          <Text>현행 적용 · {status[v.currency]||v.currency||status[v.display]} · 산출물 {v.artifacts} · 기준 {v.pinned?'고정됨':'문서 개정 상속'}</Text>
          <Text color="secondary">{v.applied.outcome?[reviewed[v.applied.outcome]||v.applied.outcome,v.applied.difference,v.applied.by,v.applied.at,v.applied.observation&&'원관측 '+v.applied.observation].filter(Boolean).join(' · '):'검토 계층 없음 · 원관측을 직접 적용'}</Text>
          {p.features.flatMap(f=>f.cases.flatMap(c=>c.steps.flatMap((s,i)=>s.tests.includes(k)?
            [<Button key={s.line} label={f.name+' · '+c.name+' '+(i+1)+'단계'} size="sm" href="#diagram" onClick={()=>{resetChoice=false;keep({feature:f.name,scenario:c.name,index:i,step:identity(s),mode:'sequence'})}}/>]:[])))}
        </>}
        <Divider/>
      </VStack>
    })}
  </VStack>
}
function Related({ids}:{ids:string[]}){
  const candidates=impact(ids)
  const [open,toggle]=useState(false)
  return <VStack gap={3}>
    <HStack gap={2} wrap="wrap" hAlign="between" vAlign="center">
      <Text weight="semibold">선택한 설계 · {ids.join(' / ')||'외부 참여자'}</Text>
      <HStack gap={2} wrap="wrap">
        {!!ids.length&&<Button size="sm" label={open?'변경 영향 접기':'변경 영향 보기'} onClick={()=>toggle(!open)}/>}
        <Button size="sm" href="#checks" label="검증 근거 열기" onClick={()=>focusTests([...candidates.direct,...candidates.indirect])}/>
      </HStack>
    </HStack>
    <List ids={ids}/>
    {open&&<Card variant="muted" padding={4}><VStack gap={3}>
      <Text weight="semibold">연결을 따라 확인할 후보</Text>
      <Text color="secondary">현재 설계의 직접·간접 의존 관계입니다. 실제 재시험 여부는 변경 전후를 대조해야 합니다.</Text>
      <Text>직접 검증 · {candidates.direct.join(', ')||'없음'}</Text>
      <Text>간접 검증 · {candidates.indirect.join(', ')||'없음'}</Text>
      {[...candidates.direct,...candidates.indirect].map(test=>{
        const route=ids.map(id=>p.candidates[id]?.paths[test]).filter(Boolean).sort((a,b)=>a.length-b.length)[0]
        return route&&<Text key={test} color="secondary">{route.join(' → ')}</Text>
      })}
      <List ids={candidates.related}/>
    </VStack></Card>}
  </VStack>
}
function Home(){
  const mandatory=tests.filter(k=>p.verdicts[k].need!=='optional')
  const simulated=mandatory.filter(k=>passed(k)&&p.verdicts[k].observed.method==='simulation')
  const changed=mandatory.filter(k=>p.verdicts[k].display==='stale'&&p.verdicts[k].artifactMismatch)
  const held=mandatory.filter(k=>p.verdicts[k].availability||p.verdicts[k].recoverable)
  const risks=keys('H')
  const live=p.context.live
  const next=p.next[0]
  return <VStack gap={5}>
    <Summary title="현황" body="설계에 기록된 목표와 검증을 보여 줍니다. 시험 집계만으로 작업 종료나 인수를 확정하지 않습니다."/>
    <VStack gap={2}>
      <Heading level={2}>{p.completion.complete?(p.verification?.legacy?'기존 기준 충족':'전체 조건 충족'):'완료 보류'} · {p.acceptance}</Heading>
      <Text>{p.context.example?'예제 · ':''}{p.verification?.legacy?'행동 검증 미확인 · ':''}저장 자료 대조 · 이번에 실행한 시험 없음</Text>
      <Text>종료 작업 {Object.values(p.work).filter(w=>w.status==='종료').length} / {keys('M').length} · 미결 위험 {p.risks.length+p.unreviewedClosures.length}건</Text>
      <Text>{next?'다음 후보　'+next.id+' '+desc(next.id)+' · '+next.action+' '+next.tests.join(', ')+' · '+next.reason:p.conditions.find(c=>!c.resolved)?.release||p.completion.reasons.join(' · ')||'남은 후보 없음'}</Text>
      <Text color="secondary">실제 파일 대조　{live.status||'미연결 · 문서만 조회'} {live.checkedAt&&' · '+live.checkedAt+' · '+live.covered+'개 경로'} {live.pending?' · 미반영 '+live.pending+'건':''} {live.busy?' · 실행 확인 필요':''}</Text>
    </VStack>
    <Card padding={4}><VStack gap={3}>
      <HStack vAlign="center" hAlign="between" wrap="wrap" gap={3}>
        <Heading level={2}>필수 검증 {mandatory.length?mandatory.filter(passed).length+' / '+mandatory.length:'범위 미확인'}</Heading>
        <Button size="sm" label="검증 근거 보기" href="#checks" onClick={()=>focusTests(mandatory)}/>
      </HStack>
      <Text>제안된 필수 시험 포함 · 통과 기록 중 확인할 조건이 남은 건은 제외</Text>
      {!!simulated.length&&<Text weight="semibold">통과 중 모의 시험 {simulated.length}건 · 실물 작동은 별도 확인이 필요합니다.</Text>}
      {!!changed.length&&<><Text>시험 당시 산출물과 현재 구성을 대조하세요. 이전 수락은 변경된 구성에 적용되지 않습니다.</Text>
        <Button size="sm" label={'산출물 재검토 '+changed.length+'건'} href="#checks" onClick={()=>focusTests(changed)}/></>}
      {!!held.length&&<><Text>원자료를 지금 읽지 못해 보류된 건입니다. 자료가 돌아오면 동일성 확인 후 가용성 제한만 해제합니다.</Text>
        <Button size="sm" label={'자료 가용성 제한 '+held.length+'건'} href="#checks" onClick={()=>focusTests(held)}/></>}
      {!!Object.keys(p.drift||{}).length&&<Text weight="semibold">기준 고정 후 의존 계약이 바뀐 검증 {Object.keys(p.drift).length}건 · {Object.keys(p.drift).join(', ')}</Text>}
      {!!p.unreviewedClosures?.length&&<Text weight="semibold">위험 종료 근거 미확인 {p.unreviewedClosures.join(', ')} · 검토 근거 없이 완료로 세지 않습니다.</Text>}
      {Object.entries(p.counts).map(([kind,groups])=><HStack key={kind} gap={2} wrap="wrap" vAlign="center">
        <Text weight="medium">{kind==='required'?'필수':'참고'} {Object.values(groups).flat().length}건</Text>
        {Object.entries(groups).map(([s,ids])=><Button size="sm" key={s} label={status[s]+' '+ids.length} href="#checks" onClick={()=>focusTests(ids)}/>)}
      </HStack>)}
    </VStack></Card>
    <Heading level={2}>목표</Heading><List ids={keys('G')}/>
    {!!p.conditions.length&&<><Heading level={2}>결정과 제약</Heading>
      {p.conditions.map(c=><VStack key={c.key} gap={1}>
        <Text weight="semibold">{c.key} · {c.text}</Text>
        <Text>{c.blocks.map(b=>b.id+' / '+b.phase).join(', ')} · {c.release}</Text>
        <Text color="secondary">{c.resolution} {c.resolved} · 담당 {c.owner} {c.due}</Text>
      </VStack>)}</>}
    <Divider/><Heading level={2}>작업과 선행 조건</Heading>
    {keys('M').map(k=><VStack key={k} gap={1}><Text weight="semibold">{k}　{desc(k)}</Text>
      <Text>{p.work[k].status}　·　담당 {p.work[k].owner} {p.work[k].due}　{p.work[k].reasons.join(' · ')}</Text>
      <Text>{Object.entries(p.work[k].outputs).map(([name,value])=>name+' · '+value).join(' / ')||'산출물 정의 필요'}</Text>
      <HStack><Button label={k+' 검증 보기'} size="sm" href="#checks" onClick={()=>focusTests(p.work[k].tests)}/></HStack>
      <Text color="secondary">선행 {p.items[k].refs.filter(x=>x[0]==='M').join(', ')||'기록 없음'} · 검증 {tests.filter(t=>p.items[t].refs.includes(k)).join(', ')||'연결 없음'}</Text>
    </VStack>)}
    <Divider/><Heading level={2}>요구사항</Heading><List ids={keys('R')}/>
    <Heading level={2}>설계 결정</Heading><List ids={keys('D')}/>
    {!!risks.length&&<><Heading level={2}>고장 위험</Heading><List ids={risks}/></>}
  </VStack>
}

function Structure(){
  const [depth,change]=useState(Math.min(memory.depth??levels,levels))
  const [picked,setPicked]=useState(memory.picked||'')
  const [connection,setConnection]=useState(memory.via||'')
  const [details,showDetails]=useState(false)
  const pick=(picked:string,via='')=>{keep({picked,via});setConnection(via);setPicked(picked)}
  if(!parts.length)return <VStack gap={4}><Summary title="기능과 연결" body="아직 그림에 표시할 기능이 없습니다. 각 기능이 하는 일과 서로 주고받는 내용을 설계 문서에 적어 주세요."/>
    {!!keys('D').length&&<><Heading level={2}>설계 원문</Heading><List ids={keys('D')}/></>}
  </VStack>
  const {visible,edges}=architecture(depth)
  const key=visible.includes(picked)?picked:visible.find(k=>members(k).includes(picked))||(members(picked).length?picked:visible[0])
  const targets=members(key)
  const associated=keys('I').filter(k=>p.items[k].refs.some(x=>targets.includes(x)))
  const related=impact([...targets,...associated])
  const selected=diagramNode(key)
  const connected=edges.filter(e=>[key,...targets].includes(e.src)||[key,...targets].includes(e.dst))
  const depthName=(i:number)=>i===0?'전체 역할':i===1?'주요 기능':i===levels?'세부 기능':'기능 묶음 '+(i-1)
  return <VStack gap={4}>
    <Summary title="기능과 연결" body={'기능을 누르면 주고받는 내용이 파란색으로 표시됩니다.'+(visible.some(k=>k.startsWith('@'))?' 점선 화살표는 외부와의 연결입니다.':'')}/>
    {p.diagram.warning&&<Text>{p.diagram.warning}</Text>}
    <HStack gap={2} wrap="wrap">{Array.from({length:levels+1},(_,i)=><Button key={i} label={depthName(i)} aria-pressed={i===depth} size="sm" variant={i===depth?'primary':'secondary'} onClick={()=>{keep({depth:i});change(i)}}/>)}</HStack>
    <VStack gap={1}>
      <Text weight="semibold">{trail(key)}</Text>
      {selected.purpose&&<Text>{selected.purpose}</Text>}
      {definitions(selected.name+' '+selected.purpose).map(t=><Text key={t} color="secondary">{t}</Text>)}
    </VStack>
    <Card padding={3}><Figure>{stacked=><Architecture depth={depth} selected={key} pick={pick} stacked={stacked}/>}</Figure></Card>
    {!!connected.length&&<Heading level={2}>{selected.name} · 주고받는 내용</Heading>}
    {connected.map((e,i)=>{
      const name=linkText(e.label),failure=e.failure&&linkText(e.failure)
      return <VStack key={i} gap={1}>
        <Text weight={connection&&connection===e.via?'bold':'semibold'}>{name}</Text>
        <Text>{direction(e)}</Text>
        {failure&&<Text>문제가 생기면 · {failure}</Text>}
        {definitions([name,direction(e),failure].join(' ')).map(t=><Text key={t} color="secondary">{t}</Text>)}
      </VStack>
    })}
    <HStack gap={2} wrap="wrap">
      <Button label="동작 흐름 보기" href="#diagram"/>
      {!!targets.length&&<Button label={details?'설계 원문과 시험 기록 접기':'설계 원문과 시험 기록 보기'} aria-expanded={details} onClick={()=>showDetails(!details)}/>}
    </HStack>
    {details&&!!targets.length&&<>
      <Text>{p.project} · {p.rev} · {p.target} · {p.env}</Text>
      <Text weight="semibold">선택한 항목　{targets.join(' / ')} {connection&&' · '+connection}</Text>
      {connected.map((e,i)=><Text key={i}>{e.via||'외부'}　{e.label}{e.failure&&' · '+e.failure}</Text>)}
      <Related key={key} ids={[...targets,...associated]}/>
      <Heading level={2}>이 기능을 확인하는 시험</Heading><Tests ids={related.direct}/>
      {!!related.indirect.length&&<><Heading level={2}>함께 살펴볼 시험</Heading><Tests ids={related.indirect}/></>}
    </>}
  </VStack>
}
const why={
  sequence:'위에서 아래로 요청과 응답을 읽습니다. 점선 화살표는 응답이고 신호가 없으면 화살표를 생략합니다.',
  state:'같은 사건도 현재 상태에 따라 결과가 달라집니다. 전환 전후의 상태와 원인을 확인하세요.',
  activity:'판단에 따라 다음 행동이 갈립니다. 마름모는 판단, 화살표 옆 글자는 선택 조건입니다.',
  steps:'순서대로 읽을 수 있는 간단한 절차입니다. 별도 그림을 만들지 않았습니다.'
}
function Flow(){
  const compact=useMediaQuery('(max-width: 72rem)')
  const [fi,setFi]=useState(Math.max(0,p.features.findIndex(f=>f.name===memory.feature)))
  const group=p.features[fi]
  const [ci,setCi]=useState(Math.max(0,group?.cases.findIndex(c=>c.name===memory.scenario)??0))
  const [index,choose]=useState(group?Math.max(0,findStep(group.cases[ci])):0)
  const [reselect,reset]=useState(resetChoice)
  const pick=(i:number)=>{resetChoice=false;reset(false);choose(i)}
  const [view,setView]=useState<Mode>(memory.mode||'sequence')
  useEffect(()=>{
    if(!group)return
    const c=group.cases[ci],s=c.steps[index]
    if(s&&!resetChoice)keep({feature:group.name,scenario:c.name,index,step:identity(s),mode:view})
  },[fi,ci,index,view])
  if(!group)return <VStack gap={4}>
    <Summary title="동작 흐름" body="순서가 확인된 시나리오가 없습니다. 연결 목록으로 실행 순서를 추정하지 않습니다."/>
    <Card padding={4}><VStack gap={3}><Text weight="semibold">AI에게 이렇게 요청해 보세요</Text>
    <Text>현재 설계와 검증 기준에서 정상 동작과 실패 상황을 찾아 동작 흐름을 정리해 줘. 근거가 부족한 순서와 조건은 따로 알려줘.</Text></VStack></Card>
    <List ids={keys('I')}/><Button label="구성도 열기" href="#system"/>
  </VStack>
  const scenario=group.cases[ci]
  const mode=scenario.modes.includes(view)?view:scenario.modes[0]
  const entries=scenario.steps.map((q,i)=>({q,i}))
  if(reselect)return <VStack gap={3}>
    <Summary title="동작 흐름" body="기존 단계가 없거나 여러 개입니다. 확인할 단계를 다시 선택하세요."/>
    {p.features.flatMap((f,i)=>f.cases.flatMap((c,j)=>c.steps.map((q,n)=>
      <Button key={q.line} label={f.name+' · '+c.name+' · '+(n+1)+' '+q.event}
        onClick={()=>{setFi(i);setCi(j);pick(n);setView(c.modes[0]);keep({feature:f.name,scenario:c.name,index:n,step:identity(q),mode:c.modes[0]})}}/>
    )))}
  </VStack>
  const active=entries[index]??entries[0]
  const s=active.q
  const persist=()=>keep({feature:group.name,scenario:scenario.name,index:active.i,step:identity(s),mode})
  const jump=(c:Scenario,i:number)=>{setCi(group.cases.indexOf(c));pick(i)}
  const parts=[...new Set([s.src,s.via,s.dst].filter(k=>k&&!k.startsWith('@')))]
  return <VStack gap={4}>
    <Summary title="동작 흐름" body={'예상 동작 · '+why[mode]}/>
    {/^(병렬|parallel)([ ·:]|$)/i.test(scenario.name)&&<Text weight="semibold">병렬 경로 · 다른 경로와의 선후 관계 및 합류 조건은 미확정입니다.</Text>}
    <HStack vAlign="center" hAlign="between" gap={2} wrap="wrap">
      {p.features.length===1?<Heading level={2}>{group.name}</Heading>:<HStack wrap="wrap" gap={2}>
        {p.features.map((f,i)=><Button key={i} size="sm" label={f.name} variant={fi===i?'primary':'secondary'} onClick={()=>{setFi(i);setCi(0);pick(0);setView('sequence')}}/>)}
      </HStack>}
      <Button size="sm" label="구성도에서 연결 보기" variant="ghost" href="#system" onClick={()=>{persist();keep({picked:s.src.startsWith('@')?s.dst:s.src,via:s.via,depth:levels})}}/>
    </HStack>
    <Card padding={compact?3:4}><VStack gap={3}>
      <HStack vAlign="center" gap={2} wrap="wrap"><Text weight="semibold">시나리오</Text>
        {group.cases.map((c,i)=><Button key={i} label={c.name} aria-pressed={i===ci} size="sm" variant={i===ci?'primary':'secondary'} onClick={()=>jump(c,Math.max(0,c.steps.findIndex(q=>q.kind==='missing'||q.kind==='unsent')))}/>)}
      </HStack>
      <HStack vAlign="center" gap={2} wrap="wrap">{scenario.modes.map(m=><Button key={m} size="sm" label={modes[m]+(m==='steps'?'':' 다이어그램')} aria-pressed={mode===m} variant={m===mode?'primary':'secondary'} onClick={()=>setView(m)}/>)}</HStack>
      <Divider/>
      {scenario.steps.some(q=>q.kind==='missing')&&<Text weight="semibold">응답 미확인 · 신호가 없어 실제 동작의 성공과 실패를 판단할 수 없습니다.</Text>}
      {scenario.steps.some(q=>q.kind==='unsent')&&<Text weight="semibold">미전송 · 이 요청은 상대에게 보내지 않았습니다.</Text>}
      <Stack direction={compact?'vertical':'horizontal'} gap={4} vAlign="start">
        {mode!=='steps'&&<VStack gap={2} width={compact?'100%':undefined} style={compact?{order:2}:{flex:1,minWidth:0}}>
          <Figure>{mode==='sequence'?<Sequence scenario={scenario} index={active.i} pick={pick}/>:<Branch feature={group} scenario={scenario} mode={mode} index={active.i} jump={jump}/>}</Figure>
          <Text color="secondary">{mode==='sequence'?'예상 동작 · 세로 간격은 실측 시간이 아닙니다.':'파란 경로가 현재 선택입니다. 옆 갈래를 누르면 해당 상황으로 전환합니다.'}</Text>
        </VStack>}
        <VStack width={compact||mode==='steps'?'100%':248} gap={3}>
          <Text weight="bold">전체 단계 · 선택한 단계　{entries.indexOf(active)+1} / {entries.length}</Text>
          <Stack direction={compact?'horizontal':'vertical'} wrap="wrap" gap={1.5}>
            {entries.map(({q,i},j)=><Button key={i} size="sm" width={compact?undefined:'100%'} label={String(j+1)+'　'+short(q.event,14)} aria-pressed={active.i===i} variant={active.i===i?'primary':'secondary'} onClick={()=>pick(i)}/>)}
          </Stack>
          <Divider/><Text weight="semibold">{s.event}</Text>
          {s.tests.map(k=><Text key={k}>{k} · {status[p.verdicts[k].display]}</Text>)}
          {!s.tests.length&&<Text>검증 미연결</Text>}
          <Button size="sm" label="이 단계의 검증" href="#checks" onClick={()=>{persist();focusTests(s.tests)}}/>
          <Text>{label(s.src)}{s.kind==='local'?' · 내부 처리':s.kind==='unsent'?' · 미전송':s.kind==='missing'?' / '+label(s.dst)+' · 신호 없음':' → '+label(s.dst)}</Text>
          {!!s.decision.length&&<Text>{s.decision.join(' · ')}</Text>}
          {!!s.change.length&&<Text>{s.change.join(' → ')}</Text>}
          <Text color="secondary">기록 {s.line}행 {s.via&&' · '+s.via}</Text>
        </VStack>
      </Stack>
    </VStack></Card>
    <Heading level={2}>관련 검증</Heading><Tests ids={s.tests}/>
    <Related key={s.line} ids={parts}/>
  </VStack>
}
function Checks(){
  const [filter,set]=useState(memory.filter||'전체')
  const rows=tests.filter(k=>filter.startsWith('@')?filter.slice(1).split(',').includes(k):filter==='전체'||passed(k)===(filter==='통과'))
  return <VStack gap={4}>
    <Summary title="검증 근거" body="현재 기준과 대조한 기록입니다. 실행 환경과 원자료는 각 검증에서 확인하세요."/>
    <HStack gap={2} wrap="wrap">{['전체','통과','미통과'].map(f=><Button key={f} label={f} size="sm" variant={filter===f?'primary':'secondary'} onClick={()=>{keep({filter:f});set(f)}}/>)}</HStack>
    <Text>{filter.startsWith('@')?'선택한 범위':filter} · {rows.length}건</Text>
    <Tests ids={rows} full/>
  </VStack>
}
function App(){
  const compact=useMediaQuery('(max-width: 72rem)')
  const [id,set]=useState(location.hash.slice(1))
  const [notice,show]=useState(false)
  const now=nav.find(n=>n[0]===id)??nav[0]
  useEffect(()=>{
    const update=()=>{keep({});set(location.hash.slice(1));window.scrollTo(0,0);document.querySelector('[role=main]')?.scrollTo(0,0)}
    window.addEventListener('hashchange',update)
    return ()=>window.removeEventListener('hashchange',update)
  },[])
  useEffect(()=>{document.title=now[1]+' · '+label('root')},[now])
  const menu=<Stack as="nav" direction={compact?'horizontal':'vertical'} gap={1} wrap="wrap">
    {nav.map(([key,name,glyph])=><Button href={'#'+key} icon={compact?undefined:<Icon icon={glyph} size="sm"/>} width={compact?undefined:'100%'} size={compact?'sm':'md'} key={key} label={name} variant={now[0]===key?'primary':'ghost'}/>)}
  </Stack>
  const header=<VStack gap={0}>
    <VStack padding={compact?3:4} gap={2}>
      <HStack hAlign="between" vAlign="center" gap={3} wrap="wrap">
        <VStack gap={0.5}><Text color="secondary">V모델 현황판 · 조회 전용</Text>
          <Text weight="bold" size="lg">{label('root')} › {now[1]}</Text></VStack>
        {now[0]!=='system'&&<Text color="secondary">{p.rev}　·　{p.target}　·　{p.env}</Text>}
        {p.live?<Button label="기록 다시 읽기" size="sm" onClick={()=>location.reload()}/>:<Text color="secondary">저장된 시점의 기록</Text>}
      </HStack>
      {compact&&menu}
    </VStack><Divider/>
  </VStack>
  const side=<LayoutPanel width={222} hasDivider isScrollable>
    <VStack gap={5} padding={4}><Text color="secondary" weight="semibold">프로젝트 보기</Text>{menu}
      <Card variant="muted" padding={3}><VStack gap={2}><Text weight="semibold">읽은 설계 기록</Text>
        <Text>{p.rev} · {p.digest}</Text><Text color="secondary">{p.live?'새로고침 시 다시 읽습니다.':'문서 변경 후 다시 생성하세요.'}</Text>
      </VStack></Card>
    </VStack>
  </LayoutPanel>
  return <Layout height="fill" header={header} start={compact?undefined:side} content={
    <LayoutContent role="main" padding={compact?3:6} label={now[1]}>
      <VStack gap={5} style={{overflowWrap:'anywhere',minWidth:0}}>
        {p.context.example&&<Text weight="bold">가상 자료 · 실제 운영 검증과 구분됩니다.</Text>}
        {p.diagnostics.map((t,i)=><Text key={i}>{t}</Text>)}
        {!!p.errors.length&&<Card padding={3}><VStack gap={2}><Text weight="bold">설계 연결 확인 필요</Text>
          {p.errors.map((e,i)=><Text key={i}>{e}</Text>)}</VStack></Card>}
        {now[0]==='system'?<Structure/>:now[0]==='diagram'?<Flow/>:now[0]==='checks'?<Checks/>:<Home/>}
        <Divider/><Text color="secondary">기록 조회 {new Date(p.readAt).toLocaleString('ko-KR')} · {p.digest} · 시험 실행 시각과 구분합니다.</Text>
        <HStack><Button size="sm" label={notice?'고지 접기':'오픈소스 및 글꼴 고지'} onClick={()=>show(!notice)}/></HStack>
        {notice&&<Text style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{(document.getElementById('third-party-notices') as HTMLTemplateElement)?.content.textContent}</Text>}
      </VStack>
    </LayoutContent>}/>
}
createRoot(document.getElementById('root')!).render(<Theme theme={themes[defaultThemeSlug]} mode="light"><App/></Theme>)
