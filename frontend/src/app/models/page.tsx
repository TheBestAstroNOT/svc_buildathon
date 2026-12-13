"use client";

import { useEffect, useState } from "react";
import {
  BrainCircuit, Activity, ShieldCheck, Target,
  ChartNoAxesCombined, RefreshCw, Database,
  GitBranch, Info, Sparkles, Layers, Microscope,
  Gauge, Clock3
} from "lucide-react";
import { PageContainer, PageHeading } from "@/components/dashboard/shared";

type ModelMetrics = {
  model_version?: string;
  prediction_mode?: string;
  validation_domain?: string;
  roc_auc?: number;
  precision?: number;
  recall?: number;
  f1_score?: number;
  accuracy?: number;
  feature_importance?: { feature: string; importance: number }[];
  calibration?: { predicted: number; observed: number }[];
  status?: string;
};

const metricDefinitions = [
  {key:"roc_auc",label:"ROC-AUC",description:"Model discrimination",icon:Target},
  {key:"precision",label:"Precision",description:"Positive prediction reliability",icon:ShieldCheck},
  {key:"recall",label:"Recall",description:"Positive cases identified",icon:Activity},
  {key:"f1_score",label:"F1 Score",description:"Precision-recall balance",icon:Gauge},
] as const;

function formatMetric(value:number|undefined) {
  if(value===undefined || !Number.isFinite(value)) return "—";
  return `${(value*100).toFixed(1)}%`;
}

function EmptyState({title,description}:{title:string;description:string}) {
  return (
    <div className="flex min-h-[190px] flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50 px-5 py-8 text-center">
      <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-white text-slate-400 shadow-sm">
        <Database size={20}/>
      </div>
      <p className="mt-3 text-xs font-bold text-slate-700">{title}</p>
      <p className="mt-2 max-w-sm text-[10px] leading-5 text-slate-400">{description}</p>
      <span className="mt-3 rounded-full bg-amber-50 px-3 py-1 text-[9px] font-bold text-amber-700">Awaiting model integration</span>
    </div>
  );
}

