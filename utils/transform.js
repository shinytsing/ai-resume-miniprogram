const { formatDateFromApi } = require('./format')

const VERSION_COLORS = ['#007AFF', '#FF9500', '#5856D6']

function normalizeCompany(company) {
  const value = (company || '').trim()
  if (!value || ['未知', '公司或未知', '未知公司', '目标公司', '未提及', '无'].includes(value)) {
    return ''
  }
  return value
}

function buildHistoryMeta(company, date) {
  const c = normalizeCompany(company)
  const d = date || ''
  if (c && d) return `${c} · ${d}`
  return c || d || '生成记录'
}

function transformGenerateVersion(item, index, jd, resumeId, ctx = {}) {
  const versionId = item.version_id || item.id || `v${index + 1}`
  const scoreRaw = item.match_score
  if (scoreRaw == null || scoreRaw === '') {
    throw new Error('缺少匹配分 match_score')
  }
  const score = Math.round(scoreRaw <= 1 ? scoreRaw * 100 : scoreRaw)
  const jobTitle = ctx.jobTitle || ''
  const company = ctx.company || ''

  return {
    versionId,
    role_type: item.role_type || `v${index + 1}`,
    name: item.version_name || item.name || `版本 ${index + 1}`,
    color: VERSION_COLORS[index] || VERSION_COLORS[0],
    score,
    summary: item.match_reason || (jd.trim().length > 24 ? `针对「${jd.trim().slice(0, 24)}...」` : '针对目标岗位'),
    highlights: Array.isArray(item.highlights) ? item.highlights : [],
    resume: item.resume || '',
    resumeId,
    pdfUrl: item.pdf_url || item.pdfUrl || '',
    pdfDisplayName:
      item.pdf_display_name ||
      item.pdfDisplayName ||
      buildExportDisplayName(jobTitle, company, item.version_name || item.name || ''),
    previewUrls: Array.isArray(item.preview_urls) ? item.preview_urls : (item.previewUrls || [])
  }
}

function transformGenerateResponse(response, jd, resumeId) {
  const jobTitle = response.job_title || response.jobTitle || ''
  const company = normalizeCompany(response.company)
  const ctx = { jobTitle, company }
  const versions = (response.versions || []).map((item, index) =>
    transformGenerateVersion(item, index, jd, resumeId, ctx)
  )

  return {
    versions,
    jobTitle,
    company,
    pdf_url: response.pdf_url || '',
    jpg_url: response.jpg_url || '',
    generation_id: response.generation_id || response.id || '',
    gap_analysis: response.gap_analysis || ''
  }
}

function transformResumeItem(item) {
  const id = item.resume_id || item.id
  return {
    id,
    title: item.title || item.name || '未命名简历',
    updatedAt: formatDateFromApi(item.updated_at || item.updatedAt),
    pages: item.pages || 1,
    type: item.type || item.role_type || '',
    photoUrl: item.photo_url || item.photoUrl || '',
    previewUrl: item.preview_url || item.previewUrl || '',
    previewUrls: Array.isArray(item.preview_urls)
      ? item.preview_urls
      : (item.previewUrls || (item.preview_url ? [item.preview_url] : [])),
    fileUrl: item.file_url || item.fileUrl || ''
  }
}

function transformResumeList(response) {
  const list = response.items || response.resumes || response.data || []
  return Array.isArray(list) ? list.map(transformResumeItem) : []
}

function transformHistoryVersion(ver, index, ctx = {}) {
  const scoreRaw = ver.match_score != null ? ver.match_score : ver.score
  const score = scoreRaw == null ? 0 : Math.round(scoreRaw <= 1 ? scoreRaw * 100 : scoreRaw)
  const jobTitle = ctx.jobTitle || ''
  const company = ctx.company || ''

  return {
    id: ver.id || ver.version_id || ver.role_type,
    name: ver.version_name || ver.name || `版本 ${index + 1}`,
    score,
    role_type: ver.role_type,
    resume: ver.resume || '',
    highlights: ver.highlights || [],
    pdfUrl: ver.pdf_url || ver.pdfUrl || '',
    pdfDisplayName:
      ver.pdf_display_name ||
      ver.pdfDisplayName ||
      buildExportDisplayName(jobTitle, company, ver.version_name || ver.name || ''),
    previewUrls: Array.isArray(ver.preview_urls) ? ver.preview_urls : (ver.previewUrls || [])
  }
}

function buildExportDisplayName(jobTitle, company, versionName) {
  const title = (jobTitle || '简历').replace(/[\\/:*?"<>|\s]+/g, '').slice(0, 32) || '简历'
  const co = (company || '').replace(/[\\/:*?"<>|\s]+/g, '').slice(0, 32)
  let base = co ? `${title}-${co}` : title
  const ver = (versionName || '').replace(/[\\/:*?"<>|\s]+/g, '').slice(0, 16)
  if (ver) base = `${base}-${ver}`
  return `${base}.pdf`
}

function transformHistoryItem(item) {
  const jobTitle = item.job_title || item.jobTitle || '目标岗位'
  const company = normalizeCompany(item.company)
  const ctx = { jobTitle, company }
  const versions = (item.versions || []).map((v, i) => transformHistoryVersion(v, i, ctx))
  const topScore = versions.length ? Math.max(...versions.map((v) => v.score)) : 0

  return {
    id: item.id || item.history_id,
    jobTitle,
    company,
    date: formatDateFromApi(item.created_at || item.date),
    meta: buildHistoryMeta(company, formatDateFromApi(item.created_at || item.date)),
    score: topScore,
    versions
  }
}

function transformHistoryList(response) {
  const list = response.items || response.history || response.data || []
  return Array.isArray(list) ? list.map(transformHistoryItem) : []
}

function transformUserStats(response) {
  return {
    resumeVersions: response.resume_versions ?? response.resumeVersions ?? 0,
    monthlyGenerated: response.monthly_generated ?? response.monthlyGenerated ?? 0,
    exported: response.exported ?? 0
  }
}

module.exports = {
  transformGenerateResponse,
  transformResumeList,
  transformResumeItem,
  transformHistoryList,
  transformHistoryItem,
  transformUserStats,
  normalizeCompany,
  buildHistoryMeta,
  buildExportDisplayName
}
