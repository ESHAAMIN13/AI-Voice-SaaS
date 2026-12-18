import api from './api'

export async function fetchDashboard() {
  const res = await api.get('/dashboard/')
  return res.data.data
}

export async function fetchCredits() {
  const res = await api.get('/credits/')
  return res.data.data // { unlimited } or { plan, limit, used, reserved, available, weekly, resets_on, waiting }
}
