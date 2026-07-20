const api = require('./services/api')
const auth = require('./utils/auth')
const { isNetworkError, showServiceTip } = require('./utils/network-error')

App({
  globalData: {
    userInfo: {
      nickName: '',
      wechatId: '',
      avatarUrl: '/assets/avatar.png',
      isMember: true,
      isAuthorized: false,
      stats: {
        resumeVersions: 0,
        monthlyGenerated: 0,
        exported: 0
      }
    },
    lastGeneration: null,
    selectedVersion: null,
    loginReady: false,
    needRefreshResumes: false,
    pendingSelectResumeId: ''
  },

  onLaunch() {
    // 先用本地 token 恢复会话，避免冷启动时重复登录闪烁
    const token = wx.getStorageSync('auth_token')
    if (token) {
      api.setToken(token)
    }
    this.doLogin()
  },

  doLogin() {
    return auth.ensureLogin(api).then(() => {
      this.globalData.loginReady = true
    }).catch((err) => {
      console.error('登录失败', err)
      this.globalData.loginReady = false
      if (isNetworkError(err) || err.code === 'SERVICE_UNAVAILABLE') {
        showServiceTip({
          retry: () => this.doLogin()
        })
      }
    })
  },

  setLastGeneration(payload) {
    this.globalData.lastGeneration = payload
  },

  setSelectedVersion(version) {
    this.globalData.selectedVersion = version
    if (this.globalData.lastGeneration) {
      this.globalData.lastGeneration.selectedVersion = version
    }
  },

  getVersionById(versionId) {
    const gen = this.globalData.lastGeneration
    if (!gen || !gen.versions) return null
    return gen.versions.find((v) => v.versionId === versionId) || null
  }
})
