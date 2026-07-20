const { ENV } = require('../config/env')

const NETWORK_PATTERN = /request:fail|CONNECTION|连接|网络|timeout|超时/i

function isNetworkError(err) {
  const msg = (err && (err.errMsg || err.message)) || ''
  return NETWORK_PATTERN.test(msg)
}

function toUserMessage(err, fallback = '操作失败，请稍后重试') {
  if (!err) return fallback

  if (err.userMessage) return err.userMessage

  const msg = err.message || err.errMsg || ''

  if (/超时|timeout/i.test(msg)) {
    return '服务响应较慢，请稍后再试'
  }

  if (isNetworkError(err) || err.code === 'SERVICE_UNAVAILABLE') {
    return ENV === 'dev'
      ? '暂时无法连接本地服务，请稍后重试'
      : '服务暂时不稳定，请检查网络后稍后重试'
  }

  if (/backend|start-daemon|127\.0\.0\.1|localhost|Unprocessable/i.test(msg)) {
    return '服务暂时不可用，请稍后重试'
  }

  if (msg.length > 60) return fallback
  return msg || fallback
}

function showServiceTip(options = {}) {
  const {
    title = '服务暂不可用',
    content = '当前连接不太稳定，可能是网络波动或服务正在重启。请稍后再试，通常片刻即可恢复。',
    retry
  } = options

  wx.showModal({
    title,
    content,
    confirmText: retry ? '重试' : '知道了',
    cancelText: retry ? '稍后再说' : undefined,
    showCancel: !!retry,
    success(res) {
      if (res.confirm && typeof retry === 'function') retry()
    }
  })
}

module.exports = {
  isNetworkError,
  toUserMessage,
  showServiceTip
}
