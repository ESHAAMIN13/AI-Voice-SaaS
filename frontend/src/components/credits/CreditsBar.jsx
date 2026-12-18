// 50 credits per 30 seconds on the server (CREDITS_PER_BLOCK / CREDIT_BLOCK_SECONDS)
const SECONDS_PER_CREDIT = 30 / 50

export default function CreditsBar({ credits }) {
  if (!credits) return null
  if (credits.unlimited) {
    return <p className="text-sm text-slate-600">Credits: unlimited (admin account).</p>
  }
  const seconds = Math.max(0, Math.floor(credits.available * SECONDS_PER_CREDIT))
  return (
    <div className="max-w-lg rounded-2xl bg-white p-4 shadow">
      <p className="text-sm text-slate-500">{credits.plan.name} plan - weekly credits</p>
      <p className="text-xl font-semibold text-slate-900">
        {credits.available} <span className="text-sm font-normal text-slate-500">of {credits.limit} left</span>
      </p>
      <p className="text-xs text-slate-500">
        About {seconds} seconds of audio. Resets on Monday {credits.resets_on} (Pakistan time).
        {credits.reserved > 0 ? ` ${credits.reserved} credits are held for jobs in progress.` : ''}
      </p>
      {credits.waiting > 0 && (
        <p className="mt-1 text-xs text-amber-700">
          {credits.waiting} request(s) waiting for credits. They start by themselves after the reset.
        </p>
      )}
    </div>
  )
}