export default function ModelIntelligence() {
  const [metrics,setMetrics] = useState<ModelMetrics|null>(null);
  const [loading,setLoading] = useState(true);
  const [apiStatus,setApiStatus] = useState("Checking backend");
  const [lastChecked,setLastChecked] = useState("Not checked");

  async function loadMetrics() {
    setLoading(true);
    try {
      const response=await fetch("/api/models/metrics",{cache:"no-store"});
      if(!response.ok) throw new Error("Metrics endpoint unavailable");
      const result=await response.json();
      setMetrics(result as ModelMetrics);
      setApiStatus("Endpoint responding");
    } catch {
      setMetrics(null);
      setApiStatus("Integration pending");
    } finally {
      setLastChecked(new Date().toLocaleTimeString());
      setLoading(false);
    }
  }

  useEffect(()=>{
    loadMetrics();
  },[]);

  return (
    <PageContainer>
      <PageHeading
        eyebrow="PREDICTIVE INTELLIGENCE / EXPLAINABLE MACHINE LEARNING"
        title="Model Intelligence"
        description="Monitor predictive performance, understand model decisions and inspect validation evidence."
        action={
          <button onClick={loadMetrics} disabled={loading}
            className="flex h-10 items-center gap-2 rounded-xl bg-[#12334c] px-4 text-xs font-bold text-white shadow-sm transition hover:-translate-y-0.5 hover:bg-teal-800 disabled:opacity-50">
            <RefreshCw size={14} className={loading?"animate-spin":""}/>
            Refresh model data
          </button>
        }
      />

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3">
        <div className="flex items-start gap-2">
          <Info size={15} className="mt-0.5 shrink-0 text-amber-700"/>
          <p className="text-[11px] leading-5 text-amber-800">
            <b>Model integration pending:</b> Actual performance metrics, SHAP explanations and calibration results will appear after the trained model is connected. No fabricated results are displayed.
          </p>
        </div>
        <span className="rounded-full bg-white px-3 py-1 text-[9px] font-bold text-amber-800">Evidence-first reporting</span>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-violet-50 text-violet-700">
              <BrainCircuit size={22}/>
            </div>
            <div>
              <h3 className="text-sm font-bold text-[#17324d]">Predictive model registry</h3>
              <p className="mt-1 text-[10px] text-slate-400">Model identity, prediction mode and evaluation provenance.</p>
            </div>
          </div>
          <span className={`rounded-full px-3 py-1.5 text-[10px] font-bold ${metrics?"bg-emerald-50 text-emerald-700":"bg-amber-50 text-amber-700"}`}>
            {metrics?.status||"Awaiting trained model"}
          </span>
        </div>

        <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {[
            {label:"Model version",value:metrics?.model_version||"Not connected",icon:GitBranch},
            {label:"Prediction mode",value:metrics?.prediction_mode||"Not reported",icon:BrainCircuit},
            {label:"Validation domain",value:metrics?.validation_domain||"Not reported",icon:ShieldCheck},
            {label:"API connection",value:apiStatus,icon:Activity},
          ].map(item=>(
            <div key={item.label} className="rounded-xl border border-slate-100 bg-slate-50 p-4">
              <div className="flex items-center gap-2 text-slate-400">
                <item.icon size={14}/>
                <span className="text-[10px] font-semibold">{item.label}</span>
              </div>
              <p className="mt-3 break-words text-sm font-bold text-[#17324d]">{item.value}</p>
            </div>
          ))}
        </div>
        <p className="mt-4 text-[10px] text-slate-400">Last checked: {lastChecked}</p>
      </section>

      <section>
        <div className="mb-4">
          <h3 className="text-sm font-bold text-[#17324d]">Model evaluation metrics</h3>
          <p className="mt-1 text-[10px] text-slate-400">Validation results populated from the connected ML pipeline.</p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {metricDefinitions.map(m=>(
            <div key={m.key} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:-translate-y-1 hover:shadow-md">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-500">{m.label}</span>
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-50 text-blue-700">
                  <m.icon size={17}/>
                </div>
              </div>
              <p className="mt-4 text-3xl font-extrabold text-[#17324d]">{formatMetric(metrics?.[m.key])}</p>
              <p className="mt-2 text-[10px] text-slate-400">{m.description}</p>
            </div>
          ))}
        </div>
      </section>

      <div className="grid gap-5 xl:grid-cols-2">
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:p-6">
          <div className="flex items-center gap-2">
            <Layers size={17} className="text-violet-700"/>
            <div>
              <h3 className="text-sm font-bold text-[#17324d]">Explainable AI · SHAP</h3>
              <p className="mt-1 text-[10px] text-slate-400">Global feature contribution analysis</p>
            </div>
          </div>
          {metrics?.feature_importance?.length ? (
            <div className="mt-6 space-y-4">
              {metrics.feature_importance.map(item=>(
                <div key={item.feature}>
                  <div className="mb-2 flex justify-between gap-3">
                    <span className="text-xs font-semibold text-slate-600">{item.feature}</span>
                    <span className="text-xs font-bold text-slate-700">{item.importance.toFixed(4)}</span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                    <div className="h-full rounded-full bg-violet-500" style={{width:`${Math.min(100,Math.abs(item.importance)*100)}%`}}/>
                  </div>
                </div>
              ))}
            </div>
          ):(
            <div className="mt-5">
              <EmptyState title="Feature contributions unavailable" description="Connect Ankush's SHAP output to populate feature importance using the actual explanation scale."/>
            </div>
          )}
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:p-6">
          <div className="flex items-center gap-2">
            <Microscope size={17} className="text-teal-700"/>
            <div>
              <h3 className="text-sm font-bold text-[#17324d]">Individual prediction explanation</h3>
              <p className="mt-1 text-[10px] text-slate-400">Understand why a lead received its prediction.</p>
            </div>
          </div>
          <div className="mt-5">
            <EmptyState title="Select a lead to inspect" description="Individual explanations will connect to the lead explanation endpoint and display actual feature contributions."/>
          </div>
        </section>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:p-6">
        <div className="flex items-center gap-2">
          <ChartNoAxesCombined size={17} className="text-blue-700"/>
          <div>
            <h3 className="text-sm font-bold text-[#17324d]">Probability calibration</h3>
            <p className="mt-1 text-[10px] text-slate-400">Predicted versus observed conversion outcomes.</p>
          </div>
        </div>
        {metrics?.calibration?.length ? (
          <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {metrics.calibration.map((point,i)=>(
              <div key={i} className="rounded-xl bg-slate-50 p-4">
                <p className="text-[10px] text-slate-400">Calibration group {i+1}</p>
                <p className="mt-2 text-sm font-bold text-[#17324d]">Predicted: {formatMetric(point.predicted)}</p>
                <p className="mt-1 text-xs text-teal-700">Observed: {formatMetric(point.observed)}</p>
              </div>
            ))}
          </div>
        ):(
          <div className="mt-5">
            <EmptyState title="Calibration data not connected" description="The reliability curve will be added when predicted-versus-observed calibration bins are returned by the evaluation pipeline."/>
          </div>
        )}
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm md:p-6">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold text-[#17324d]">Model intelligence capabilities</h3>
            <p className="mt-1 text-[10px] text-slate-400">Prepared integration areas for the ML pipeline.</p>
          </div>
          <Sparkles size={18} className="text-teal-700"/>
        </div>
        <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {[
            {name:"Global feature importance",description:"Understand which features influence predictions across the evaluation dataset.",icon:Layers},
            {name:"Individual lead explanation",description:"Inspect feature contributions for a specific lead.",icon:Microscope},
            {name:"Calibration reliability",description:"Compare predicted probabilities with observed outcomes.",icon:ChartNoAxesCombined},
            {name:"Model validation",description:"Review evaluation provenance and validation domain.",icon:ShieldCheck},
            {name:"Prediction monitoring",description:"Track model versions and prediction modes.",icon:Activity},
            {name:"Model governance",description:"Distinguish heuristic scores, propensity and causal uplift.",icon:Database},
          ].map(s=>(
            <div key={s.name} className="rounded-xl border border-slate-100 p-4 transition hover:border-teal-200 hover:bg-slate-50">
              <div className="flex items-center gap-2">
                <s.icon size={17} className="text-teal-700"/>
                <p className="text-xs font-bold text-[#17324d]">{s.name}</p>
              </div>
              <p className="mt-2 text-[10px] leading-5 text-slate-500">{s.description}</p>
              <div className="mt-4 flex items-center gap-1 text-[9px] font-bold text-amber-700">
                <Clock3 size={11}/> Integration pending
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-2xl border border-teal-100 bg-gradient-to-r from-[#e9f8f4] via-white to-[#eff4ff] p-5 md:p-6">
        <div className="flex items-center gap-2 text-teal-800">
          <ShieldCheck size={17}/>
          <span className="text-[10px] font-extrabold tracking-wider">MODEL GOVERNANCE</span>
        </div>
        <h3 className="mt-3 text-base font-extrabold text-[#17324d]">Predictions need evidence.</h3>
        <p className="mt-2 max-w-3xl text-[11px] leading-6 text-slate-600">
          GrowthPilot X distinguishes conversion propensity from causal uplift, heuristic priority scores from calibrated probabilities, and estimated scenarios from observed outcomes. Model version, validation domain and explanation provenance will accompany connected results.
        </p>
      </section>

      <footer className="pb-4 text-center text-[10px] text-slate-400">
        GrowthPilot X · Model Intelligence · Trained model integration pending
      </footer>
    </PageContainer>
  );
}
