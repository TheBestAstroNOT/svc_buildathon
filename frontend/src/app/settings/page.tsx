"use client";

import { useState } from "react";
import {
  Building2, SlidersHorizontal, BrainCircuit, Plug,
  Users, Bell, Save, Check, ShieldCheck, KeyRound,
  Mail, Globe, ChevronRight, Sparkles, Settings2,
  Database, RefreshCw, Lock, UserPlus
} from "lucide-react";
import { PageContainer, PageHeading } from "@/components/dashboard/shared";

const sections = [
  {id:"business",label:"Business profile",icon:Building2},
  {id:"marketing",label:"Marketing preferences",icon:SlidersHorizontal},
  {id:"ai",label:"AI configuration",icon:BrainCircuit},
  {id:"integrations",label:"Integrations",icon:Plug},
  {id:"team",label:"Team & access",icon:Users},
  {id:"notifications",label:"Notifications",icon:Bell},
];

function Toggle({value,onChange}:{value:boolean;onChange:(v:boolean)=>void}) {
  return (
    <button type="button" onClick={()=>onChange(!value)}
      aria-pressed={value}
      className={`relative h-6 w-11 shrink-0 rounded-full transition-colors duration-200 ${value?"bg-teal-600":"bg-slate-300"}`}>
      <span className={`absolute top-1 h-4 w-4 rounded-full bg-white shadow-sm transition-all duration-200 ${value?"left-6":"left-1"}`}/>
    </button>
  );
}

function Field({label,value,onChange,placeholder}:{label:string;value:string;onChange:(v:string)=>void;placeholder?:string}) {
  return (
    <label className="block">
      <span className="mb-2 block text-[11px] font-semibold text-slate-600">{label}</span>
      <input value={value} onChange={e=>onChange(e.target.value)} placeholder={placeholder}
        className="h-11 w-full rounded-xl border border-slate-200 bg-white px-3 text-xs text-slate-800 outline-none transition focus:border-teal-500 focus:ring-4 focus:ring-teal-500/10"/>
    </label>
  );
}

function Preference({title,description,value,onChange}:{title:string;description:string;value:boolean;onChange:(v:boolean)=>void}) {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-slate-100 py-4 last:border-0">
      <div>
        <p className="text-xs font-bold text-slate-700">{title}</p>
        <p className="mt-1 text-[10px] leading-5 text-slate-400">{description}</p>
      </div>
      <Toggle value={value} onChange={onChange}/>
    </div>
  );
}

