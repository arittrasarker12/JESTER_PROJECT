export default function StatCard({ title, value, subtitle, icon: Icon, badge, accent = 'emerald' }) {
  const accents = {
    emerald: 'bg-emerald-50 text-emerald-600',
    amber: 'bg-amber-50 text-amber-600',
    red: 'bg-red-50 text-red-600',
    sky: 'bg-sky-50 text-sky-600',
    violet: 'bg-violet-50 text-violet-600',
    slate: 'bg-slate-100 text-slate-600',
  };

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition-shadow hover:shadow-md">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">{title}</p>
          <p className="mt-2 text-2xl font-bold text-slate-900">{value}</p>
          {subtitle && <p className="mt-1 text-xs text-slate-500">{subtitle}</p>}
        </div>
        <div className="flex flex-col items-end gap-2">
          {Icon && (
            <div className={`rounded-xl p-2.5 ${accents[accent] || accents.emerald}`}>
              <Icon className="h-5 w-5" aria-hidden="true" />
            </div>
          )}
          {badge}
        </div>
      </div>
    </div>
  );
}
