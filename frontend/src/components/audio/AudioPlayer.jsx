import { useState } from 'react'
import { Play } from 'lucide-react'
import { getAudioUrl } from '../../services/generationService'
import { getErrorMessage } from '../../utils/apiError'

// Only one card plays at a time: the parent keeps `activeId`.
// The link is created when Play is pressed, kept in memory only, and lives for a few minutes.
export default function AudioPlayer({ generationId, activeId, onActivate }) {
  const [url, setUrl] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const isActive = activeId === generationId

  async function load() {
    setLoading(true)
    setError('')
    try {
      const data = await getAudioUrl(generationId)
      setUrl(data.url)
      onActivate(generationId)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  if (isActive && url) {
    return (
      <div className="mt-2 flex flex-col gap-1">
        <audio
          controls
          autoPlay
          controlsList="nodownload"
          src={url}
          onError={() => {
            setUrl('')
            setError('The audio link expired or could not be loaded.')
          }}
          className="h-8 w-full max-w-xs"
        />
      </div>
    )
  }

  return (
    <div className="mt-2 flex flex-wrap items-center gap-2">
      <button
        type="button"
        onClick={load}
        disabled={loading}
        className="flex items-center gap-1 rounded-lg border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-100 disabled:opacity-60"
      >
        <Play size={12} />
        {loading ? 'Loading...' : error ? 'Try again' : 'Play'}
      </button>
      {error && <span className="text-xs text-red-600">{error}</span>}
    </div>
  )
}
