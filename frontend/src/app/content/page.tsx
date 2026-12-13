"use client";

import { useState } from "react";
import { motion, AnimatePresence } from "motion/react";
import {
  CalendarDays, Sparkles, Plus, Camera, Mail, Globe,
  FileText, Clock3, CheckCircle2, Copy, Trash2, Send,
  ChevronLeft, ChevronRight, WandSparkles, X, Hash,
  MessageSquare, Eye, PenLine
} from "lucide-react";
import { PageContainer, PageHeading } from "@/components/dashboard/shared";

type Post = {
  id:number;
  title:string;
  channel:string;
  date:string;
  status:string;
  content:string;
  objective:string;
};

const initialPosts:Post[] = [
  {id:1,title:"The future of Data Science",channel:"Instagram",date:"2026-12-13",status:"Scheduled",objective:"Engagement",content:"The future belongs to those who understand data. Discover how data science can transform your career. Explore our learning programs at SkillForge Academy. #DataScience #CareerGrowth"},
  {id:2,title:"AI career roadmap",channel:"LinkedIn",date:"2026-12-15",status:"Draft",objective:"Lead generation",content:"Artificial Intelligence is changing the way businesses operate. Are you ready to build the skills that matter? Explore a structured learning journey with SkillForge Academy."},
  {id:3,title:"December enrollment reminder",channel:"Email",date:"2026-12-18",status:"Scheduled",objective:"Conversions",content:"Your next learning milestone starts here. Explore our December enrollment opportunities and take the next step in your professional journey."},
  {id:4,title:"Full Stack learning journey",channel:"Instagram",date:"2026-12-21",status:"Draft",objective:"Engagement",content:"From frontend to backend, build the skills to create complete digital experiences. Start your Full Stack journey with SkillForge Academy."},
];

const channels = [
  {name:"Instagram",icon:Camera,color:"text-pink-600",bg:"bg-pink-50"},
  {name:"LinkedIn",icon:Globe,color:"text-blue-700",bg:"bg-blue-50"},
  {name:"Email",icon:Mail,color:"text-violet-700",bg:"bg-violet-50"},
  {name:"Website",icon:FileText,color:"text-teal-700",bg:"bg-teal-50"},
];

const dates = Array.from({length:31},(_,i)=>i+1);
const weekdays = ["Sun","Mon","Tue","Wed","Thu","Fri","Sat"];

