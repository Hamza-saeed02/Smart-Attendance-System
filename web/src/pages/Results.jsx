import { useEffect, useMemo, useState } from 'react'
import { Activity, BarChart3, Target } from 'lucide-react'
import { api } from '../api'
import { Empty, SectionNote, Spinner } from '../components/ui'

const FIGURES = [
  ['roc.png', 'ROC curve', 'True accept rate against false accept rate across thresholds.'],
  ['det.png', 'DET curve', 'Detection error trade-off, zoomed on the operating region.'],
  ['scores.png', 'Score distribution', 'Genuine vs impostor similarity, threshold 0.48.'],
]

export default function Results() {
  const [metrics, setMetrics] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [threshold, setThreshold] = useState(0.48)
  const [broken, setBroken] = useState({})

  useEffect(() => {
    api
      .metrics()
      .then(setMetrics)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false))
  }, [])

  const row = useMemo(() => {
    if (!metrics?.curve?.length) return null
    return metrics.curve.reduce((best, current) =>
      Math.abs(current.threshold - threshold) < Math.abs(best.threshold - threshold)
        ? current
        : best,
    )
  }, [metrics, threshold])

  if (loading) {
    return (
      <div className="card p-6">
        <Spinner label="Loading metrics" />
      </div>
    )
  }

  if (error) {
    return (
      <div className="card p-6">
        <p className="text-sm font-medium text-red-600">Metrics unavailable</p>
        <p className="mt-1 text-xs text-muted">{error}</p>
        <p className="mt-2 text-xs text-muted">
          Run <code className="font-mono">python scripts/calibrate.py</code> first.
        </p>
      </div>
    )
  }

  if (!metrics?.curve?.length) {
    return (
      <div className="card">
        <Empty title="No calibration data" hint="Run scripts/calibrate.py to produce runs/calibration.csv." icon={BarChart3} />
      </div>
    )
  }

  const genuine = metrics.genuine_pairs
  const impostor = metrics.impostor_pairs
  const falseAccepts = row ? Math.round(row.FAR * impostor) : 0
  const falseRejects = row ? Math.round(row.FRR * genuine) : 0

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-4 gap-4">
        <div className="card p-5">
          <p className="text-xs text-muted">Equal error rate</p>
          <p className="mt-2 text-2xl font-semibold text-emerald-600">
            {(metrics.eer * 100).toFixed(2)}%
          </p>
          <p className="mt-1 text-[11px] text-muted">
            at threshold {metrics.eer_threshold?.toFixed(2)}
          </p>
        </div>
        <div className="card p-5">
          <p className="text-xs text-muted">Genuine pairs</p>
          <p className="mt-2 text-2xl font-semibold">{genuine}</p>
          <p className="mt-1 text-[11px] text-muted">same identity, different photos</p>
        </div>
        <div className="card p-5">
          <p className="text-xs text-muted">Impostor pairs</p>
          <p className="mt-2 text-2xl font-semibold">{impostor}</p>
          <p className="mt-1 text-[11px] text-muted">different identities</p>
        </div>
        <div className="card p-5">
          <p className="text-xs text-muted">Operating threshold</p>
          <p className="mt-2 text-2xl font-semibold font-mono">0.48</p>
          <p className="mt-1 text-[11px] text-muted">0.48–0.55 flagged for review</p>
        </div>
      </div>

      <section className="card">
        <div className="card-head">
          <div>
            <h2 className="card-title">Threshold explorer</h2>
            <p className="card-sub">
              Move the threshold to see the accuracy / convenience trade-off
            </p>
          </div>
          <Target className="h-4 w-4 text-slate-400" />
        </div>
        <div className="grid grid-cols-5 gap-6 px-5 py-5">
          <div className="col-span-2">
            <div className="flex items-baseline justify-between">
              <label className="label">Threshold</label>
              <span className="font-mono text-sm font-semibold">{threshold.toFixed(2)}</span>
            </div>
            <input
              type="range"
              min="0"
              max="1"
              step="0.01"
              value={threshold}
              onChange={(event) => setThreshold(Number(event.target.value))}
              className="w-full accent-indigo-600"
            />
            <div className="mt-1 flex justify-between text-[10px] text-muted">
              <span>strict (reject more)</span>
              <span>loose (accept more)</span>
            </div>
            <button onClick={() => setThreshold(0.48)} className="btn-ghost btn-sm mt-4">
              Reset to operating point 0.48
            </button>
          </div>

          <div className="col-span-3 grid grid-cols-3 gap-3">
            {[
              ['FAR', row.FAR, `${falseAccepts} of ${impostor} impostors accepted`],
              ['FRR', row.FRR, `${falseRejects} of ${genuine} genuine rejected`],
              ['TAR', row.TAR, 'genuine accepted'],
            ].map(([label, value, hint]) => (
              <div key={label} className="rounded-lg border border-line bg-canvas/50 p-3">
                <p className="text-[11px] text-muted">{label}</p>
                <p className="mt-1 text-lg font-semibold">{(value * 100).toFixed(1)}%</p>
                <p className="mt-1 text-[10px] leading-snug text-muted">{hint}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <div className="grid grid-cols-3 gap-5">
        {FIGURES.map(([file, title, caption]) => {
          const available = metrics.figures?.[file]
          return (
            <section key={file} className="card overflow-hidden">
              <div className="card-head">
                <div>
                  <h2 className="card-title">{title}</h2>
                  <p className="card-sub">{caption}</p>
                </div>
                <Activity className="h-4 w-4 text-slate-400" />
              </div>
              {available && !broken[file] ? (
                <img
                  src={api.figureUrl(file)}
                  alt={title}
                  className="w-full bg-white p-3"
                  onError={() => setBroken((current) => ({ ...current, [file]: true }))}
                />
              ) : (
                <div className="px-5 py-10 text-center text-xs text-muted">
                  Run <code className="font-mono">python scripts/plot_metrics.py</code>
                </div>
              )}
            </section>
          )
        })}
      </div>

      <SectionNote>
        These numbers come from {genuine + impostor} pairs over 15 photos and 5 identities. With a
        population this small, 0% EER is an upper bound, not deployment evidence: FAR grows with
        the number of enrolled students, and some test photos were taken in the same photo shoot
        as enrollment photos. Re-run <code className="font-mono">python scripts/calibrate.py</code>
        after adding data.
      </SectionNote>
    </div>
  )
}
