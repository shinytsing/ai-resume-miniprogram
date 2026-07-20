/** 环境：dev 本地测试 | prod 线上 */
const ENV = 'dev'

const CONFIG = {
  dev: {
    // 必须用 127.0.0.1：微信开发者工具访问 localhost 可能走 IPv6 导致连接失败
    BASE_URL: 'http://127.0.0.1:8787'
  },
  prod: {
    BASE_URL: 'https://YOUR_BACKEND_DOMAIN'
  }
}

const current = CONFIG[ENV] || CONFIG.dev

/** 后端 Base URL */
const BASE_URL = current.BASE_URL

/** 请求超时（毫秒），生成可能较慢 */
const REQUEST_TIMEOUT = 120000

/** 上传超时（毫秒） */
const UPLOAD_TIMEOUT = 120000

module.exports = {
  ENV,
  BASE_URL,
  REQUEST_TIMEOUT,
  UPLOAD_TIMEOUT
}
