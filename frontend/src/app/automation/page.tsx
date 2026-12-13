"use client";

import { useState } from "react";
import { motion, AnimatePresence } from "motion/react";
import {
  Workflow, Zap, Users, BrainCircuit, Mail, CheckCircle2,
  Clock3, Play, Pause, Plus, Settings2, ArrowRight,
  Sparkles, Activity, ShieldCheck, Send, X, RefreshCw,
  CircleAlert, ChevronRight, ToggleRight, History
} from "lucide-react";
import { PageContainer, PageHeading, MetricCard } from "@/components/dashboard/shared";

type Flow = {
  id:number;
  name:string;
  description:string;
  active:boolean;
  trigger:string;
  runs:number;
  success:number;
  updated:string;
};

const initialFlows:Flow[]=[
  {id:1,name:"High-intent lead follow-up",description:"Identify high-priority leads and prepare personalized follow-ups.",active:true,trigger:"Lead score above threshold",runs:248,success:94,updated:"12 minutes ago"},
  {id:2,name:"New lead welcome journey",description:"Welcome newly acquired leads and begin nurturing.",active:true,trigger:"New lead created",runs:582,success:97,updated:"28 minutes ago"},
  {id:3,name:"Inactive lead re-engagement",description:"Identify inactive prospects and prepare re-engagement content.",active:false,trigger:"No activity for 14 days",runs:126,success:89,updated:"Yesterday"},
];

const stages=[
  {name:"Trigger",detail:"New lead enters workspace",icon:Zap,color:"bg-blue-50 text-blue-700"},
  {name:"Qualification",detail:"Evaluate lead priority",icon:BrainCircuit,color:"bg-violet-50 text-violet-700"},
  {name:"Personalization",detail:"Generate relevant follow-up",icon:Sparkles,color:"bg-teal-50 text-teal-700"},
  {name:"Human approval",detail:"Review before execution",icon:ShieldCheck,color:"bg-amber-50 text-amber-700"},
  {name:"Execution",detail:"Send approved communication",icon:Send,color:"bg-emerald-50 text-emerald-700"},
];

