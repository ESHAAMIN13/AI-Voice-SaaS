import { useState } from 'react'
import { Download, Play } from 'lucide-react'
import { getAudioUrl, getDownloadUrl } from '../../services/generationService'
import { getErrorMessage } from '../../utils/apiError'

// Only one card plays at a time: the parent keeps `activeId`.
// Links are created when a button is pressed, kept in memory only, and live for a few minutes.
export default function AudioPlayer({ generationId, activeId, onActivate }) {
  const [url, setUrl] = useState('')
  const [loading, setLoading] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [error, setError] = useState('')
  const playing = activeId === generationId && Boolean(url)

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

  async function download() {
    setDownloading(true)
    setError('')
    try {
      const data = await getDownloadUrl(generationId)
      // The link answers with "Content-Disposition: attachment", so the browser saves the
      // file and stays on this page.
      const link = document.createElement('a')
      link.href = data.url
      link.download = data.filename
      document.body.appendChild(link)
      link.click()
      link.remove()
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setDownloading(false)
    }
  }

  return (
    <div className="mt-2 flex flex-col gap-2">
      {playing ? (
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
      ) : (
        <div>
          <button
            type="button"
            onClick={load}
            disabled={loading}
            className="flex items-center gap-1 rounded-lg border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-100 disabled:opacity-60"
          >
            <Play size={12} />
            {loading ? 'Loading...' : error ? 'Try again' : 'Play'}
          </button>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={download}
          disabled={downloading}
          className="flex items-center gap-1 rounded-lg border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-100 disabled:opacity-60"
        >
          <Download size={12} />
          {downloading ? 'Preparing...' : 'Download'}
        </button>
        {error && <span className="text-xs text-red-600">{error}</span>}
      </div>
    </div>
  )
}
