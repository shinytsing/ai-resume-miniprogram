const api = require('../../services/api')
const { openPdfWithName } = require('../../utils/pdf-download')
const { toUserMessage } = require('../../utils/network-error')

Page({
  data: {
    generationId: '',
    versionId: '',
    versionName: '',
    content: '',
    contentLength: 0,
    pdfDisplayName: '',
    loading: true,
    saving: false,
    canSave: false
  },

  onLoad(options) {
    const { generationId, versionId, name } = options
    if (!generationId || !versionId) {
      wx.showToast({ title: '缺少版本信息', icon: 'none' })
      setTimeout(() => wx.navigateBack(), 800)
      return
    }
    this.setData({
      generationId,
      versionId,
      versionName: decodeURIComponent(name || '优化版本')
    })
    this.loadVersion(generationId, versionId)
  },

  async loadVersion(generationId, versionId) {
    try {
      const res = await api.getHistoryById(generationId)
      const item = res.item || res
      const found = (item.versions || []).find(
        (v) => v.id === versionId || v.version_id === versionId
      )
      if (!found) {
        throw new Error('版本不存在')
      }
      const { buildExportDisplayName } = require('../../utils/transform')
      const jobTitle = item.job_title || item.jobTitle || ''
      const company = item.company || ''
      this.setData({
        content: found.resume || '',
        contentLength: (found.resume || '').length,
        versionName: found.name || found.version_name || this.data.versionName,
        pdfDisplayName:
          found.pdf_display_name ||
          found.pdfDisplayName ||
          buildExportDisplayName(jobTitle, company, found.name || found.version_name || ''),
        loading: false,
        canSave: false
      })
    } catch (err) {
      this.setData({ loading: false })
      wx.showToast({ title: toUserMessage(err, '加载失败'), icon: 'none' })
      setTimeout(() => wx.navigateBack(), 1000)
    }
  },

  onContentInput(e) {
    const content = e.detail.value
    this.setData({
      content,
      contentLength: content.length,
      canSave: true
    })
  },

  async handleSave() {
    const { generationId, versionId, content, saving } = this.data
    if (saving) return
    if ((content || '').trim().length < 10) {
      wx.showToast({ title: '简历正文至少 10 字', icon: 'none' })
      return
    }

    this.setData({ saving: true })
    wx.showLoading({ title: '生成 PDF...' })

    try {
      const res = await api.updateGenerationVersion(generationId, versionId, {
        resume: content.trim()
      })
      const pdfUrl = res.pdf_url || res.pdfUrl
      const displayName = res.pdf_display_name || res.pdfDisplayName || this.data.pdfDisplayName
      const previewUrls = res.preview_urls || res.previewUrls || []

      const app = getApp()
      const version = app.getVersionById(versionId) || app.globalData.selectedVersion
      if (version) {
        version.resume = res.resume || content.trim()
        version.pdfUrl = pdfUrl
        version.previewUrls = previewUrls
        version.pdfDisplayName = displayName
        app.setSelectedVersion(version)
      }

      wx.hideLoading()
      wx.showToast({ title: '已保存', icon: 'success' })

      if (pdfUrl) {
        await openPdfWithName(pdfUrl, displayName)
      }

      setTimeout(() => {
        wx.navigateBack()
      }, 600)
    } catch (err) {
      wx.hideLoading()
      wx.showToast({ title: toUserMessage(err, '保存失败'), icon: 'none' })
      this.setData({ saving: false })
    }
  }
})
