const api = require('../../services/api')
const { transformResumeItem } = require('../../utils/transform')

Page({
  data: {
    resume: null,
    showDeleteModal: false,
    loading: true
  },

  onLoad(options) {
    this.fetchResume(options.id)
  },

  onShow() {
    const app = getApp()
    if (app.globalData.needRefreshResumes && this.data.resume) {
      app.globalData.needRefreshResumes = false
      this.fetchResume(this.data.resume.id)
    }
  },

  async fetchResume(id) {
    this.setData({ loading: true })
    try {
      const response = await api.getResumeById(id)
      const item = response.item || response
      const resume = transformResumeItem(item)
      resume.content = item.content || ''
      resume.previewUrls = item.preview_urls || item.previewUrls || (item.preview_url ? [item.preview_url] : [])
      resume.contentPreview = (resume.content || '').slice(0, 280)
      if (resume.content.length > 280) resume.contentPreview += '…'
      this.setData({ resume, loading: false })
      wx.setNavigationBarTitle({ title: resume.title })
    } catch (err) {
      this.setData({ resume: null, loading: false })
      wx.showToast({ title: err.message || '加载失败', icon: 'none' })
    }
  },

  handleView() {
    wx.navigateTo({
      url: `/pages/preview/preview?versionId=original_${this.data.resume.id}&name=${encodeURIComponent(this.data.resume.title + '（原件）')}&resumeId=${this.data.resume.id}&original=1`
    })
  },

  async handleDownload() {
    const fileUrl = this.data.resume.fileUrl
    if (fileUrl) {
      wx.showLoading({ title: '下载中...' })
      wx.downloadFile({
        url: fileUrl,
        success: (res) => {
          wx.hideLoading()
          if (res.statusCode === 200) {
            wx.openDocument({ filePath: res.tempFilePath, showMenu: true })
          } else {
            wx.showToast({ title: '下载失败', icon: 'none' })
          }
        },
        fail: () => {
          wx.hideLoading()
          wx.showToast({ title: '下载失败', icon: 'none' })
        }
      })
      return
    }

    wx.showToast({ title: '导出中...', icon: 'loading' })
    try {
      const payload = { resume_id: this.data.resume.id }
      const res = await api.exportPDF(payload)
      const url = res.url || res.pdf_url
      if (!url) throw new Error('未返回下载地址')
      wx.downloadFile({
        url,
        success: (dl) => {
          if (dl.statusCode === 200) {
            wx.openDocument({ filePath: dl.tempFilePath, showMenu: true })
          } else {
            wx.showToast({ title: '下载失败', icon: 'none' })
          }
        },
        fail: () => wx.showToast({ title: '下载失败', icon: 'none' })
      })
    } catch (err) {
      wx.showToast({ title: err.message || '下载失败', icon: 'none' })
    }
  },

  handleEdit() {
    wx.navigateTo({
      url: `/pages/resume-edit/resume-edit?id=${this.data.resume.id}`
    })
  },

  showDeleteConfirm() {
    this.setData({ showDeleteModal: true })
  },

  hideDeleteConfirm() {
    this.setData({ showDeleteModal: false })
  },

  async confirmDelete() {
    try {
      await api.deleteResume(this.data.resume.id)
      this.setData({ showDeleteModal: false })
      wx.showToast({ title: '已删除', icon: 'success' })
      setTimeout(() => wx.navigateBack(), 1000)
    } catch (err) {
      wx.showToast({ title: err.message || '删除失败', icon: 'none' })
    }
  },

  goBack() {
    wx.navigateBack()
  }
})
