const { BASE_URL, REQUEST_TIMEOUT, UPLOAD_TIMEOUT } = require('../config/env')
const { toUserMessage } = require('../utils/network-error')

let authToken = ''

function setToken(token) {
  authToken = token || ''
}

function getAuthHeader(extra = {}) {
  const headers = { ...extra }
  if (authToken) {
    headers.Authorization = `Bearer ${authToken}`
  }
  return headers
}

function request({ url, method = 'GET', data, header, timeout = REQUEST_TIMEOUT }) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      const err = new Error('请求超时')
      err.code = 'SERVICE_UNAVAILABLE'
      reject(err)
    }, timeout)

    wx.request({
      url: `${BASE_URL}${url}`,
      method,
      data,
      header: getAuthHeader({
        'Content-Type': 'application/json',
        ...header
      }),
      success(res) {
        clearTimeout(timer)
        const status = res.statusCode
        if (status >= 200 && status < 300) {
          resolve(res.data)
        } else {
          const msg =
            (res.data && (res.data.message || res.data.error || res.data.detail)) ||
            `请求失败 (${status})`
          reject(new Error(typeof msg === 'string' ? msg : JSON.stringify(msg)))
        }
      },
      fail(err) {
        clearTimeout(timer)
        const e = new Error(err.errMsg || '网络请求失败')
        e.code = 'SERVICE_UNAVAILABLE'
        e.userMessage = toUserMessage(e)
        reject(e)
      }
    })
  })
}

function parseUploadResponse(raw) {
  if (!raw) return {}
  if (typeof raw === 'object') return raw
  try {
    return JSON.parse(raw)
  } catch (e) {
    return { raw }
  }
}

/** POST /api/auth/login */
function login(code) {
  return request({
    url: '/api/auth/login',
    method: 'POST',
    data: { code }
  })
}

/** GET /api/auth/me */
function getMe() {
  return request({ url: '/api/auth/me' })
}

/** POST /api/auth/profile */
function updateProfile(data) {
  return request({
    url: '/api/auth/profile',
    method: 'POST',
    data: {
      nick_name: data.nickName || data.nick_name,
      avatar_url: data.avatarUrl || data.avatar_url
    }
  })
}

/** POST /api/resume/generate */
function generateResume(jd, resume_id) {
  return request({
    url: '/api/resume/generate',
    method: 'POST',
    data: { jd, resume_id },
    timeout: 120000
  })
}

/** POST /api/jd/analyze */
function analyzeJD(jd) {
  return request({
    url: '/api/jd/analyze',
    method: 'POST',
    data: { jd }
  })
}

/** POST /api/export/pdf */
function exportPDF(data) {
  return request({
    url: '/api/export/pdf',
    method: 'POST',
    data,
    timeout: 90000
  })
}

/** POST /api/export/jpg */
function exportJPG(data) {
  return request({
    url: '/api/export/jpg',
    method: 'POST',
    data,
    timeout: 90000
  })
}

/** POST /api/resume/upload (multipart) */
function uploadResume(filePath, displayName) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      const err = new Error('上传超时')
      err.code = 'SERVICE_UNAVAILABLE'
      reject(err)
    }, UPLOAD_TIMEOUT)

    const formData = {}
    if (displayName) {
      formData.title = displayName
    }

    const task = wx.uploadFile({
      url: `${BASE_URL}/api/resume/upload`,
      filePath,
      name: 'file',
      formData,
      header: getAuthHeader(),
      success(res) {
        clearTimeout(timer)
        if (res.statusCode >= 200 && res.statusCode < 300) {
          const body = parseUploadResponse(res.data)
          if (body.resume_id) {
            resolve(body)
          } else {
            reject(new Error(body.message || '上传响应缺少 resume_id'))
          }
        } else {
          const body = parseUploadResponse(res.data)
          reject(new Error(body.message || body.error || `上传失败 (${res.statusCode})`))
        }
      },
      fail(err) {
        clearTimeout(timer)
        const e = new Error(err.errMsg || '上传失败')
        e.code = 'SERVICE_UNAVAILABLE'
        e.userMessage = toUserMessage(e, '上传失败，请稍后重试')
        reject(e)
      }
    })

    if (task && typeof task.onProgressUpdate === 'function') {
      task.onProgressUpdate((progress) => {
        if (typeof uploadResume.onProgress === 'function') {
          uploadResume.onProgress(progress.progress)
        }
      })
    }
  })
}

/** GET /api/resumes */
function getResumes() {
  return request({ url: '/api/resumes' })
}

/** GET /api/resumes/:id */
function getResumeById(resume_id) {
  return request({ url: `/api/resumes/${resume_id}` })
}

/** DELETE /api/resumes/:id */
function deleteResume(resume_id) {
  return request({
    url: `/api/resumes/${resume_id}`,
    method: 'DELETE'
  })
}

/** PUT /api/resumes/:id */
function updateResume(resume_id, data) {
  return request({
    url: `/api/resumes/${resume_id}`,
    method: 'PUT',
    data
  })
}

/** GET /api/history */
function getHistory() {
  return request({ url: '/api/history' })
}

/** GET /api/history/:id */
function getHistoryById(id) {
  return request({ url: `/api/history/${id}` })
}

/** PUT /api/generations/:generation_id/versions/:version_id */
function updateGenerationVersion(generationId, versionId, data) {
  return request({
    url: `/api/generations/${generationId}/versions/${versionId}`,
    method: 'PUT',
    data,
    timeout: 120000
  })
}

/** GET /api/user/stats */
function getUserStats() {
  return request({ url: '/api/user/stats' })
}

module.exports = {
  setToken,
  login,
  getMe,
  updateProfile,
  generateResume,
  analyzeJD,
  exportPDF,
  exportJPG,
  uploadResume,
  getResumes,
  getResumeById,
  updateResume,
  deleteResume,
  getHistory,
  getHistoryById,
  updateGenerationVersion,
  getUserStats
}
