"use client";

import { useMemo, useState } from "react";
import { motion, AnimatePresence } from "motion/react";
import {
  Users, Target, Zap, Search, Filter, Download, Plus,
  ArrowUpRight, ArrowDownRight, X, Sparkles, Mail,
  Phone, CalendarDays, ChevronDown, SlidersHorizontal,
  BrainCircuit, CheckCircle2, Clock3, UserRound, Eye
} from "lucide-react";
import { PageContainer, PageHeading, MetricCard } from "@/components/dashboard/shared";

type Lead = {
  id: string; name: string; email: string; course: string;
  source: string; score: number; tier: string; status: string;
  last: string; probability: number;
};

const initialLeads: Lead[] = [
  {id:"LD-1042",name:"Aarav Sharma",email:"aarav@example.com",course:"Data Science Pro",source:"Organic",score:94,tier:"High",status:"Qualified",last:"12 min ago",probability:86},
  {id:"LD-1041",name:"Priya Kapoor",email:"priya@example.com",course:"AI & Machine Learning",source:"Referral",score:89,tier:"High",status:"Contacted",last:"28 min ago",probability:78},
  {id:"LD-1040",name:"Rohan Das",email:"rohan@example.com",course:"Full Stack Development",source:"Paid Ads",score:82,tier:"High",status:"New",last:"45 min ago",probability:72},
  {id:"LD-1039",name:"Ananya Mehta",email:"ananya@example.com",course:"Data Science Pro",source:"Social",score:68,tier:"Medium",status:"Contacted",last:"1 hour ago",probability:54},
  {id:"LD-1038",name:"Ishaan Verma",email:"ishaan@example.com",course:"Cybersecurity",source:"Organic",score:61,tier:"Medium",status:"New",last:"2 hours ago",probability:49},
  {id:"LD-1037",name:"Meera Iyer",email:"meera@example.com",course:"AI & Machine Learning",source:"Email",score:53,tier:"Medium",status:"Nurturing",last:"3 hours ago",probability:42},
  {id:"LD-1036",name:"Kabir Singh",email:"kabir@example.com",course:"Full Stack Development",source:"Paid Ads",score:31,tier:"Low",status:"Nurturing",last:"5 hours ago",probability:21},
  {id:"LD-1035",name:"Diya Nair",email:"diya@example.com",course:"Data Science Pro",source:"Social",score:24,tier:"Low",status:"New",last:"Yesterday",probability:14},
];

