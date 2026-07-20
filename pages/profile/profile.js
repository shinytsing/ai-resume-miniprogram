const api = require('../../services/api')
const auth = require('../../utils/auth')
const { transformResumeList, transformUserStats } = require('../../utils/transform')

const DEFAULT_AVATAR = '/assets/avatar.png'

Page({
  data: {
    userInfo: {},
    resumes: [],
    defaultAvatar: DEFAULT_AVATAR,
    loading: false
  },

  onShow() {
    const app = getApp()
    if (app.globalData.needRefreshResumes) {
      app.globalData.needRefreshResumes = false
      this.refreshResumes({ quiet: true })
      return
    }
    if (!this._initialized) {
      this._initialized = true
      this.bootstrap()
    }
  },

  async bootstrap() {
    const app = getApp()
    if (!app.globalData.loginReady) {
      await app.doLogin()
    }
    this.refreshResumes()
  },

  async refreshResumes(options = {}) {
    const quiet = options.quiet
    const app = getApp()
    if (!quiet) {
      this.setData({ loading: true })
    }

    try {
      const [resumeRes, statsRes] = await Promise.all([
        api.getResumes(),
        api.getUserStats().catch(() => ({}))
      ])

      const resumes = transformResumeList(resumeRes)
      const stats = transformUserStats(statsRes)

      app.globalData.userInfo.stats = stats

      this.setData({
        userInfo: {
          ...app.globalData.userInfo,
          nickName: app.globalData.userInfo.nickName || '点击授权昵称',
          stats
        },
        resumes,
        loading: false
      })
    } catch (err) {
      this.setData({ loading: false })
      wx.showToast({ title: err.message || '加载失败', icon: 'none' })
    }
  },

  async loadProfile() {
    return this.refreshResumes()
  },

  onUserCardTap() {
    if (this.data.userInfo.isAuthorized) return
    this.requestUserProfile()
  },

  requestUserProfile() {
    wx.getUserProfile({
      desc: '用于展示您的头像和昵称',
      success: async (res) => {
        try {
          const data = await api.updateProfile({
            nickName: res.userInfo.nickName,
            avatarUrl: res.userInfo.avatarUrl
          })
          auth.applyUserToApp(data.user)
          this.setData({ userInfo: { ...getApp().globalData.userInfo, stats: this.data.userInfo.stats } })
        } catch (err) {
          wx.showToast({ title: err.message || '同步资料失败', icon: 'none' })
        }
      },
      fail: () => {
        wx.showToast({ title: '需要授权才能展示用户信息', icon: 'none' })
      }
    })
  },

  goUpload() {
    wx.navigateTo({ url: '/pages/upload/upload' })
  },

  goResumeDetail(e) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({ url: `/pages/resume-detail/resume-detail?id=${id}` })
  },

  onSettingTap(e) {
    const type = e.currentTarget.dataset.type
    const titles = {
      notification: '通知设置',
      privacy: '隐私与数据',
      general: '通用设置'
    }
    wx.showToast({ title: titles[type] || '设置', icon: 'none' })
  }
})