export default function SettingsPage() {
  const [active,setActive]=useState("business");
  const [saved,setSaved]=useState(false);

  const [profile,setProfile]=useState({
    name:"SkillForge Academy",
    industry:"Online Education",
    website:"https://skillforge.example",
    email:"admin@skillforge.example",
    location:"India",
    currency:"INR (₹)",
    timezone:"Asia/Kolkata",
    description:"An online learning platform focused on technology and career development."
  });

  const [preferences,setPreferences]=useState({
    emailMarketing:true,
    leadAlerts:true,
    campaignReports:true,
    weeklyDigest:false,
    approvalRequired:true,
    smartRecommendations:true,
    modelMonitoring:true,
    automationAlerts:true,
    twoFactor:true,
    productUpdates:false,
  });

  const [aiSettings,setAiSettings]=useState({
    leadScoring:true,
    explainability:true,
    humanReview:true,
    modelMonitoring:true,
    predictionThreshold:"70",
    priorityThreshold:"75",
  });

  const [team,setTeam]=useState([
    {name:"Workspace Admin",email:"admin@skillforge.example",role:"Administrator",initials:"WA"},
    {name:"Marketing Team",email:"marketing@skillforge.example",role:"Editor",initials:"MT"},
    {name:"Analytics Team",email:"analytics@skillforge.example",role:"Analyst",initials:"AT"},
  ]);

  const [inviteEmail,setInviteEmail]=useState("");
  const [inviteMessage,setInviteMessage]=useState("");

  function updatePreference(key:keyof typeof preferences,value:boolean) {
    setPreferences(p=>({...p,[key]:value}));
    setSaved(false);
  }

  function updateAI(key:keyof typeof aiSettings,value:boolean|string) {
    setAiSettings(p=>({...p,[key]:value}));
    setSaved(false);
  }

  function updateProfile(key:keyof typeof profile,value:string) {
    setProfile(p=>({...p,[key]:value}));
    setSaved(false);
  }

  function saveSettings() {
    setSaved(true);
  }

  function inviteMember() {
    if(!inviteEmail.trim() || !inviteEmail.includes("@")) {
      setInviteMessage("Enter a valid email address.");
      return;
    }
    setTeam(t=>[...t,{name:inviteEmail.split("@")[0],email:inviteEmail,role:"Pending invitation",initials:inviteEmail.slice(0,2).toUpperCase()}]);
    setInviteEmail("");
    setInviteMessage("Demo invitation added to the workspace.");
  }

  const activeSection=sections.find(s=>s.id===active);

  return (
    <PageContainer>
      <PageHeading
        eyebrow="WORKSPACE CONTROL / CONFIGURATION"
        title="Business Settings"
        description="Manage your workspace, intelligence preferences, integrations and team access."
        action={
          <button onClick={saveSettings} className="flex h-10 items-center gap-2 rounded-xl bg-[#12334c] px-4 text-xs font-bold text-white shadow-sm transition hover:-translate-y-0.5 hover:bg-teal-800">
            {saved?<Check size={15}/>:<Save size={15}/>}
            {saved?"Changes saved":"Save changes"}
          </button>
        }
      />

      <div className="mb-5 flex items-center gap-2 rounded-xl border border-teal-100 bg-teal-50 px-4 py-3">
        <ShieldCheck size={16} className="shrink-0 text-teal-700"/>
        <p className="text-[10px] leading-5 text-teal-800">
          <b>Workspace configuration:</b> These settings currently operate in local demo mode. Persistent account and backend configuration will be connected during integration.
        </p>
      </div>

      <div className="grid items-start gap-5 lg:grid-cols-[245px_minmax(0,1fr)]">
        <aside className="rounded-2xl border border-slate-200 bg-white p-3 shadow-sm">
          <div className="px-3 pb-3 pt-2">
            <p className="text-[9px] font-extrabold tracking-[0.16em] text-slate-400">CONFIGURATION</p>
          </div>
          <div className="space-y-1">
            {sections.map(s=>(
              <button key={s.id} onClick={()=>{setActive(s.id);setSaved(false);}}
                className={`flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left text-xs font-semibold transition-all duration-200 ${active===s.id?"bg-teal-50 text-teal-800 shadow-sm":"text-slate-500 hover:bg-slate-50 hover:text-slate-800"}`}>
                <s.icon size={16}/>
                <span className="flex-1">{s.label}</span>
                {active===s.id&&<ChevronRight size={14}/>}
              </button>
            ))}
          </div>
          <div className="mt-5 rounded-xl bg-gradient-to-br from-[#e8f8f4] to-[#eff5ff] p-4">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-white text-teal-700 shadow-sm"><Sparkles size={17}/></div>
            <p className="mt-3 text-xs font-bold text-[#17324d]">GrowthPilot intelligence</p>
            <p className="mt-1 text-[10px] leading-5 text-slate-500">Configure the workspace that powers your growth engine.</p>
          </div>
        </aside>

        <main className="min-w-0 space-y-5">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:p-6">
            <div className="flex items-center gap-3 border-b border-slate-100 pb-5">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-50 text-teal-700">
                {activeSection&&<activeSection.icon size={19}/>}
              </div>
              <div>
                <h2 className="text-sm font-bold text-[#17324d]">{activeSection?.label}</h2>
                <p className="mt-1 text-[10px] text-slate-400">GrowthPilot X workspace configuration</p>
              </div>
            </div>

            {active==="business"&&(
              <div className="space-y-5 pt-5">
                <div className="flex flex-wrap items-center gap-4 rounded-xl bg-slate-50 p-4">
                  <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-teal-400 to-blue-500 text-xl font-extrabold text-white shadow-sm">S</div>
                  <div className="flex-1">
                    <p className="text-sm font-bold text-[#17324d]">{profile.name}</p>
                    <p className="mt-1 text-[10px] text-slate-400">Business workspace · Demo environment</p>
                  </div>
                  <span className="rounded-full bg-emerald-50 px-3 py-1 text-[9px] font-bold text-emerald-700">Active workspace</span>
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <Field label="Business name" value={profile.name} onChange={v=>updateProfile("name",v)}/>
                  <Field label="Industry" value={profile.industry} onChange={v=>updateProfile("industry",v)}/>
                  <Field label="Website" value={profile.website} onChange={v=>updateProfile("website",v)}/>
                  <Field label="Business email" value={profile.email} onChange={v=>updateProfile("email",v)}/>
                  <Field label="Country / region" value={profile.location} onChange={v=>updateProfile("location",v)}/>
                  <Field label="Reporting currency" value={profile.currency} onChange={v=>updateProfile("currency",v)}/>
                  <div className="sm:col-span-2"><Field label="Timezone" value={profile.timezone} onChange={v=>updateProfile("timezone",v)}/></div>
                </div>
                <label className="block">
                  <span className="mb-2 block text-[11px] font-semibold text-slate-600">Business description</span>
                  <textarea rows={3} value={profile.description} onChange={e=>updateProfile("description",e.target.value)} className="w-full resize-y rounded-xl border border-slate-200 bg-white p-3 text-xs text-slate-800 outline-none transition focus:border-teal-500 focus:ring-4 focus:ring-teal-500/10"/>
                </label>
              </div>
            )}

            {active==="marketing"&&(
              <div className="pt-3">
                <div className="mb-4 rounded-xl bg-blue-50 p-4">
                  <p className="text-xs font-bold text-blue-900">Campaign preferences</p>
                  <p className="mt-1 text-[10px] leading-5 text-blue-700">Set how GrowthPilot handles campaign recommendations and approval workflows.</p>
                </div>
                <Preference title="Require human approval" description="Require review before a proposed marketing action is executed." value={preferences.approvalRequired} onChange={v=>updatePreference("approvalRequired",v)}/>
                <Preference title="Smart recommendations" description="Enable AI-assisted suggestions for campaign optimization." value={preferences.smartRecommendations} onChange={v=>updatePreference("smartRecommendations",v)}/>
                <Preference title="Lead activity alerts" description="Receive alerts when important lead activity is detected." value={preferences.leadAlerts} onChange={v=>updatePreference("leadAlerts",v)}/>
                <Preference title="Campaign performance reports" description="Include campaign performance in workspace reporting." value={preferences.campaignReports} onChange={v=>updatePreference("campaignReports",v)}/>
                <Preference title="Email marketing updates" description="Enable marketing-related email notifications." value={preferences.emailMarketing} onChange={v=>updatePreference("emailMarketing",v)}/>
              </div>
            )}

            {active==="ai"&&(
              <div className="space-y-5 pt-5">
                <div className="rounded-xl border border-violet-100 bg-violet-50 p-4">
                  <div className="flex items-center gap-2 text-violet-800"><BrainCircuit size={17}/><p className="text-xs font-bold">Predictive intelligence configuration</p></div>
                  <p className="mt-2 text-[10px] leading-5 text-violet-700">These are proposed workspace preferences. They do not change the trained model until the backend integration is implemented.</p>
                </div>
                <Preference title="Lead scoring" description="Enable the lead scoring workflow when the model is connected." value={aiSettings.leadScoring} onChange={v=>updateAI("leadScoring",v)}/>
                <Preference title="Explainable AI" description="Make feature-level explanations available alongside predictions." value={aiSettings.explainability} onChange={v=>updateAI("explainability",v)}/>
                <Preference title="Human review" description="Keep human approval in the decision workflow." value={aiSettings.humanReview} onChange={v=>updateAI("humanReview",v)}/>
                <Preference title="Model monitoring" description="Prepare model evaluation and monitoring workflows." value={aiSettings.modelMonitoring} onChange={v=>updateAI("modelMonitoring",v)}/>
                <div className="grid gap-4 border-t border-slate-100 pt-5 sm:grid-cols-2">
                  <label><span className="mb-2 block text-[11px] font-semibold text-slate-600">Conversion propensity threshold (%)</span><input type="number" min="0" max="100" value={aiSettings.predictionThreshold} onChange={e=>updateAI("predictionThreshold",e.target.value)} className="h-11 w-full rounded-xl border border-slate-200 px-3 text-xs outline-none focus:border-teal-500"/></label>
                  <label><span className="mb-2 block text-[11px] font-semibold text-slate-600">Priority threshold</span><input type="number" min="0" max="100" value={aiSettings.priorityThreshold} onChange={e=>updateAI("priorityThreshold",e.target.value)} className="h-11 w-full rounded-xl border border-slate-200 px-3 text-xs outline-none focus:border-teal-500"/></label>
                </div>
                <p className="text-[10px] text-slate-400">Thresholds are configuration placeholders, not validated model settings.</p>
              </div>
            )}

            {active==="integrations"&&(
              <div className="space-y-3 pt-5">
                {[
                  {name:"FastAPI backend",description:"Application API and business intelligence services",icon:Database},
                  {name:"Supabase",description:"Workspace database and persistence",icon:Database},
                  {name:"Gemini AI",description:"Generative AI and knowledge assistant",icon:Sparkles},
                  {name:"Email service",description:"Communication and follow-up execution",icon:Mail},
                  {name:"Model service",description:"Lead scoring, evaluation and SHAP explanations",icon:BrainCircuit},
                ].map((item)=>(
                  <div key={item.name} className="flex items-center gap-3 rounded-xl border border-slate-100 p-4 transition hover:border-teal-200 hover:bg-slate-50">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-50 text-slate-500"><item.icon size={18}/></div>
                    <div className="min-w-0 flex-1"><p className="text-xs font-bold text-slate-700">{item.name}</p><p className="mt-1 text-[10px] text-slate-400">{item.description}</p></div>
                    <span className="rounded-full bg-amber-50 px-3 py-1.5 text-[9px] font-bold text-amber-700">Pending</span>
                  </div>
                ))}
                <div className="rounded-xl bg-slate-50 p-4 text-[10px] leading-5 text-slate-500">Integration status is informational until the backend health checks and provider credentials are connected.</div>
              </div>
            )}

            {active==="team"&&(
              <div className="space-y-5 pt-5">
                <div className="rounded-xl bg-slate-50 p-4">
                  <div className="flex items-center gap-2"><UserPlus size={16} className="text-teal-700"/><p className="text-xs font-bold text-slate-700">Invite a team member</p></div>
                  <div className="mt-3 flex flex-col gap-2 sm:flex-row">
                    <input value={inviteEmail} onChange={e=>setInviteEmail(e.target.value)} placeholder="name@company.com" className="h-10 min-w-0 flex-1 rounded-xl border border-slate-200 bg-white px-3 text-xs outline-none focus:border-teal-500"/>
                    <button onClick={inviteMember} className="h-10 rounded-xl bg-[#12334c] px-4 text-xs font-bold text-white transition hover:bg-teal-800">Add member</button>
                  </div>
                  {inviteMessage&&<p className="mt-2 text-[10px] text-teal-700">{inviteMessage}</p>}
                  <p className="mt-2 text-[9px] text-slate-400">Demo only. No actual invitation email is sent.</p>
                </div>
                <div className="space-y-2">
                  {team.map((member,i)=>(
                    <div key={member.email+i} className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-100 p-3">
                      <div className="flex h-10 w-10 items-center justify-center rounded-full bg-gradient-to-br from-teal-100 to-blue-100 text-xs font-extrabold text-teal-800">{member.initials}</div>
                      <div className="min-w-0 flex-1"><p className="text-xs font-bold text-slate-700">{member.name}</p><p className="mt-1 break-all text-[10px] text-slate-400">{member.email}</p></div>
                      <span className="rounded-full bg-slate-100 px-3 py-1.5 text-[9px] font-bold text-slate-600">{member.role}</span>
                    </div>
                  ))}
                </div>
                <div className="flex items-center gap-2 rounded-xl border border-slate-100 p-4 text-[10px] text-slate-500"><Lock size={14} className="text-teal-700"/> Role-based access control integration pending.</div>
              </div>
            )}

            {active==="notifications"&&(
              <div className="pt-3">
                <div className="mb-4 rounded-xl bg-blue-50 p-4">
                  <p className="text-xs font-bold text-blue-900">Notification centre</p>
                  <p className="mt-1 text-[10px] leading-5 text-blue-700">Choose which workspace events should generate notifications.</p>
                </div>
                <Preference title="Lead activity alerts" description="Important changes in lead activity and qualification." value={preferences.leadAlerts} onChange={v=>updatePreference("leadAlerts",v)}/>
                <Preference title="Campaign reports" description="Updates on campaign progress and performance." value={preferences.campaignReports} onChange={v=>updatePreference("campaignReports",v)}/>
                <Preference title="Weekly digest" description="A weekly summary of workspace activity." value={preferences.weeklyDigest} onChange={v=>updatePreference("weeklyDigest",v)}/>
                <Preference title="Automation alerts" description="Workflow execution, failures and pending approvals." value={preferences.automationAlerts} onChange={v=>updatePreference("automationAlerts",v)}/>
                <Preference title="Model monitoring alerts" description="Notifications for model monitoring and evaluation events." value={preferences.modelMonitoring} onChange={v=>updatePreference("modelMonitoring",v)}/>
                <Preference title="Product updates" description="Announcements about new GrowthPilot capabilities." value={preferences.productUpdates} onChange={v=>updatePreference("productUpdates",v)}/>
                <Preference title="Two-factor authentication" description="Preferred security setting for account access (backend setup pending)." value={preferences.twoFactor} onChange={v=>updatePreference("twoFactor",v)}/>
              </div>
            )}
          </section>

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <div>
              <p className="text-xs font-bold text-[#17324d]">Workspace configuration</p>
              <p className="mt-1 text-[10px] text-slate-400">{saved?"Your changes are saved in this page's current session.":"Remember to save your configuration."}</p>
            </div>
            <button onClick={saveSettings} className="flex h-10 items-center gap-2 rounded-xl bg-teal-600 px-5 text-xs font-bold text-white transition hover:-translate-y-0.5 hover:bg-teal-700">
              {saved?<Check size={15}/>:<Save size={15}/>}
              {saved?"Saved":"Save settings"}
            </button>
          </div>
        </main>
      </div>

      <footer className="pb-4 pt-2 text-center text-[10px] text-slate-400">GrowthPilot X · Business Settings · Demo configuration</footer>
    </PageContainer>
  );
}