export default function LeadsPage() {
  const [leads, setLeads] = useState(initialLeads);
  const [query, setQuery] = useState("");
  const [tier, setTier] = useState("All");
  const [status, setStatus] = useState("All");
  const [selected, setSelected] = useState<Lead | null>(null);
  const [sort, setSort] = useState("score");
  const [notice, setNotice] = useState("");

  const filtered = useMemo(() => leads.filter(l =>
    (tier === "All" || l.tier === tier) &&
    (status === "All" || l.status === status) &&
    `${l.name} ${l.email} ${l.course} ${l.id}`.toLowerCase().includes(query.toLowerCase())
  ).sort((a,b) => sort === "score" ? b.score-a.score : a.name.localeCompare(b.name)), [leads,query,tier,status,sort]);

  const tierStyle = (value:string) => value === "High" ? "bg-emerald-50 text-emerald-700" : value === "Medium" ? "bg-amber-50 text-amber-700" : "bg-slate-100 text-slate-600";

  function exportCSV() {
    const header = "ID,Name,Email,Course,Source,Priority,Score,Conversion propensity";
    const rows = filtered.map(l => [l.id,l.name,l.email,l.course,l.source,l.tier,l.score,l.probability].join(","));
    const blob = new Blob([[header,...rows].join("\n")],{type:"text/csv"});
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a"); a.href=url; a.download="growthpilot-leads-demo.csv"; a.click(); URL.revokeObjectURL(url);
    setNotice("Lead demo data exported.");
  }

  function addLead() {
    const id = `LD-${1043 + leads.length - initialLeads.length}`;
    const newLead: Lead = {id,name:"New Demo Lead",email:"newlead@example.com",course:"Data Science Pro",source:"Organic",score:50,tier:"Medium",status:"New",last:"Just now",probability:38};
    setLeads([newLead,...leads]); setSelected(newLead); setNotice("A sample lead was added.");
  }

  return (
    <PageContainer>
      <PageHeading eyebrow="CUSTOMER INTELLIGENCE / LEAD ENGINE" title="Lead Intelligence" description="Understand your pipeline, explore lead quality and prioritize your next best action."
        action={<div className="flex gap-2">
          <button onClick={exportCSV} className="flex h-10 items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 text-xs font-semibold text-slate-600 shadow-sm transition hover:bg-slate-50"><Download size={15}/> Export</button>
          <button onClick={addLead} className="flex h-10 items-center gap-2 rounded-xl bg-[#12334c] px-4 text-xs font-bold text-white shadow-md transition hover:-translate-y-0.5 hover:bg-[#1b4963]"><Plus size={15}/> Add demo lead</button>
        </div>}
      />

      <div className="rounded-2xl border border-amber-200 bg-amber-50/80 px-4 py-3 text-[11px] leading-5 text-amber-800">
        <strong>Demonstration environment:</strong> All leads, priority scores and conversion propensity values on this page are illustrative sample data. They are not predictions from the team's trained model.
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Total leads" value="12,486" change="+12.3%" icon={Users} tint="blue"/>
        <MetricCard label="High priority" value="2,841" change="+8.4%" icon={Zap} tint="teal"/>
        <MetricCard label="Qualified leads" value="4,820" change="+16.2%" icon={Target} tint="violet"/>
        <MetricCard label="Avg. priority score" value="67.8" change="+4.6%" icon={BrainCircuit} tint="amber"/>
      </div>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-[1fr_300px]">
        <section className="min-w-0 rounded-2xl border border-slate-200/80 bg-white shadow-sm">
          <div className="flex flex-col justify-between gap-4 border-b border-slate-100 p-5 md:flex-row md:items-center">
            <div>
              <h3 className="text-sm font-bold text-[#17324d]">Lead explorer</h3>
              <p className="mt-1 text-[11px] text-slate-400">Search, filter and inspect your sample customer pipeline.</p>
            </div>
            <div className="relative">
              <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"/>
              <input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search leads..." className="h-10 w-full rounded-xl border border-slate-200 bg-slate-50 pl-9 pr-3 text-xs outline-none focus:border-teal-400 md:w-56"/>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 border-b border-slate-100 px-5 py-3">
            <SlidersHorizontal size={14} className="mr-1 text-slate-400"/>
            <span className="text-[10px] font-semibold text-slate-400">PRIORITY</span>
            {["All","High","Medium","Low"].map(v=><button key={v} onClick={()=>setTier(v)} className={`rounded-lg px-3 py-1.5 text-[10px] font-semibold transition ${tier===v?"bg-[#12334c] text-white":"bg-slate-100 text-slate-600 hover:bg-slate-200"}`}>{v}</button>)}
            <span className="ml-2 text-[10px] font-semibold text-slate-400">STATUS</span>
            <select value={status} onChange={e=>setStatus(e.target.value)} className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[10px] outline-none">
              <option>All</option><option>New</option><option>Contacted</option><option>Qualified</option><option>Nurturing</option>
            </select>
            <select value={sort} onChange={e=>setSort(e.target.value)} className="ml-auto rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[10px] outline-none">
              <option value="score">Sort: Priority score</option><option value="name">Sort: Name</option>
            </select>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px] text-left">
              <thead className="bg-slate-50/80 text-[9px] font-bold uppercase tracking-wider text-slate-400">
                <tr><th className="px-5 py-3">Lead</th><th className="px-3 py-3">Course interest</th><th className="px-3 py-3">Priority</th><th className="px-3 py-3">Score</th><th className="px-3 py-3">Propensity*</th><th className="px-3 py-3">Status</th><th className="px-4 py-3"></th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((lead,i)=><motion.tr layout key={lead.id} initial={{opacity:0,y:8}} animate={{opacity:1,y:0}} transition={{delay:i*.025}} onClick={()=>setSelected(lead)} className="cursor-pointer transition hover:bg-teal-50/40">
                  <td className="px-5 py-4"><div className="flex items-center gap-3"><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-teal-50 to-blue-100 text-[11px] font-extrabold text-teal-800">{lead.name.split(" ").map(n=>n[0]).join("")}</div><div><p className="text-xs font-bold text-[#17324d]">{lead.name}</p><p className="mt-1 text-[10px] text-slate-400">{lead.id} · {lead.source}</p></div></div></td>
                  <td className="px-3 py-4"><span className="text-[11px] text-slate-600">{lead.course}</span></td>
                  <td className="px-3 py-4"><span className={`rounded-full px-2.5 py-1 text-[10px] font-bold ${tierStyle(lead.tier)}`}>{lead.tier}</span></td>
                  <td className="px-3 py-4"><div className="flex items-center gap-2"><span className="text-xs font-bold text-[#17324d]">{lead.score}</span><div className="h-1.5 w-12 rounded-full bg-slate-100"><div className="h-1.5 rounded-full bg-teal-500" style={{width:`${lead.score}%`}}/></div></div></td>
                  <td className="px-3 py-4"><span className="text-xs font-semibold text-slate-700">{lead.probability}%</span></td>
                  <td className="px-3 py-4"><span className="rounded-full bg-blue-50 px-2.5 py-1 text-[10px] font-semibold text-blue-700">{lead.status}</span></td>
                  <td className="px-4 py-4"><button aria-label={`View ${lead.name}`} className="rounded-lg p-2 text-slate-400 hover:bg-slate-100 hover:text-teal-700"><Eye size={15}/></button></td>
                </motion.tr>)}
                {filtered.length===0&&<tr><td colSpan={7} className="p-10 text-center text-xs text-slate-400">No leads match your filters.</td></tr>}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-[10px] text-slate-400"><span>Showing {filtered.length} sample records</span><span>Click a lead to inspect its profile</span></div>
        </section>

        <aside className="space-y-5">
          <div className="rounded-2xl border border-[#d8ece8] bg-gradient-to-br from-[#e9f8f4] via-white to-[#f0f5ff] p-5">
            <div className="flex items-center gap-2 text-teal-800"><Sparkles size={16}/><span className="text-[10px] font-extrabold tracking-wider">INTELLIGENCE BRIEF</span></div>
            <h3 className="mt-4 text-[16px] font-extrabold leading-6 text-[#17324d]">Prioritize intent, not just volume.</h3>
            <p className="mt-2 text-[11px] leading-5 text-slate-600">A useful lead strategy combines customer engagement, fit and timing. Review high-priority leads first, then tailor follow-ups to their course interest.</p>
            <div className="mt-4 rounded-xl border border-white bg-white/80 p-3">
              <p className="text-[10px] font-bold text-slate-700">Suggested workflow</p>
              <p className="mt-1 text-[10px] leading-5 text-slate-500">Review high-priority leads → inspect model explanation → choose a relevant follow-up.</p>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="text-xs font-bold text-[#17324d]">Priority distribution</h3>
            <p className="mt-1 text-[10px] text-slate-400">Illustrative sample pipeline</p>
            <div className="mt-5 space-y-4">
              {[{name:"High priority",n:35,c:"bg-emerald-500"},{name:"Medium priority",n:43,c:"bg-amber-400"},{name:"Low priority",n:22,c:"bg-slate-300"}].map(x=><div key={x.name}><div className="mb-2 flex justify-between text-[10px]"><span className="text-slate-600">{x.name}</span><b className="text-slate-800">{x.n}%</b></div><div className="h-2 overflow-hidden rounded-full bg-slate-100"><motion.div initial={{width:0}} animate={{width:`${x.n}%`}} transition={{duration:.8,ease:"easeOut"}} className={`h-full rounded-full ${x.c}`}/></div></div>)}
            </div>
          </div>
        </aside>
      </div>

      <AnimatePresence>
        {selected&&<motion.div initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} className="fixed inset-0 z-[60] flex justify-end bg-slate-950/30 backdrop-blur-[2px]" onClick={()=>setSelected(null)}>
          <motion.div initial={{x:500}} animate={{x:0}} exit={{x:500}} transition={{type:"spring",damping:30,stiffness:250}} onClick={e=>e.stopPropagation()} className="h-full w-full max-w-[480px] overflow-y-auto bg-white p-6 shadow-2xl">
            <div className="flex items-center justify-between"><span className="text-[10px] font-bold tracking-[1.5px] text-teal-700">LEAD PROFILE / {selected.id}</span><button onClick={()=>setSelected(null)} className="rounded-lg p-2 hover:bg-slate-100"><X size={18}/></button></div>
            <div className="mt-8 flex items-center gap-4"><div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-teal-100 to-blue-100 text-xl font-extrabold text-teal-800">{selected.name.split(" ").map(n=>n[0]).join("")}</div><div><h2 className="text-xl font-extrabold text-[#17324d]">{selected.name}</h2><p className="mt-1 text-xs text-slate-500">{selected.course}</p><span className={`mt-2 inline-block rounded-full px-2.5 py-1 text-[10px] font-bold ${tierStyle(selected.tier)}`}>{selected.tier} priority</span></div></div>
            <div className="mt-7 grid grid-cols-2 gap-3"><div className="rounded-xl bg-slate-50 p-4"><p className="text-[10px] text-slate-400">Priority score</p><p className="mt-1 text-2xl font-extrabold text-[#17324d]">{selected.score}<span className="text-xs text-slate-400">/100</span></p></div><div className="rounded-xl bg-teal-50 p-4"><p className="text-[10px] text-teal-700">Demo propensity</p><p className="mt-1 text-2xl font-extrabold text-teal-800">{selected.probability}%</p></div></div>
            <div className="mt-7"><h3 className="text-xs font-bold text-[#17324d]">Contact information</h3><div className="mt-3 space-y-3 text-xs text-slate-600"><p className="flex items-center gap-3"><Mail size={15} className="text-slate-400"/>{selected.email}</p><p className="flex items-center gap-3"><Phone size={15} className="text-slate-400"/>Contact details not supplied</p><p className="flex items-center gap-3"><Clock3 size={15} className="text-slate-400"/>Last activity: {selected.last}</p></div></div>
            <div className="mt-7 rounded-xl border border-violet-100 bg-violet-50/60 p-4"><div className="flex items-center gap-2 text-violet-800"><BrainCircuit size={16}/><span className="text-xs font-bold">Model explanation</span></div><p className="mt-2 text-[11px] leading-5 text-slate-600">Actual SHAP contributions are not connected yet. This demo profile does not claim to explain a trained model prediction.</p><div className="mt-3 rounded-lg bg-white p-3 text-[10px] text-slate-500">Awaiting model explanation from the ML service.</div></div>
            <div className="mt-6 rounded-xl border border-teal-100 bg-teal-50/60 p-4"><div className="flex items-center gap-2 text-teal-800"><Sparkles size={16}/><span className="text-xs font-bold">Suggested next action</span></div><p className="mt-2 text-[11px] leading-5 text-slate-600">Review the lead's course interest and engagement history before selecting a personalized follow-up.</p></div>
            <button onClick={()=>{setNotice(`Demo follow-up prepared for ${selected.name}.`);setSelected(null)}} className="mt-6 flex w-full items-center justify-center gap-2 rounded-xl bg-[#12334c] py-3 text-xs font-bold text-white transition hover:bg-teal-800"><Sparkles size={15}/> Prepare demo follow-up</button>
          </motion.div>
        </motion.div>}
      </AnimatePresence>

      <AnimatePresence>{notice&&<motion.div initial={{opacity:0,y:20}} animate={{opacity:1,y:0}} exit={{opacity:0,y:10}} className="fixed bottom-5 right-5 z-[80] rounded-xl bg-[#12334c] px-4 py-3 text-xs font-semibold text-white shadow-xl">{notice}<button onClick={()=>setNotice("")} className="ml-4 text-teal-200">Dismiss</button></motion.div>}</AnimatePresence>

      <footer className="pb-5 text-center text-[10px] text-slate-400">GrowthPilot X · Sample lead data · Model integration pending</footer>
    </PageContainer>
  );
}
