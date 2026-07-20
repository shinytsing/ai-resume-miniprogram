const api = require('../../services/api')
const { openPdfWithName } = require('../../utils/pdf-download')

Page({
  data: {
    name: '',
    score: 0,
    versionId: '',
    generationId: '',
    resumeId: '',
    resumeContent: '',
    photoUrl: '',
    previewPages: [],
    pdfUrl: '',
    pdfDisplayName: '',
    fileUrl: '',
    isOriginal: false,
    exporting: false,
    loading: false
  },

  onLoad(options) {
    this.loadContent(options)
  },

  async loadContent(options) {
    const app = getApp()
    let version =
      app.getVersionById(options.versionId) || app.globalData.selectedVersion

    const generationId = options.generationId || ''
    const versionId = options.versionId || ''
    const resumeId = options.resumeId || ''
    let photoUrl = ''
    let fileUrl = ''
    let previewPages = []
    let pdfUrl = ''
    let isOriginal = options.original === '1' || (versionId || '').startsWith('original_')

    if (version && version.previewUrls && version.previewUrls.length) {
      previewPages = version.previewUrls
      pdfUrl = version.pdfUrl || ''
    }

    if (resumeId) {
      try {
        const res = await api.getResumeById(resumeId)
        const item = res.item || res
        photoUrl = item.photo_url || item.photoUrl || ''
        fileUrl = item.file_url || item.fileUrl || ''
        if (isOriginal) {
          const urls = item.preview_urls || item.previewUrls || []
          previewPages = urls.length ? urls : (item.preview_url || item.previewUrl ? [item.preview_url || item.previewUrl] : [])
        }
      } catch (err) {
        console.warn('加载简历元数据失败', err)
      }
    }

    if ((!version || !version.resume) && generationId && versionId) {
      this.setData({ loading: true })
      try {
        const res = await api.getHistoryById(generationId)
        const item = res.item || res
        const jobTitle = item.job_title || item.jobTitle || ''
        const company = item.company || ''
        const found = (item.versions || []).find(
          (v) => v.id === versionId || v.version_id === versionId
        )
        if (found) {
          const raw = found.match_score != null ? found.match_score : found.score
          previewPages = found.preview_urls || found.previewUrls || []
          pdfUrl = found.pdf_url || found.pdfUrl || ''
          const { buildExportDisplayName } = require('../../utils/transform')
          version = {
            versionId: found.id || found.version_id,
            name: found.name || found.version_name,
            score: raw == null ? 0 : Math.round(raw <= 1 ? raw * 100 : raw),
            resume: found.resume || '',
            highlights: found.highlights || [],
            previewUrls: previewPages,
            pdfUrl,
            pdfDisplayName:
              found.pdf_display_name ||
              found.pdfDisplayName ||
              buildExportDisplayName(jobTitle, company, found.name || found.version_name || ''),
            resumeId
          }
          app.setSelectedVersion(version)
        }
      } catch (err) {
        wx.showToast({ title: err.message || '加载失败', icon: 'none' })
      }
      this.setData({ loading: false })
    }

    if (resumeId && isOriginal && (!version || !version.resume)) {
      try {
        const res = await api.getResumeById(resumeId)
        const item = res.item || res
        version = {
          versionId: versionId,
          name: item.title,
          score: 0,
          resume: item.content || '',
          isOriginal: true
        }
      } catch (err) {
        wx.showToast({ title: '无法加载原简历', icon: 'none' })
      }
    }

    if (version && version.isOriginal) {
      isOriginal = true
    }

    this.setData({
      name: decodeURIComponent(options.name || (version && version.name) || '优化版本'),
      score: Number(options.score) || (version && version.score) || 0,
      versionId,
      generationId,
      resumeId,
      resumeContent: version ? version.resume : '',
      photoUrl,
      previewPages,
      pdfUrl: pdfUrl || (version && version.pdfUrl) || '',
      pdfDisplayName: (version && version.pdfDisplayName) || '',
      fileUrl,
      isOriginal
    })
  },

  onShow() {
    if (this._needRefreshPreview) {
      this._needRefreshPreview = false
      this.loadContent({
        versionId: this.data.versionId,
        generationId: this.data.generationId,
        resumeId: this.data.resumeId,
        name: encodeURIComponent(this.data.name),
        score: this.data.score,
        original: this.data.isOriginal ? '1' : '0'
      })
    }
  },

  goEdit() {
    const { generationId, versionId, name } = this.data
    if (!generationId || !versionId) {
      wx.showToast({ title: '无法编辑此版本', icon: 'none' })
      return
    }
    this._needRefreshPreview = true
    wx.navigateTo({
      url: `/pages/version-edit/version-edit?generationId=${generationId}&versionId=${versionId}&name=${encodeURIComponent(name)}`
    })
  },

  buildExportPayload() {
    const app = getApp()
    const version =
      app.getVersionById(this.data.versionId) || app.globalData.selectedVersion
    const gen = app.globalData.lastGeneration

    return {
      resume_id: this.data.resumeId || (version && version.resumeId) || (gen && gen.resume_id),
      role_type: version && version.role_type,
      resume: this.data.resumeContent || (version && version.resume),
      generation_id: this.data.generationId || (gen && gen.generation_id) || '',
      version_id: this.data.versionId || (version && version.versionId)
    }
  },

  openPdfDirect() {
    const url = this.data.isOriginal ? this.data.fileUrl : this.data.pdfUrl
    if (!url) {
      this.exportPDF()
      return
    }
    wx.showLoading({ title: '打开中...' })
    openPdfWithName(url, this.data.pdfDisplayName)
      .then(() => wx.hideLoading())
      .catch((err) => {
        wx.hideLoading()
        wx.showToast({ title: err.message || '打开失败', icon: 'none' })
      })
  },

  async exportPDF() {
    if (this.data.exporting) return
    if (this.data.pdfUrl && !this.data.isOriginal) {
      this.openPdfDirect()
      return
    }
    this.setData({ exporting: true })
    wx.showToast({ title: 'PDF 导出中...', icon: 'loading' })

    try {
      const res = await api.exportPDF(this.buildExportPayload())
      const url = res.url || res.pdf_url
      if (!url) throw new Error('未返回 PDF 地址')
      const displayName = res.display_name || res.displayName || this.data.pdfDisplayName
      if (displayName) this.setData({ pdfDisplayName: displayName })
      await openPdfWithName(url, displayName)
    } catch (err) {
      wx.showToast({ title: err.message || '导出失败', icon: 'none' })
    } finally {
      this.setData({ exporting: false })
    }
  },

  downloadFile(url) {
    return new Promise((resolve, reject) => {
      wx.downloadFile({
        url,
        success: (res) => {
          if (res.statusCode === 200) {
            wx.openDocument({
              filePath: res.tempFilePath,
              showMenu: true,
              success: () => resolve(res),
              fail: () => {
                wx.showToast({ title: 'PDF 已下载', icon: 'success' })
                resolve(res)
              }
            })
          } else {
            reject(new Error('下载失败'))
          }
        },
        fail: () => reject(new Error('下载失败'))
      })
    })
  }
})
