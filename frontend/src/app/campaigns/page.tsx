"use client";

import { useMemo, useState } from "react";
import { motion, AnimatePresence } from "motion/react";
import {
  Megaphone, Sparkles, Plus, Target, IndianRupee, TrendingUp,
  Users, SlidersHorizontal, RotateCcw, Play, CheckCircle2,
  AlertTriangle, ArrowUpRight, X, WandSparkles, ChevronDown,
  Mail, Search, Zap
} from "lucide-react";
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis,
  CartesianGrid, Tooltip, PieChart, Pie, Cell
} from "recharts";
import { PageContainer, PageHeading, MetricCard } from "@/components/dashboard/shared";

const initialChannels = [
  { name:"Google Ads", budget:40000, color:"#0d9488", efficiency:2.8 },
  { name:"Meta Ads", budget:30000, color:"#3b82f6", efficiency:2.4 },
  { name:"Email", budget:15000, color:"#8b5cf6", efficiency:4.1 },
  { name:"Organic", budget:10000, color:"#f59e0b", efficiency:3.5 },
  { name:"Referral", budget:5000, color:"#ec4899", efficiency:3.1 },
];

const colors = ["#0d9488","#3b82f6","#8b5cf6","#f59e0b","#ec4899"];

export default function CampaignStudio() {
  const [channels,setChannels] = useState(initialChannels);
  const [budget,setBudget] = useState(100000);
  const [objective,setObjective] = useState("Conversions");
  const [campaignName,setCampaignName] = useState("SkillForge December Growth");
  const [optimized,setOptimized] = useState(false);
  const [showCreate,setShowCreate] = useState(false);
  const [notice,setNotice] = useState("");
  const [campaigns,setCampaigns] = useState([
    {name:"December Enrollment Drive",objective:"Conversions",budget:100000,status:"Active"},
    {name:"AI Career Awareness",objective:"Brand awareness",budget:65000,status:"Active"},
    {name:"Early Bird Retargeting",objective:"Lead generation",budget:40000,status:"Paused"},
  ]);

  const total = channels.reduce((s,c)=>s+c.budget,0);
  const allocation = channels.map(c=>({...c,share:total?c.budget/total*100:0}));
  const valid = total === budget;

  const estimatedConversions = useMemo(
    ()=>Math.round(channels.reduce((s,c)=>s+c.budget*c.efficiency/100,0)),
    [channels]
  );
  const estimatedContribution = useMemo(
    ()=>channels.reduce((s,c)=>s+c.budget*c.efficiency*1.7,0),
    [channels]
  );

  function updateBudget(index:number,value:number) {
    setChannels(old=>old.map((c,i)=>i===index?{...c,budget:value}:c));
    setOptimized(false);
  }

  function distributeBudget() {
    const weights = [0.32,0.25,0.18,0.15,0.10];
    setChannels(old=>old.map((c,i)=>({...c,budget:Math.round(budget*weights[i]/100)*100})));
    setOptimized(false);
    setNotice("Illustrative channel allocation distributed.");
  }

  function optimize() {
    const weights = [0.18,0.14,0.30,0.23,0.15];
    setChannels(old=>old.map((c,i)=>({...c,budget:Math.round(budget*weights[i]/100)*100})));
    setOptimized(true);
    setNotice("Demo allocation scenario generated. Connect the backend optimizer for real results.");
  }

  function createCampaign() {
    if(!campaignName.trim()) {setNotice("Please enter a campaign name.");return;}
    setCampaigns(old=>[{name:campaignName,objective,budget,status:"Draft"},...old]);
    setShowCreate(false);
    setNotice("Campaign draft created.");
  }

  return (
    <PageContainer>
      <PageHeading eyebrow="MARKETING / PERFORMANCE ENGINE" title="Campaign Studio" description="Design campaigns, explore budget allocation and simulate growth scenarios."
        action={<button onClick={()=>setShowCreate(true)} className="flex h-10 items-center gap-2 rounded-xl bg-[#12334c] px-4 text-xs font-bold text-white shadow-sm transition hover:-translate-y-0.5 hover:bg-teal-800"><Plus size={15}/> Create campaign</button>}
      />

      <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-[11px] leading-5 text-amber-800">
        <b>Simulation environment:</b> Channel efficiencies and forecast outputs are illustrative. This is not the team's production optimizer or a guarantee of campaign performance.
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Campaigns" value={String(campaigns.length)} change="Workspace" icon={Megaphone}/>
        <MetricCard label="Total budget" value={`₹${(budget/1000).toFixed(0)}K`} change="Configurable" icon={IndianRupee} tint="blue"/>
        <MetricCard label="Estimated conversions" value={estimatedConversions.toLocaleString("en-IN")} change="Scenario estimate" icon={Users} tint="violet"/>
        <MetricCard label="Estimated contribution" value={`₹${(estimatedContribution/100000).toFixed(2)}L`} change="Scenario estimate" icon={TrendingUp} tint="amber"/>
      </div>

      <div className="grid gap-5 xl:grid-cols-[1.5fr_1fr]">
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div><div className="flex items-center gap-2"><SlidersHorizontal size={16} className="text-teal-700"/><h3 className="text-sm font-bold text-[#17324d]">Budget allocation engine</h3></div><p className="mt-1 text-[11px] text-slate-400">Adjust individual channel allocations.</p></div>
            <button onClick={()=>{setChannels(initialChannels);setBudget(100000);setOptimized(false)}} className="flex items-center gap-1.5 text-[10px] font-semibold text-slate-500 hover:text-teal-700"><RotateCcw size={13}/> Reset</button>
          </div>

          <div className="mt-6 rounded-xl bg-[#f5f8fc] p-4">
            <div className="flex justify-between"><label className="text-[11px] font-semibold text-slate-600">Total campaign budget</label><span className="text-sm font-extrabold text-[#17324d]">₹{budget.toLocaleString("en-IN")}</span></div>
            <input type="range" min="25000" max="500000" step="5000" value={budget} onChange={e=>{setBudget(Number(e.target.value));setOptimized(false)}} className="mt-4 w-full accent-teal-600"/>
            <div className="mt-1 flex justify-between text-[9px] text-slate-400"><span>₹25,000</span><span>₹5,00,000</span></div>
          </div>

          <div className="mt-6 space-y-6">
            {channels.map((c,i)=><div key={c.name}>
              <div className="mb-2 flex items-center justify-between gap-3">
                <div className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full" style={{background:c.color}}/><span className="text-xs font-semibold text-slate-700">{c.name}</span></div>
                <span className="text-xs font-bold text-[#17324d]">₹{c.budget.toLocaleString("en-IN")}</span>
              </div>
              <input aria-label={`${c.name} budget`} type="range" min="0" max={budget} step="1000" value={Math.min(c.budget,budget)} onChange={e=>updateBudget(i,Number(e.target.value))} className="w-full accent-teal-600"/>
              <div className="mt-1 flex justify-between text-[9px] text-slate-400"><span>{(total ? c.budget / total * 100 : 0).toFixed(1)}% allocation</span><span>Demo efficiency index: {c.efficiency.toFixed(1)}x</span></div>
            </div>)}
          </div>

          <div className={`mt-6 flex items-center justify-between rounded-xl p-3 text-xs ${valid?"bg-emerald-50 text-emerald-800":"bg-amber-50 text-amber-800"}`}>
            <div className="flex items-center gap-2">{valid?<CheckCircle2 size={16}/>:<AlertTriangle size={16}/>}<span className="font-semibold">{valid?"Budget allocation balanced":`Allocation differs by ₹${Math.abs(budget-total).toLocaleString("en-IN")}`}</span></div>
            <span className="font-bold">₹{total.toLocaleString("en-IN")} / ₹{budget.toLocaleString("en-IN")}</span>
          </div>

          <div className="mt-5 flex flex-wrap gap-2">
            <button onClick={distributeBudget} className="flex flex-1 items-center justify-center gap-2 rounded-xl border border-slate-200 py-3 text-xs font-bold text-slate-600 transition hover:bg-slate-50"><SlidersHorizontal size={15}/> Auto distribute</button>
            <button onClick={optimize} className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-teal-700 to-emerald-600 py-3 text-xs font-bold text-white shadow-md shadow-teal-700/15 transition hover:-translate-y-0.5 hover:shadow-lg"><Sparkles size={15}/> Run demo optimizer</button>
          </div>
          {optimized&&<motion.div initial={{opacity:0,y:8}} animate={{opacity:1,y:0}} className="mt-4 rounded-xl border border-teal-100 bg-teal-50 p-3 text-[11px] leading-5 text-teal-800"><b>Demo scenario generated.</b> This allocation uses illustrative channel weights. Actual optimization will use the team's OR-Tools backend and its constraints.</motion.div>}
        </section>

        <div className="space-y-5">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:p-6">
            <h3 className="text-sm font-bold text-[#17324d]">Channel allocation mix</h3><p className="mt-1 text-[11px] text-slate-400">Current budget distribution</p>
            <div className="mt-4 h-[220px]">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart><Pie data={allocation} dataKey="budget" nameKey="name" cx="50%" cy="50%" innerRadius={62} outerRadius={91} paddingAngle={4} stroke="none">{allocation.map((c,i)=><Cell key={c.name} fill={colors[i]}/>)}</Pie><Tooltip formatter={(v)=>`₹${Number(v).toLocaleString("en-IN")}`}/></PieChart>
              </ResponsiveContainer>
            </div>
            <div className="space-y-3">{allocation.map((c,i)=><div key={c.name} className="flex items-center justify-between text-[10px]"><span className="flex items-center gap-2 text-slate-600"><span className="h-2 w-2 rounded-full" style={{background:colors[i]}}/>{c.name}</span><b className="text-slate-800">{c.share.toFixed(1)}%</b></div>)}</div>
          </section>

          <section className="rounded-2xl border border-teal-100 bg-gradient-to-br from-[#e9f8f4] via-white to-[#eff4ff] p-5">
            <div className="flex items-center gap-2 text-teal-800"><WandSparkles size={16}/><span className="text-[10px] font-extrabold tracking-wider">CAMPAIGN INTELLIGENCE</span></div>
            <h3 className="mt-4 text-base font-extrabold text-[#17324d]">Make every rupee work harder.</h3>
            <p className="mt-2 text-[11px] leading-5 text-slate-600">Explore alternative channel mixes, compare scenarios and validate budget constraints before activation.</p>
            <div className="mt-4 rounded-xl border border-white bg-white/80 p-3"><p className="text-[10px] font-bold text-slate-700">Current allocation</p><p className="mt-1 text-[10px] text-slate-500">{valid?"Budget fully allocated.":"Allocation needs balancing before activation."}</p></div>
          </section>
        </div>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="text-sm font-bold text-[#17324d]">Campaign portfolio</h3><p className="mt-1 text-[11px] text-slate-400">Your workspace campaign records</p></div><span className="rounded-lg bg-slate-100 px-3 py-2 text-[10px] font-semibold text-slate-500">{campaigns.length} campaigns</span></div>
        <div className="mt-5 overflow-x-auto">
          <table className="w-full min-w-[560px] text-left">
            <thead className="text-[9px] font-bold uppercase tracking-wider text-slate-400"><tr><th className="pb-3">Campaign</th><th className="pb-3">Objective</th><th className="pb-3">Budget</th><th className="pb-3">Status</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{campaigns.map(c=><tr key={c.name}><td className="py-4 text-xs font-bold text-[#17324d]">{c.name}</td><td className="py-4 text-xs text-slate-500">{c.objective}</td><td className="py-4 text-xs font-semibold text-slate-700">₹{c.budget.toLocaleString("en-IN")}</td><td className="py-4"><span className={`rounded-full px-2.5 py-1 text-[10px] font-bold ${c.status==="Active"?"bg-emerald-50 text-emerald-700":c.status==="Draft"?"bg-blue-50 text-blue-700":"bg-slate-100 text-slate-600"}`}>{c.status}</span></td></tr>)}</tbody>
          </table>
        </div>
      </section>

      <AnimatePresence>{showCreate&&<motion.div initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} className="fixed inset-0 z-[70] flex items-center justify-center bg-slate-950/35 p-4 backdrop-blur-sm" onClick={()=>setShowCreate(false)}><motion.div initial={{opacity:0,y:20,scale:.97}} animate={{opacity:1,y:0,scale:1}} exit={{opacity:0,y:12}} onClick={e=>e.stopPropagation()} className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl"><div className="flex items-center justify-between"><h3 className="text-lg font-extrabold text-[#17324d]">Create campaign</h3><button onClick={()=>setShowCreate(false)} className="rounded-lg p-2 hover:bg-slate-100"><X size={18}/></button></div><label className="mt-6 block text-xs font-semibold text-slate-600">Campaign name</label><input value={campaignName} onChange={e=>setCampaignName(e.target.value)} className="mt-2 h-11 w-full rounded-xl border border-slate-200 px-3 text-sm outline-none focus:border-teal-500"/><label className="mt-5 block text-xs font-semibold text-slate-600">Objective</label><select value={objective} onChange={e=>setObjective(e.target.value)} className="mt-2 h-11 w-full rounded-xl border border-slate-200 px-3 text-sm outline-none"><option>Conversions</option><option>Lead generation</option><option>Brand awareness</option><option>Retention</option></select><label className="mt-5 block text-xs font-semibold text-slate-600">Campaign budget (₹)</label><input type="number" min="1000" value={budget} onChange={e=>setBudget(Math.max(1000,Number(e.target.value)||1000))} className="mt-2 h-11 w-full rounded-xl border border-slate-200 px-3 text-sm outline-none focus:border-teal-500"/><button onClick={createCampaign} className="mt-6 w-full rounded-xl bg-[#12334c] py-3 text-xs font-bold text-white transition hover:bg-teal-800">Create draft campaign</button></motion.div></motion.div>}</AnimatePresence>

      <AnimatePresence>{notice&&<motion.div initial={{opacity:0,y:15}} animate={{opacity:1,y:0}} exit={{opacity:0}} className="fixed bottom-5 right-5 z-[80] max-w-sm rounded-xl bg-[#12334c] px-4 py-3 text-[11px] font-semibold text-white shadow-xl">{notice}<button onClick={()=>setNotice("")} className="ml-3 text-teal-200">Dismiss</button></motion.div>}</AnimatePresence>
      <footer className="pb-4 text-center text-[10px] text-slate-400">GrowthPilot X · Illustrative campaign simulation · Production optimizer integration pending</footer>
    </PageContainer>
  );
}

