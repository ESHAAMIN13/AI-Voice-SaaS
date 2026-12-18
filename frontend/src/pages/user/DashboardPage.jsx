import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AudioLines, Coins, Mic, Sparkles } from 'lucide-react'
import { useAuth } from '../../hooks/useAuth'
import { fetchDashboard } from '../../services/dashboardService'
import { getErrorMessage } from '../../utils/apiError'

const STATUS = {
  PENDING: { label: 'Waiting', style: 'bg-slate-100 text-slate-700' },
  PROCESSING: { label: 'Creating', style: 'bg-blue-100 text-blue-700' },
  COMPLETED: { label: 'Ready', style: 'bg-green-100 text-green-700' },
  FAILED: { label: 'Failed', style: 'bg-red-100 text-red-700' },
  WAITING_CREDITS: { label: 'Waiting for credits', style: 'bg-amber-100 text-amber-700' },
}

function StatCard({ icon: Icon, label, value, note }) {
  return (
    <div className="flex flex-1 items-center gap-3 rounded-2xl bg-white p-4 shadow">
      <span className="flex h-10 w-10 items-center justify-center rounded-full bg-indigo-100 text-indigo-600">
        <Icon size={20} />
      </span>
      <div>
        <p className="text-sm text-slate-500">{label}</p>
        <p className="text-xl font-semibold text-slate-900">{value}</p>
        {note && <p className="text-xs text-slate-500">{note}</p>}
      </div>
    </div>
  )
}

function creditsValue(c) {
  return c.unlimited ? 'Unlimited' : `${c.available} / ${c.limit}`
}

function creditsNote(c) {
  if (c.unlimited) return 'Admin account'
  return `${c.plan.name} plan - resets Monday ${c.resets_on}`
}

export default function DashboardPage() {
  const { user } = useAuth()
  const name = user.full_name || user.email
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)

  useEffect(() => {
    let cancelled = false
    fetchDashboard()
      .then((result) => {
        if (cancelled) return
        setData(result)
        setError('')
      })
      .catch((err) => {
        if (!cancelled) setError(getErrorMessage(err))
      })
    return () => {
      cancelled = true
    }
  }, [reload])

  function retry() {
    setError('')
    setData(null)
    setReload((n) => n + 1)
  }

  const active = data ? data.generations.active : 0
  const waiting = data ? data.generations.waiting : 0

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Hello, {name}</h1>
          <p className="text-sm text-slate-500">Here is a summary of your account.</p>
        </div>
        <Link
          to="/generate"
          className="flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
        >
          <Sparkles size={16} />
          Quick Generate
        </Link>
      </div>

      {error && (
        <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
          {error}{' '}
          <button type="button" onClick={retry} className="underline">Try again</button>
        </p>
      )}

      {!data && !error && <p className="text-sm text-slate-500">Loading...</p>}

      {data && (
        <>
          <div className="flex flex-col gap-4 sm:flex-row">
            <StatCard
              icon={Mic}
              label="Voice profiles"
              value={data.voices.total}
              note={`${data.voices.approved} ready to use`}
            />
            <StatCard
              icon={AudioLines}
              label="Generated audio"
              value={data.generations.completed}
              note={
                active > 0
                  ? `${active} in progress`
                  : waiting > 0
                    ? `${waiting} waiting for credits`
                    : `${data.generations.failed} failed`
              }
            />
            <StatCard
              icon={Coins}
              label="Weekly credits"
              value={creditsValue(data.credits)}
              note={creditsNote(data.credits)}
            />
          </div>

          <p className="text-xs text-slate-500">
            Total used so far: {data.usage.characters} characters, {data.usage.seconds} s of audio.
          </p>

          <section className="rounded-2xl bg-white p-4 shadow">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-slate-900">Recent generations</h2>
              <Link to="/history" className="text-sm text-indigo-600 hover:underline">
                View all
              </Link>
            </div>
            {data.recent.length === 0 ? (
              <p className="mt-2 text-sm text-slate-500">
                Nothing yet. Create a voice profile, then generate your first audio.
              </p>
            ) : (
              <div className="mt-3 flex flex-col gap-2">
                {data.recent.map((g) => {
                  const s = STATUS[g.status] || STATUS.PENDING
                  return (
                    <div key={g.id} className="flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <p className="truncate text-sm text-slate-900">{g.text_preview}</p>
                        <p className="text-xs text-slate-500">
                          {g.voice_name} - {g.language} - {new Date(g.created_at).toLocaleDateString()}
                        </p>
                      </div>
                      <span className={`shrink-0 rounded-full px-2 py-1 text-xs font-medium ${s.style}`}>
                        {s.label}
                      </span>
                    </div>
                  )
                })}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  )
}