export default function ContentPlanner() {
  const [posts,setPosts] = useState(initialPosts);
  const [title,setTitle] = useState("");
  const [channel,setChannel] = useState("Instagram");
  const [objective,setObjective] = useState("Engagement");
  const [tone,setTone] = useState("Professional");
  const [topic,setTopic] = useState("");
  const [draft,setDraft] = useState("");
  const [date,setDate] = useState("2026-12-24");
  const [selected,setSelected] = useState<Post|null>(null);
  const [filter,setFilter] = useState("All");
  const [notice,setNotice] = useState("");
  const [view,setView] = useState("Calendar");
  const [generated,setGenerated] = useState(false);

  const scheduled = posts.filter(p=>p.status==="Scheduled").length;
  const drafts = posts.filter(p=>p.status==="Draft").length;

  function generateDraft() {
    if(!topic.trim()) {setNotice("Enter a content topic first.");return;}
    const openings:Record<string,string> = {
      Professional:`Discover new possibilities in ${topic}.`,
      Friendly:`Ready to explore ${topic}? Let's make your next learning step count!`,
      Bold:`The next big opportunity starts with ${topic}. Are you ready?`,
      Educational:`What should you know about ${topic}? Let's break it down.`
    };
    const endings:Record<string,string> = {
      Engagement:"What do you think? Share your thoughts with us.",
      "Lead generation":"Explore learning opportunities with SkillForge Academy and take your next step.",
      Conversions:"Start your learning journey with SkillForge Academy today.",
      Awareness:"Follow SkillForge Academy for more insights and learning resources."
    };
    const hashtags = channel==="Instagram" ? "\n\n#SkillForgeAcademy #Learning #CareerGrowth #Upskilling" : "";
    setDraft(`${openings[tone]}\n\nAt SkillForge Academy, we believe that practical knowledge and continuous learning can open new doors. Explore ${topic} through a structured learning experience designed to help you build relevant skills.\n\n${endings[objective]}${hashtags}`);
    setGenerated(true);
    setNotice("A sample content draft has been created.");
  }

  function savePost(status:string) {
    if(!title.trim()||!draft.trim()) {setNotice("Add a title and create or enter content first.");return;}
    const post:Post={id:Date.now(),title,channel,date,status,objective,content:draft};
    setPosts(old=>[post,...old]);
    setTitle("");setTopic("");setDraft("");setGenerated(false);
    setNotice(status==="Scheduled"?"Content added to publishing calendar.":"Draft saved successfully.");
  }

  function copyDraft() {
    if(!draft) return;
    navigator.clipboard.writeText(draft).then(()=>setNotice("Content copied to clipboard.")).catch(()=>setNotice("Clipboard access unavailable."));
  }

  function removePost(id:number) {
    setPosts(old=>old.filter(p=>p.id!==id));
    setSelected(null);
    setNotice("Content item removed.");
  }

  const channelInfo = (name:string)=>channels.find(c=>c.name===name)||channels[0];

  return (
    <PageContainer>
      <PageHeading eyebrow="GENERATIVE MARKETING / CONTENT OPERATIONS" title="Content Planner" description="Create campaign-linked content, organize your publishing calendar and manage every draft in one place."
        action={<button onClick={()=>{setTitle("");setDraft("");setTopic("");document.getElementById("composer")?.scrollIntoView({behavior:"smooth"});}} className="flex h-10 items-center gap-2 rounded-xl bg-[#12334c] px-4 text-xs font-bold text-white shadow-sm transition hover:-translate-y-0.5 hover:bg-teal-800"><Plus size={15}/> Create content</button>}
      />

      <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-[11px] leading-5 text-amber-800">
        <b>Demo content studio:</b> Draft generation currently uses a local template. Gemini-powered generation and actual social publishing will be connected through the backend.
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          {label:"Total content pieces",value:posts.length,sub:"Workspace records",icon:FileText,tint:"text-blue-700 bg-blue-50"},
          {label:"Scheduled posts",value:scheduled,sub:"Publishing queue",icon:CalendarDays,tint:"text-teal-700 bg-teal-50"},
          {label:"Drafts in progress",value:drafts,sub:"Awaiting review",icon:PenLine,tint:"text-violet-700 bg-violet-50"},
          {label:"Channels connected",value:4,sub:"Demo workspace",icon:Globe,tint:"text-amber-700 bg-amber-50"}
        ].map((m,i)=><motion.div key={m.label} initial={{opacity:0,y:12}} animate={{opacity:1,y:0}} transition={{delay:i*.07}} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:-translate-y-1 hover:shadow-lg">
          <div className="flex items-center justify-between"><span className="text-xs text-slate-500">{m.label}</span><div className={`flex h-9 w-9 items-center justify-center rounded-xl ${m.tint}`}><m.icon size={18}/></div></div>
          <p className="mt-4 text-3xl font-extrabold text-[#17324d]">{m.value}</p>
          <p className="mt-1 text-[10px] text-slate-400">{m.sub}</p>
        </motion.div>)}
      </div>

      <div className="grid gap-5 xl:grid-cols-[1.2fr_0.8fr]">
        <section id="composer" className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:p-6">
          <div className="flex items-center gap-2"><div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-teal-100 to-blue-100 text-teal-800"><WandSparkles size={18}/></div><div><h3 className="text-sm font-bold text-[#17324d]">Content creation studio</h3><p className="text-[10px] text-slate-400">Compose and prepare your next campaign asset.</p></div></div>

          <div className="mt-6">
            <label className="text-[11px] font-semibold text-slate-600">Content topic</label>
            <input value={topic} onChange={e=>setTopic(e.target.value)} placeholder="e.g. AI skills for the future of work" className="mt-2 h-11 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 text-xs outline-none transition focus:border-teal-400 focus:bg-white"/>
          </div>

          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            <div><label className="text-[11px] font-semibold text-slate-600">Publishing channel</label><select value={channel} onChange={e=>setChannel(e.target.value)} className="mt-2 h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-xs outline-none">{channels.map(c=><option key={c.name}>{c.name}</option>)}</select></div>
            <div><label className="text-[11px] font-semibold text-slate-600">Campaign objective</label><select value={objective} onChange={e=>setObjective(e.target.value)} className="mt-2 h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-xs outline-none"><option>Engagement</option><option>Lead generation</option><option>Conversions</option><option>Awareness</option></select></div>
            <div><label className="text-[11px] font-semibold text-slate-600">Writing tone</label><select value={tone} onChange={e=>setTone(e.target.value)} className="mt-2 h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-xs outline-none"><option>Professional</option><option>Friendly</option><option>Bold</option><option>Educational</option></select></div>
            <div><label className="text-[11px] font-semibold text-slate-600">Publish date</label><input type="date" value={date} onChange={e=>setDate(e.target.value)} className="mt-2 h-10 w-full rounded-xl border border-slate-200 bg-white px-3 text-xs outline-none"/></div>
          </div>

          <div className="mt-5"><label className="text-[11px] font-semibold text-slate-600">Content title</label><input value={title} onChange={e=>setTitle(e.target.value)} placeholder="Give your content a compelling title..." className="mt-2 h-11 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 text-xs outline-none focus:border-teal-400"/></div>

          <div className="mt-5 flex items-center justify-between"><label className="text-[11px] font-semibold text-slate-600">Content draft</label><span className="text-[10px] text-slate-400">{draft.length} characters</span></div>
          <textarea value={draft} onChange={e=>{setDraft(e.target.value);setGenerated(false)}} rows={7} placeholder="Your content will appear here. You can also write or edit it yourself..." className="mt-2 w-full resize-y rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs leading-6 text-slate-700 outline-none transition focus:border-teal-400 focus:bg-white"/>

          <div className="mt-4 flex flex-wrap gap-2">
            <button onClick={generateDraft} className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-teal-700 to-emerald-600 py-3 text-xs font-bold text-white shadow-md shadow-teal-700/10 transition hover:-translate-y-0.5"><Sparkles size={15}/> Generate sample draft</button>
            <button onClick={copyDraft} disabled={!draft} className="flex items-center justify-center gap-2 rounded-xl border border-slate-200 px-4 py-3 text-xs font-semibold text-slate-600 transition hover:bg-slate-50 disabled:opacity-40"><Copy size={14}/> Copy</button>
          </div>

          <div className="mt-3 flex flex-wrap gap-2">
            <button onClick={()=>savePost("Draft")} className="flex-1 rounded-xl border border-slate-200 py-3 text-xs font-bold text-slate-600 transition hover:bg-slate-50">Save as draft</button>
            <button onClick={()=>savePost("Scheduled")} className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-[#12334c] py-3 text-xs font-bold text-white transition hover:bg-teal-800"><CalendarDays size={14}/> Add to calendar</button>
          </div>
          {generated&&<p className="mt-3 text-[10px] text-teal-700">Sample template generated. Review and edit before use.</p>}
        </section>

        <div className="space-y-5">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="text-sm font-bold text-[#17324d]">Channel workspace</h3><p className="mt-1 text-[10px] text-slate-400">Content formats available in your demo environment.</p>
            <div className="mt-5 space-y-3">{channels.map(c=><div key={c.name} className="flex items-center gap-3 rounded-xl border border-slate-100 p-3 transition hover:border-teal-200 hover:bg-slate-50"><div className={`flex h-10 w-10 items-center justify-center rounded-xl ${c.bg} ${c.color}`}><c.icon size={18}/></div><div className="flex-1"><p className="text-xs font-bold text-slate-700">{c.name}</p><p className="mt-1 text-[10px] text-slate-400">Content workspace</p></div><span className="rounded-full bg-amber-50 px-2 py-1 text-[9px] font-bold text-amber-700">Demo</span></div>)}</div>
          </section>

          <section className="rounded-2xl border border-teal-100 bg-gradient-to-br from-[#e8f8f4] via-white to-[#eff4ff] p-5">
            <div className="flex items-center gap-2 text-teal-800"><Sparkles size={16}/><span className="text-[10px] font-extrabold tracking-wider">CONTENT INTELLIGENCE</span></div>
            <h3 className="mt-4 text-base font-extrabold text-[#17324d]">Create with purpose.</h3>
            <p className="mt-2 text-[11px] leading-5 text-slate-600">Align every piece of content with a campaign objective. Tailor your messaging to the channel and the audience journey.</p>
            <div className="mt-4 rounded-xl border border-white bg-white/80 p-3"><p className="text-[10px] font-bold text-slate-700">Suggested workflow</p><p className="mt-1 text-[10px] leading-5 text-slate-500">Select a topic → define objective → prepare content → review → schedule.</p></div>
          </section>
        </div>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3"><div><h3 className="text-sm font-bold text-[#17324d]">Publishing calendar</h3><p className="mt-1 text-[10px] text-slate-400">December 2026 · Click a content item to inspect it.</p></div><div className="flex gap-2"><button onClick={()=>setView("Calendar")} className={`rounded-lg px-3 py-2 text-[10px] font-semibold ${view==="Calendar"?"bg-[#12334c] text-white":"bg-slate-100 text-slate-600"}`}>Calendar</button><button onClick={()=>setView("List")} className={`rounded-lg px-3 py-2 text-[10px] font-semibold ${view==="List"?"bg-[#12334c] text-white":"bg-slate-100 text-slate-600"}`}>List view</button></div></div>

        {view==="Calendar"?<div className="mt-6">
          <div className="grid grid-cols-7 gap-1">{weekdays.map(d=><div key={d} className="py-2 text-center text-[10px] font-bold text-slate-400">{d}</div>)}
            {Array.from({length:2},(_,i)=><div key={`blank-${i}`} className="min-h-[95px] rounded-lg bg-slate-50/40"/>)}
            {dates.map(day=>{
              const dayPosts=posts.filter(p=>Number(p.date.slice(8,10))===day);
              return <div key={day} className={`min-h-[95px] overflow-hidden rounded-lg border p-1.5 transition hover:border-teal-300 sm:p-2 ${day===13?"border-teal-300 bg-teal-50/40":"border-slate-100 bg-white"}`}>
                <span className={`text-[10px] font-bold ${day===13?"text-teal-700":"text-slate-500"}`}>{day}</span>
                <div className="mt-1 space-y-1">{dayPosts.map(p=><button key={p.id} onClick={()=>setSelected(p)} className="block w-full truncate rounded px-1 py-1 text-left text-[8px] font-semibold text-teal-800 bg-teal-50 hover:bg-teal-100 sm:text-[9px]">{p.title}</button>)}</div>
              </div>
            })}
          </div>
        </div>:<div className="mt-5 space-y-2">{posts.map(p=><button key={p.id} onClick={()=>setSelected(p)} className="flex w-full items-center justify-between gap-3 rounded-xl border border-slate-100 p-3 text-left transition hover:border-teal-200 hover:bg-slate-50"><div className="min-w-0"><p className="truncate text-xs font-bold text-slate-700">{p.title}</p><p className="mt-1 text-[10px] text-slate-400">{p.channel} · {p.date}</p></div><span className={`rounded-full px-2.5 py-1 text-[9px] font-bold ${p.status==="Scheduled"?"bg-emerald-50 text-emerald-700":"bg-blue-50 text-blue-700"}`}>{p.status}</span></button>)}</div>}
      </section>

      <AnimatePresence>{selected&&<motion.div initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} className="fixed inset-0 z-[70] flex justify-end bg-slate-950/30 backdrop-blur-sm" onClick={()=>setSelected(null)}><motion.div initial={{x:450}} animate={{x:0}} exit={{x:450}} transition={{type:"spring",damping:28}} onClick={e=>e.stopPropagation()} className="h-full w-full max-w-[440px] overflow-y-auto bg-white p-6 shadow-2xl"><div className="flex items-center justify-between"><span className="text-[10px] font-bold tracking-wider text-teal-700">CONTENT DETAILS</span><button onClick={()=>setSelected(null)} className="rounded-lg p-2 hover:bg-slate-100"><X size={17}/></button></div><h2 className="mt-7 text-xl font-extrabold text-[#17324d]">{selected.title}</h2><div className="mt-3 flex flex-wrap gap-2"><span className="rounded-full bg-teal-50 px-3 py-1 text-[10px] font-bold text-teal-700">{selected.channel}</span><span className="rounded-full bg-blue-50 px-3 py-1 text-[10px] font-bold text-blue-700">{selected.status}</span></div><p className="mt-5 text-[10px] text-slate-400">Scheduled date: {selected.date}</p><div className="mt-5 rounded-xl bg-slate-50 p-4 text-xs leading-7 text-slate-700">{selected.content}</div><div className="mt-6 flex gap-2"><button onClick={()=>{navigator.clipboard.writeText(selected.content).then(()=>setNotice("Content copied."));}} className="flex flex-1 items-center justify-center gap-2 rounded-xl border border-slate-200 py-3 text-xs font-bold text-slate-600"><Copy size={14}/> Copy content</button><button onClick={()=>removePost(selected.id)} className="flex items-center justify-center gap-2 rounded-xl border border-rose-100 px-4 py-3 text-xs font-bold text-rose-600 hover:bg-rose-50"><Trash2 size={14}/> Delete</button></div></motion.div></motion.div>}</AnimatePresence>

      <AnimatePresence>{notice&&<motion.div initial={{opacity:0,y:15}} animate={{opacity:1,y:0}} exit={{opacity:0}} className="fixed bottom-5 right-5 z-[90] rounded-xl bg-[#12334c] px-4 py-3 text-[11px] font-semibold text-white shadow-xl">{notice}<button onClick={()=>setNotice("")} className="ml-3 text-teal-200">Dismiss</button></motion.div>}</AnimatePresence>
      <footer className="pb-4 text-center text-[10px] text-slate-400">GrowthPilot X · Content workspace · Gemini and publishing integration pending</footer>
    </PageContainer>
  );
}


