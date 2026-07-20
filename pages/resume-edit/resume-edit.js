const api = require('../../services/api')
const { toUserMessage } = require('../../utils/network-error')

Page({
  data: {
    resumeId: '',
    title: '',
    content: '',
    contentLength: 0,
    loading: true,
    saving: false,
    canSave: false
  },

  onLoad(options) {
    if (options.id) {
      this.setData({ resumeId: options.id })
      this.loadResume(options.id)
    } else {
      wx.showToast({ title: '缺少简历 ID', icon: 'none' })
      setTimeout(() => wx.navigateBack(), 800)
    }
  },

  async loadResume(id) {
    try {
      const res = await api.getResumeById(id)
      const item = res.item || res
      this.setData({
        title: item.title || '',
        content: item.content || '',
        contentLength: (item.content || '').length,
        loading: false,
        canSave: false
      })
      wx.setNavigationBarTitle({ title: '编辑简历' })
    } catch (err) {
      this.setData({ loading: false })
      wx.showToast({ title: toUserMessage(err, '加载失败'), icon: 'none' })
      setTimeout(() => wx.navigateBack(), 1000)
    }
  },

  onTitleInput(e) {
    this.setData({
      title: e.detail.value,
      canSave: true
    })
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
    const { resumeId, title, content, saving } = this.data
    if (saving) return
    if (!title.trim()) {
      wx.showToast({ title: '请填写简历名称', icon: 'none' })
      return
    }
    if ((content || '').trim().length < 10) {
      wx.showToast({ title: '简历正文至少 10 字', icon: 'none' })
      return
    }

    this.setData({ saving: true })
    try {
      await api.updateResume(resumeId, {
        title: title.trim(),
        content: content.trim()
      })
      const app = getApp()
      app.globalData.needRefreshResumes = true
      wx.showToast({ title: '已保存', icon: 'success' })
      setTimeout(() => wx.navigateBack(), 800)
    } catch (err) {
      wx.showToast({ title: toUserMessage(err, '保存失败'), icon: 'none' })
      this.setData({ saving: false })
    }
  }
})
