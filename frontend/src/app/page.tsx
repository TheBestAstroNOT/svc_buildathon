"use client";

import { useState } from "react";
import Link from "next/link";
import {
  Activity, Users, Target, TrendingUp, ArrowUpRight,
  Sparkles, CalendarDays, Download, Megaphone, Zap
} from "lucide-react";
import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, BarChart, Bar
} from "recharts";
import { PageContainer, PageHeading, MetricCard } from "@/components/dashboard/shared";

const data = [
  {month:"Jan",revenue:28,previous:21},{month:"Feb",revenue:34,previous:25},
  {month:"Mar",revenue:31,previous:27},{month:"Apr",revenue:43,previous:30},
  {month:"May",revenue:39,previous:32},{month:"Jun",revenue:51,previous:35},
  {month:"Jul",revenue:47,previous:37},{month:"Aug",revenue:62,previous:40},
  {month:"Sep",revenue:58,previous:43},{month:"Oct",revenue:70,previous:47},
  {month:"Nov",revenue:65,previous:50},{month:"Dec",revenue:82,previous:54},
];

const channels = [
  {name:"Organic",value:84},{name:"Paid ads",value:67},
  {name:"Referral",value:52},{name:"Email",value:43},{name:"Social",value:31}
];

export default function Dashboard() {
  const [period,setPeriod] = useState("12 months");

  return <PageContainer>
    <PageHeading eyebrow="BUSINESS PULSE / DEMO ENVIRONMENT" title="Good morning, team ✦" description="Your business at a glance. Discover what's working and where your next growth opportunity lies."
      action={<div className="flex gap-2"><button className="flex h-10 items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 text-xs font-semibold text-slate-600"><CalendarDays size={15}/> December 2026</button><button className="flex h-10 items-center gap-2 rounded-xl bg-[#12334c] px-4 text-xs font-bold text-white"><Download size={15}/> Export</button></div>}/>
    <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-[11px] text-amber-800"><b>Demo workspace:</b> All metrics and charts currently display illustrative sample data, not live business results.</div>

    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <MetricCard label="Total revenue" value="₹24.8L" change="+18.6%" icon={Activity}/>
      <MetricCard label="Active leads" value="12,486" change="+12.3%" icon={Users} tint="blue"/>
      <MetricCard label="Conversion rate" value="8.42%" change="+2.1%" icon={Target} tint="violet"/>
      <MetricCard label="Campaign ROI" value="4.8x" change="+0.6x" icon={TrendingUp} tint="amber"/>
    </div>

    <div className="grid gap-5 xl:grid-cols-[1.7fr_1fr]">
      <section className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm md:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="text-sm font-bold text-[#17324d]">Revenue performance</h3><p className="mt-1 text-[11px] text-slate-400">Current and previous period comparison</p></div><select value={period} onChange={e=>setPeriod(e.target.value)} className="rounded-lg border border-slate-200 px-3 py-2 text-xs outline-none"><option>12 months</option><option>6 months</option><option>30 days</option></select></div>
        <p className="mt-5 text-2xl font-extrabold text-[#17324d]">₹24,80,000 <span className="text-xs font-bold text-emerald-600">↑ 18.6%</span></p>
        <div className="mt-5 h-[270px]"><ResponsiveContainer width="100%" height="100%"><AreaChart data={data} margin={{top:10,right:8,left:-20,bottom:0}}><defs><linearGradient id="rev" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#0d9488" stopOpacity={.25}/><stop offset="100%" stopColor="#0d9488" stopOpacity={0}/></linearGradient></defs><CartesianGrid stroke="#edf1f5" vertical={false} strokeDasharray="3 5"/><XAxis dataKey="month" axisLine={false} tickLine={false} tick={{fontSize:10,fill:"#94a3b8"}}/><YAxis axisLine={false} tickLine={false} tick={{fontSize:10,fill:"#94a3b8"}} tickFormatter={v=>`₹${v}L`}/><Tooltip contentStyle={{borderRadius:12,border:"1px solid #e2e8f0",fontSize:11}}/><Area type="monotone" dataKey="previous" stroke="#cbd5e1" strokeDasharray="5 5" fill="transparent"/><Area type="monotone" dataKey="revenue" stroke="#0d9488" strokeWidth={2.5} fill="url(#rev)"/></AreaChart></ResponsiveContainer></div>
        <div className="mt-3 flex gap-5 text-[10px] text-slate-500"><span>● Current period</span><span className="text-slate-400">● Previous period</span></div>
      </section>

      <section className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm md:p-6">
        <h3 className="text-sm font-bold text-[#17324d]">Channel performance</h3><p className="mt-1 text-[11px] text-slate-400">Illustrative acquisition indicators</p>
        <div className="mt-7 space-y-5">{channels.map((c,i)=><div key={c.name}><div className="mb-2 flex justify-between text-[11px]"><span className="text-slate-600">{c.name}</span><b>{c.value}%</b></div><div className="h-2 overflow-hidden rounded-full bg-slate-100"><div className={`h-full rounded-full ${["bg-teal-500","bg-blue-500","bg-violet-500","bg-amber-500","bg-rose-400"][i]}`} style={{width:`${c.value}%`}}/></div></div>)}</div>
        <div className="mt-8 rounded-xl bg-teal-50 p-4"><div className="flex items-center gap-2 text-teal-800"><Sparkles size={15}/><b className="text-[11px]">Growth insight</b></div><p className="mt-2 text-[11px] leading-5 text-slate-600">Organic acquisition is the strongest channel in this illustrative dataset.</p></div>
      </section>
    </div>

    <div className="grid gap-5 xl:grid-cols-2">
      <section className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm md:p-6">
        <h3 className="text-sm font-bold text-[#17324d]">Your growth funnel</h3><p className="mt-1 text-[11px] text-slate-400">Illustrative customer journey</p>
        <div className="mt-6 grid grid-cols-4 gap-2">{[{n:"Visitors",v:"48,290",c:"bg-slate-300"},{n:"Leads",v:"12,486",c:"bg-blue-400"},{n:"Qualified",v:"4,820",c:"bg-violet-500"},{n:"Customers",v:"1,050",c:"bg-teal-500"}].map(x=><div key={x.n}><p className="text-[10px] text-slate-400">{x.n}</p><p className="mt-2 text-lg font-extrabold text-[#17324d]">{x.v}</p><div className="mt-3 h-2 rounded-full bg-slate-100"><div className={`h-full rounded-full ${x.c}`} style={{width:"75%"}}/></div></div>)}</div>
      </section>
      <section className="rounded-2xl border border-teal-100 bg-gradient-to-br from-[#e9f8f4] via-white to-[#f0f5ff] p-5 shadow-sm md:p-6">
        <div className="flex items-center gap-2 text-teal-800"><Sparkles size={16}/><span className="text-[10px] font-extrabold tracking-wider">AI GROWTH BRIEF</span></div>
        <h3 className="mt-4 text-lg font-extrabold text-[#17324d]">Turn lead intelligence into action.</h3>
        <p className="mt-2 text-xs leading-6 text-slate-600">Explore your pipeline, inspect lead quality and prioritize personalized follow-ups. Model-backed insights will appear when the ML service is integrated.</p>
        <Link href="/leads" className="mt-5 inline-flex items-center gap-2 rounded-xl bg-[#12334c] px-4 py-3 text-xs font-bold text-white transition hover:-translate-y-0.5 hover:bg-teal-800">Explore lead intelligence <ArrowUpRight size={15}/></Link>
      </section>
    </div>
    <footer className="pb-4 text-center text-[10px] text-slate-400">GrowthPilot X · SkillForge Academy · Demonstration data</footer>
  </PageContainer>;
}
