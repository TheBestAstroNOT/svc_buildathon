"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion, AnimatePresence } from "motion/react";
import { useState } from "react";
import {
  Activity, LayoutDashboard, Users, Megaphone, BookOpen,
  Workflow, BrainCircuit, Settings2, CircleHelp, Bell,
  Search, ChevronDown, Menu, X, Sparkles, ArrowUpRight
} from "lucide-react";

const nav = [
  { label: "Growth Overview", href: "/", icon: LayoutDashboard },
  { label: "Lead Intelligence", href: "/leads", icon: Users },
  { label: "Campaign Studio", href: "/campaigns", icon: Megaphone },
  { label: "Content Planner", href: "/content", icon: BookOpen },
  { label: "Automation Hub", href: "/automation", icon: Workflow },
  { label: "Model Intelligence", href: "/models", icon: BrainCircuit },
];

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const current = nav.find(n => n.href === pathname);
  const title = current?.label || "Business Settings";

  const sidebar = (
    <div className="flex h-full flex-col bg-[#102c43] text-white">
      <div className="flex h-[76px] items-center gap-3 border-b border-white/10 px-6">
        <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-teal-300 to-emerald-400 text-[#102c43] shadow-lg shadow-teal-900/30">
          <Activity size={22} strokeWidth={2.7}/>
        </div>
        <div>
          <div className="text-[18px] font-extrabold tracking-tight">GrowthPilot <span className="text-teal-300">X</span></div>
          <div className="text-[9px] font-semibold tracking-[2px] text-slate-400">GROWTH INTELLIGENCE</div>
        </div>
      </div>

      <div className="px-4 pt-6">
        <div className="mb-3 px-3 text-[10px] font-bold tracking-[1.7px] text-slate-500">WORKSPACE</div>
        <button className="flex w-full items-center gap-3 rounded-xl border border-white/10 bg-white/[0.07] p-3 text-left transition hover:bg-white/[0.12]">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-teal-200 to-blue-300 font-bold text-[#102c43]">S</div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-xs font-bold">SkillForge Academy</div>
            <div className="mt-1 text-[10px] text-slate-400">Business workspace</div>
          </div>
          <ChevronDown size={14} className="text-slate-400"/>
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-4 pt-8">
        <div className="mb-3 px-3 text-[10px] font-bold tracking-[1.7px] text-slate-500">INTELLIGENCE</div>
        <div className="space-y-1">
          {nav.map(item => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link key={item.href} href={item.href} onClick={() => setMobileOpen(false)}
                className={`relative flex items-center gap-3 overflow-hidden rounded-xl px-3 py-3 text-[12px] font-semibold transition-all duration-200 ${active ? "bg-teal-300 text-[#102c43] shadow-lg shadow-teal-950/20" : "text-slate-300 hover:bg-white/[0.08] hover:text-white"}`}>
                {active && <motion.div layoutId="activeNav" className="absolute inset-0 rounded-xl bg-teal-300" transition={{ type: "spring", stiffness: 380, damping: 32 }}/>}
                <Icon size={18} className="relative z-10"/>
                <span className="relative z-10 flex-1">{item.label}</span>
                {active && <ArrowUpRight size={15} className="relative z-10"/>}
              </Link>
            );
          })}
        </div>

        <div className="mb-3 mt-9 px-3 text-[10px] font-bold tracking-[1.7px] text-slate-500">PREFERENCES</div>
        <Link href="/settings" className={`flex items-center gap-3 rounded-xl px-3 py-3 text-xs font-medium transition hover:bg-white/[0.08] ${pathname === "/settings" ? "bg-white/10 text-white" : "text-slate-300"}`}>
          <Settings2 size={18}/> Business Settings
        </Link>
        <button className="mt-1 flex w-full items-center gap-3 rounded-xl px-3 py-3 text-xs text-slate-300 transition hover:bg-white/[0.08]">
          <CircleHelp size={18}/> Help & support
        </button>
      </nav>

      <div className="mx-4 mb-4 rounded-2xl border border-white/10 bg-gradient-to-br from-[#1d4859] to-[#19364d] p-4">
        <div className="mb-3 flex h-8 w-8 items-center justify-center rounded-lg bg-teal-300/20 text-teal-200"><Sparkles size={17}/></div>
        <p className="text-xs font-bold">Your AI co-pilot</p>
        <p className="mt-1 text-[10px] leading-5 text-slate-300">Turn business intelligence into your next growth opportunity.</p>
        <Link href="/models" className="mt-3 inline-flex items-center gap-2 text-[10px] font-bold text-teal-200 hover:text-white">Explore intelligence <ArrowUpRight size={13}/></Link>
      </div>

      <div className="flex items-center gap-3 border-t border-white/10 px-5 py-4">
        <div className="flex h-9 w-9 items-center justify-center rounded-full bg-gradient-to-br from-orange-200 to-pink-300 text-xs font-extrabold text-slate-800">SF</div>
        <div className="flex-1">
          <p className="text-xs font-bold">Workspace Admin</p>
          <p className="text-[10px] text-slate-400">Administrator</p>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#f5f8fc] text-slate-800">
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-[258px] lg:block">{sidebar}</aside>

      <AnimatePresence>
        {mobileOpen && (
          <>
            <motion.button initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} onClick={() => setMobileOpen(false)} className="fixed inset-0 z-40 bg-slate-950/40 lg:hidden" aria-label="Close menu"/>
            <motion.aside initial={{x:-280}} animate={{x:0}} exit={{x:-280}} transition={{type:"spring", damping:27, stiffness:260}} className="fixed inset-y-0 left-0 z-50 w-[258px] lg:hidden">{sidebar}</motion.aside>
          </>
        )}
      </AnimatePresence>

      <div className="min-h-screen lg:pl-[258px]">
        <header className="sticky top-0 z-30 flex h-[76px] items-center justify-between border-b border-slate-200/80 bg-white/90 px-5 backdrop-blur-xl md:px-8">
          <div className="flex items-center gap-3">
            <button onClick={() => setMobileOpen(true)} className="rounded-lg p-2 hover:bg-slate-100 lg:hidden"><Menu size={20}/></button>
            <div>
              <div className="text-[10px] text-slate-400">SkillForge Academy / Workspace</div>
              <h1 className="mt-1 text-[15px] font-bold tracking-tight text-[#17324d]">{title}</h1>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <div className="relative hidden md:block">
              <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"/>
              <input placeholder="Search workspace..." className="h-10 w-52 rounded-xl border border-slate-200 bg-slate-50 pl-9 pr-3 text-xs outline-none transition focus:border-teal-400 focus:bg-white"/>
            </div>
            <button aria-label="Notifications" className="relative rounded-xl border border-slate-200 p-2.5 text-slate-500 transition hover:bg-slate-50">
              <Bell size={17}/><span className="absolute right-2 top-2 h-1.5 w-1.5 rounded-full bg-rose-500 ring-2 ring-white"/>
            </button>
            <div className="hidden h-8 w-px bg-slate-200 sm:block"/>
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-teal-100 text-xs font-extrabold text-teal-800">SF</div>
          </div>
        </header>

        <AnimatePresence mode="wait">
          <motion.main key={pathname} initial={{opacity:0,y:9}} animate={{opacity:1,y:0}} exit={{opacity:0,y:-5}} transition={{duration:0.22,ease:"easeOut"}}>
            {children}
          </motion.main>
        </AnimatePresence>
      </div>
    </div>
  );
}
