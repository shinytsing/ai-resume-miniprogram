const TOKEN_KEY = 'auth_token'

function getToken() {
  return wx.getStorageSync(TOKEN_KEY) || ''
}

function setToken(token) {
  if (token) {
    wx.setStorageSync(TOKEN_KEY, token)
  } else {
    wx.removeStorageSync(TOKEN_KEY)
  }
}

function applyUserToApp(user) {
  const app = getApp()
  if (!app || !user) return
  app.globalData.userInfo = {
    ...app.globalData.userInfo,
    nickName: user.nick_name || user.nickName || '',
    avatarUrl: user.avatar_url || user.avatarUrl || '/assets/avatar.png',
    wechatId: user.wechat_id || user.wechatId || '',
    isAuthorized: user.is_authorized !== false && !!(user.nick_name || user.nickName),
    isMember: user.is_member !== false
  }
}

function ensureLogin(api) {
  return new Promise((resolve, reject) => {
    const cached = getToken()
    if (cached) {
      api.setToken(cached)
      api
        .getMe()
        .then((res) => {
          applyUserToApp(res.user)
          resolve(res)
        })
        .catch(() => {
          setToken('')
          doWxLogin(api).then(resolve).catch(reject)
        })
      return
    }
    doWxLogin(api).then(resolve).catch(reject)
  })
}

function doWxLogin(api) {
  return new Promise((resolve, reject) => {
    wx.login({
      success: (res) => {
        if (!res.code) {
          reject(new Error('wx.login 未返回 code'))
          return
        }
        api
          .login(res.code)
          .then((data) => {
            setToken(data.token)
            api.setToken(data.token)
            applyUserToApp(data.user)
            resolve(data)
          })
          .catch(reject)
      },
      fail: (err) => reject(new Error(err.errMsg || '微信登录失败'))
    })
  })
}

module.exports = {
  TOKEN_KEY,
  getToken,
  setToken,
  applyUserToApp,
  ensureLogin
}
