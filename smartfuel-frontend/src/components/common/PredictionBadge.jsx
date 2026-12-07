import { Sparkles } from 'lucide-react';

/**
 * Required SRS badge clearly distinguishing AI-generated predictions from observed data.
 */
export default function PredictionBadge({ label = 'Prediction', className = '' }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full bg-violet-50 px-2.5 py-0.5 text-xs font-semibold text-violet-700 ring-1 ring-inset ring-violet-600/20 ${className}`}
      title="AI-generated forecast or recommendation"
    >
      <Sparkles className="h-3 w-3" aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
