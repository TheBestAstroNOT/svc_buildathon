import { ReactNode } from "react";

export function PageContainer({ children }: { children: ReactNode }) {
  return <div className="mx-auto max-w-[1550px] space-y-6 p-5 md:p-8">{children}</div>;
}

export function PageHeading({ eyebrow, title, description, action }: {
  eyebrow: string; title: string; description: string; action?: ReactNode;
}) {
  return (
    <div className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
      <div>
        <p className="mb-2 text-[10px] font-bold uppercase tracking-[1.8px] text-teal-700">{eyebrow}</p>
        <h2 className="text-2xl font-extrabold tracking-tight text-[#17324d] md:text-[30px]">{title}</h2>
        <p className="mt-1.5 text-sm text-slate-500">{description}</p>
      </div>
      {action}
    </div>
  );
}

export function MetricCard({ label, value, change, icon: Icon, tint = "teal" }: {
  label: string; value: string; change: string; icon: React.ElementType; tint?: string;
}) {
  const tones: Record<string,string> = {
    teal:"bg-teal-50 text-teal-700", blue:"bg-blue-50 text-blue-700",
    violet:"bg-violet-50 text-violet-700", amber:"bg-amber-50 text-amber-700"
  };
  return (
    <div className="group rounded-2xl border border-slate-200/80 bg-white p-5 shadow-[0_3px_14px_rgba(15,35,55,.035)] transition duration-300 hover:-translate-y-1 hover:shadow-xl">
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium text-slate-500">{label}</p>
        <div className={`flex h-9 w-9 items-center justify-center rounded-xl ${tones[tint] || tones.teal}`}><Icon size={18}/></div>
      </div>
      <div className="mt-4 flex items-end justify-between gap-2">
        <p className="text-[27px] font-extrabold tracking-tight text-[#17324d]">{value}</p>
        <span className="mb-1 rounded-lg bg-emerald-50 px-2 py-1 text-[10px] font-bold text-emerald-700">{change}</span>
      </div>
      <p className="mt-2 text-[10px] text-slate-400">Illustrative demo data</p>
    </div>
  );
}