export default function AutomationHub(){
  const [flows,setFlows]=useState(initialFlows);
  const [selected,setSelected]=useState(1);
  const [running,setRunning]=useState(false);
  const [completed,setCompleted]=useState(false);
  const [notice,setNotice]=useState("");
  const [showCreate,setShowCreate]=useState(false);
  const [newName,setNewName]=useState("");
  const [newDescription,setNewDescription]=useState("");
  const [activity,setActivity]=useState([
    {title:"Lead qualification workflow",detail:"Sample execution · Approval required",time:"12 min ago",status:"Review"},
    {title:"Welcome journey",detail:"Sample execution · Completed",time:"28 min ago",status:"Success"},
    {title:"Follow-up preparation",detail:"Sample execution · Awaiting approval",time:"1 hour ago",status:"Pending"},
  ]);

  const activeCount=flows.filter(f=>f.active).length;
  const current=flows.find(f=>f.id===selected)||flows[0];

  function toggleFlow(id:number){
    setFlows(old=>old.map(f=>f.id===id?{...f,active:!f.active}:f));
    setNotice("Workflow status updated in this demo workspace.");
  }

  function simulate(){
    if(!current.active){setNotice("Activate this workflow before running it.");return;}
    setRunning(true);
    setCompleted(false);
    setNotice("Demo workflow execution started.");
    setTimeout(()=>{
      setRunning(false);
      setCompleted(true);
      setActivity(old=>[{title:current.name,detail:"Demo execution · Human approval required",time:"Just now",status:"Review"},...old]);
      setNotice("Demo workflow reached the approval stage. No message was sent.");
    },1600);
  }

  function createFlow(){
    if(!newName.trim()){setNotice("Enter a workflow name.");return;}
    const flow:Flow={id:Date.now(),name:newName,description:newDescription||"New automation workflow.",active:false,trigger:"Manual trigger",runs:0,success:0,updated:"Just created"};
    setFlows(old=>[flow,...old]);
    setSelected(flow.id);
    setNewName("");
    setNewDescription("");
    setShowCreate(false);
    setNotice("New workflow created in draft mode.");
  }

  return(
    <PageContainer>
      <PageHeading eyebrow="INTELLIGENT EXECUTION / WORKFLOW ORCHESTRATION" title="Automation Hub" description="Orchestrate customer journeys, manage approvals and coordinate intelligent marketing workflows."
        action={<button onClick={()=>setShowCreate(true)} className="flex h-10 items-center gap-2 rounded-xl bg-[#12334c] px-4 text-xs font-bold text-white shadow-sm transition hover:-translate-y-0.5 hover:bg-teal-800"><Plus size={15}/> New workflow</button>}
      />

      <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-[11px] leading-5 text-amber-800">
        <b>Demo execution environment:</b> Workflow activity is simulated locally. No emails, customer messages or external actions are executed.
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Total workflows" value={String(flows.length)} change="Workspace" icon={Workflow}/>
        <MetricCard label="Active workflows" value={String(activeCount)} change="Currently enabled" icon={Zap} tint="teal"/>
        <MetricCard label="Sample executions" value="956" change="Demo records" icon={Activity} tint="blue"/>
        <MetricCard label="Awaiting approval" value="12" change="Illustrative queue" icon={ShieldCheck} tint="amber"/>
      </div>

      <div className="grid gap-5 xl:grid-cols-[350px_1fr]">
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between"><div><h3 className="text-sm font-bold text-[#17324d]">Workflow library</h3><p className="mt-1 text-[10px] text-slate-400">Your automation templates</p></div><span className="rounded-lg bg-slate-100 px-2 py-1 text-[10px] font-bold text-slate-500">{flows.length}</span></div>
          <div className="mt-5 space-y-3">
            {flows.map(f=><button key={f.id} onClick={()=>{setSelected(f.id);setCompleted(false)}} className={`w-full rounded-xl border p-4 text-left transition ${selected===f.id?"border-teal-300 bg-teal-50/50 shadow-sm":"border-slate-100 hover:border-slate-300 hover:bg-slate-50"}`}>
              <div className="flex items-start justify-between gap-2"><p className="text-xs font-bold text-[#17324d]">{f.name}</p><span className={`mt-0.5 h-2 w-2 shrink-0 rounded-full ${f.active?"bg-emerald-500":"bg-slate-300"}`}/></div>
              <p className="mt-2 text-[10px] leading-5 text-slate-500">{f.description}</p>
              <div className="mt-3 flex items-center justify-between"><span className={`rounded-full px-2 py-1 text-[9px] font-bold ${f.active?"bg-emerald-50 text-emerald-700":"bg-slate-100 text-slate-500"}`}>{f.active?"Active":"Paused"}</span><span className="text-[9px] text-slate-400">{f.runs} sample runs</span></div>
            </button>)}
          </div>
        </section>

        <div className="space-y-5">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:p-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div><div className="flex items-center gap-2"><Workflow size={17} className="text-teal-700"/><h3 className="text-sm font-bold text-[#17324d]">{current.name}</h3></div><p className="mt-1 text-[11px] text-slate-400">{current.description}</p></div>
              <div className="flex gap-2">
                <button onClick={()=>toggleFlow(current.id)} className={`flex items-center gap-2 rounded-xl px-3 py-2 text-[10px] font-bold ${current.active?"bg-emerald-50 text-emerald-700":"bg-slate-100 text-slate-600"}`}>{current.active?<Pause size={13}/>:<Play size={13}/>} {current.active?"Pause":"Activate"}</button>
                <button onClick={simulate} disabled={running} className="flex items-center gap-2 rounded-xl bg-[#12334c] px-3 py-2 text-[10px] font-bold text-white transition hover:bg-teal-800 disabled:opacity-50"><Play size={13}/>{running?"Running...":"Test workflow"}</button>
              </div>
            </div>

            <div className="mt-8 overflow-x-auto pb-3">
              <div className="flex min-w-[650px] items-start">
                {stages.map((stage,i)=>{
                  const Icon=stage.icon;
                  const done=completed&&i<4;
                  const currentStage=completed&&i===3;
                  return <div key={stage.name} className="flex flex-1 items-center">
                    <div className="w-full text-center">
                      <motion.div animate={done?{scale:[1,1.08,1]}:{}} className={`mx-auto flex h-14 w-14 items-center justify-center rounded-2xl ${done?"bg-emerald-100 text-emerald-700":stage.color} ${currentStage?"ring-2 ring-amber-300 ring-offset-2":""}`}><Icon size={22}/></motion.div>
                      <p className="mt-3 text-[10px] font-bold text-[#17324d]">{stage.name}</p>
                      <p className="mx-auto mt-1 max-w-[100px] text-[9px] leading-4 text-slate-400">{stage.detail}</p>
                      {done&&<span className="mt-2 inline-flex items-center gap-1 text-[9px] font-bold text-emerald-700"><CheckCircle2 size={11}/> Complete</span>}
                      {currentStage&&<span className="mt-2 inline-flex items-center gap-1 text-[9px] font-bold text-amber-700"><Clock3 size={11}/> Awaiting review</span>}
                    </div>
                    {i<stages.length-1&&<div className="mb-12 flex w-7 shrink-0 items-center justify-center"><ArrowRight size={17} className={done?"text-emerald-500":"text-slate-300"}/></div>}
                  </div>
                })}
              </div>
            </div>

            {completed&&<motion.div initial={{opacity:0,y:8}} animate={{opacity:1,y:0}} className="mt-5 flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4"><ShieldCheck size={18} className="mt-0.5 shrink-0 text-amber-700"/><div><p className="text-xs font-bold text-amber-900">Human approval checkpoint</p><p className="mt-1 text-[10px] leading-5 text-amber-800">The simulated workflow reached the approval stage. The final communication has not been sent.</p></div></motion.div>}
          </section>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><div className="flex items-center gap-2 text-teal-700"><Zap size={16}/><span className="text-[10px] font-bold">TRIGGER CONFIGURATION</span></div><p className="mt-3 text-sm font-bold text-[#17324d]">{current.trigger}</p><p className="mt-2 text-[10px] leading-5 text-slate-500">Workflow starts when the configured event occurs. Production trigger integration is pending.</p></div>
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"><div className="flex items-center gap-2 text-violet-700"><Activity size={16}/><span className="text-[10px] font-bold">WORKFLOW PERFORMANCE</span></div><p className="mt-3 text-2xl font-extrabold text-[#17324d]">{current.success}%</p><p className="mt-1 text-[10px] text-slate-400">Illustrative success indicator</p><div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-violet-500" style={{width:`${current.success}%`}}/></div></div>
          </div>
        </div>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3"><div><div className="flex items-center gap-2"><History size={16} className="text-teal-700"/><h3 className="text-sm font-bold text-[#17324d]">Execution activity</h3></div><p className="mt-1 text-[10px] text-slate-400">Recent workflow events in this demo workspace.</p></div><button onClick={()=>setActivity([])} className="rounded-lg border border-slate-200 px-3 py-2 text-[10px] font-semibold text-slate-500 hover:bg-slate-50">Clear activity</button></div>
        <div className="mt-5 divide-y divide-slate-100">
          {activity.length===0?<p className="py-8 text-center text-xs text-slate-400">No activity recorded.</p>:activity.map((a,i)=><div key={`${a.title}-${i}`} className="flex flex-wrap items-center gap-3 py-4"><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-50 text-teal-700"><Activity size={16}/></div><div className="min-w-0 flex-1"><p className="text-xs font-bold text-[#17324d]">{a.title}</p><p className="mt-1 text-[10px] text-slate-400">{a.detail}</p></div><span className="text-[10px] text-slate-400">{a.time}</span><span className={`rounded-full px-2.5 py-1 text-[9px] font-bold ${a.status==="Success"?"bg-emerald-50 text-emerald-700":a.status==="Review"?"bg-amber-50 text-amber-700":"bg-blue-50 text-blue-700"}`}>{a.status}</span></div>)}
        </div>
      </section>

      <AnimatePresence>{showCreate&&<motion.div initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} className="fixed inset-0 z-[70] flex items-center justify-center bg-slate-950/35 p-4 backdrop-blur-sm" onClick={()=>setShowCreate(false)}><motion.div initial={{opacity:0,y:20}} animate={{opacity:1,y:0}} exit={{opacity:0}} onClick={e=>e.stopPropagation()} className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl"><div className="flex items-center justify-between"><h3 className="text-lg font-extrabold text-[#17324d]">Create workflow</h3><button onClick={()=>setShowCreate(false)} className="rounded-lg p-2 hover:bg-slate-100"><X size={18}/></button></div><label className="mt-6 block text-xs font-semibold text-slate-600">Workflow name</label><input value={newName} onChange={e=>setNewName(e.target.value)} placeholder="e.g. Customer onboarding journey" className="mt-2 h-11 w-full rounded-xl border border-slate-200 px-3 text-xs outline-none focus:border-teal-400"/><label className="mt-5 block text-xs font-semibold text-slate-600">Description</label><textarea value={newDescription} onChange={e=>setNewDescription(e.target.value)} rows={3} placeholder="What should this workflow accomplish?" className="mt-2 w-full rounded-xl border border-slate-200 p-3 text-xs outline-none focus:border-teal-400"/><button onClick={createFlow} className="mt-6 w-full rounded-xl bg-[#12334c] py-3 text-xs font-bold text-white hover:bg-teal-800">Create draft workflow</button></motion.div></motion.div>}</AnimatePresence>

      <AnimatePresence>{notice&&<motion.div initial={{opacity:0,y:15}} animate={{opacity:1,y:0}} exit={{opacity:0}} className="fixed bottom-5 right-5 z-[90] max-w-sm rounded-xl bg-[#12334c] px-4 py-3 text-[11px] font-semibold text-white shadow-xl">{notice}<button onClick={()=>setNotice("")} className="ml-3 text-teal-200">Dismiss</button></motion.div>}</AnimatePresence>
      <footer className="pb-4 text-center text-[10px] text-slate-400">GrowthPilot X · Workflow orchestration · Backend automation integration pending</footer>
    </PageContainer>
  );
}
