# 简历优化 - 微信小程序

AI 驱动的 JD 匹配简历生成小程序：上传简历 → 粘贴 JD → 生成多版本匹配简历 → 导出 PDF/JPG。

## 安全说明（重要）

| 内容 | 位置 | 是否进 git |
|------|------|------------|
| DeepSeek API Key / 微信 AppSecret | `backend/.env` | **否** |
| 密钥本机备份 | `~/.config/ai-resume-miniprogram/.env` | 仓库外 |
| 用户简历 / 数据库 / 导出 | `backend/{data,uploads,exports}/` | **否** |
| 个人简历夹具 PDF | `backend/fixtures/*.pdf` | **否** |

```bash
# 备份密钥（防丢失）
./scripts/backup-env.sh

# 恢复密钥（换机或误删 .env）
./scripts/restore-env.sh
```

首次配置：

```bash
cd backend
cp .env.example .env   # 填入 DEEPSEEK_API_KEY、WECHAT_APPID、WECHAT_SECRET
../scripts/backup-env.sh
```

---

## 微信小程序登录

### 流程（已实现）

```
小程序启动 → wx.login() 获取 code
         → POST /api/auth/login { code }
         → 后端 code2Session（openid）
         → 返回 token（30 天有效）
         → 后续请求带 Authorization: Bearer <token>

用户点击头像 → wx.getUserProfile 获取昵称/头像
            → POST /api/auth/profile 同步到后端
```

### 配置

在 `backend/.env` 填入小程序凭证（[微信公众平台](https://mp.weixin.qq.com) → 开发管理 → 开发设置）：

```env
WECHAT_APPID=你的AppID
WECHAT_SECRET=你的AppSecret
```

同时把 `project.config.json` 里的 `appid` 改成你的 AppID。

**本地调试**：未配置 `WECHAT_SECRET` 时自动进入 dev 模式（模拟 openid），微信开发者工具里可正常联调。

**上线前**：必须配置真实 AppSecret，并在公众平台配置服务器域名。

---

## 本地调试（当前默认）

### 1. 启动后端

```bash
cd backend
cp .env.example .env   # 首次：填入 DEEPSEEK_API_KEY
./run.sh
```

后端地址：`http://127.0.0.1:8787`  
健康检查：`http://127.0.0.1:8787/health`

### 2. 启动小程序

1. 微信开发者工具导入本项目
2. `config/env.js` 已设为 `ENV = 'dev'`
3. `project.private.config.json` 已关闭域名校验（`urlCheck: false`）
4. 编译运行

### 3. 主流程

```
进入小程序 → 默认选中最近一份简历
→ 输入/粘贴 JD → 点击「生成匹配简历」
→ DeepSeek：JD 解析 + 简历结构化 + 2~3 版本生成
→ 预览对比 / 长按轻微编辑 → 导出 PDF/JPG
→ 历史记录自动保存（含 JD 与版本）
```

## 切换线上环境

编辑 `config/env.js`：

```javascript
const ENV = 'prod'  // 改为 prod
```

并将 `prod.BASE_URL` 改为线上域名。

## 项目结构

```
├── backend/           # FastAPI + DeepSeek + SQLite
│   ├── main.py
│   ├── deepseek_client.py
│   ├── database.py
│   └── .env           # API Key（勿提交 git；用 scripts 备份）
├── config/env.js      # 小程序环境配置
├── services/api.js    # 统一 API 层
├── scripts/           # 密钥备份 / 恢复
└── pages/             # 小程序页面
```

## API 列表

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/auth/login` | 微信登录 |
| POST | `/api/resume/generate` | 简历生成（DeepSeek） |
| POST | `/api/jd/analyze` | JD 解析 |
| POST | `/api/resume/upload` | 上传简历 |
| POST | `/api/export/pdf` | 导出 PDF |
| POST | `/api/export/jpg` | 导出 JPG |
| GET | `/api/resumes` | 简历列表 |
| GET | `/api/history` | 生成历史 |

## 真机调试

将 `config/env.js` 中 `BASE_URL` 改为你电脑的局域网 IP，例如：

```javascript
BASE_URL: 'http://192.168.1.100:8787'
```

并确保手机与电脑在同一 WiFi。
