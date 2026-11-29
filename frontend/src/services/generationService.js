import api from './api'

export async function createGeneration({ voiceProfile, language, text }) {
    const res = await api.post('/generations/', {
        voice_profile: voiceProfile,
        language,
        text,
    })
    return res.data.data
}

export async function listGenerations() {
    const res = await api.get('/generations/')
    return res.data.data
}
export async function fetchHistory({ page = 1, status = '' } = {}) {
  const params = { page }
  if (status) params.status = status
  const res = await api.get('/generations/history/', { params })
  return res.data.data
}

export async function deleteGeneration(id) {
  await api.delete(`/generations/${id}/`)
}

export async function getAudioUrl(id) {
  const res = await api.get(`/generations/${id}/audio-url/`)
  return res.data.data // { url, expires_in }
}

export async function getDownloadUrl(id) {
  const res = await api.get(`/generations/${id}/download-url/`)
  return res.data.data // { url, filename, expires_in }
}
