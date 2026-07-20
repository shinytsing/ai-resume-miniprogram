const api = require('../../services/api')
const { transformGenerateResponse, transformResumeList, transformHistoryList } = require('../../utils/transform')
const { toUserMessage, isNetworkError, showServiceTip } = require('../../utils/network-error')
const { openPdfWithName } = require('../../utils/pdf-download')

Page({
  data: {
    jobDescription: '',
    resumes: [],
    selectedResume: {},
    showResumePicker: false,
    generating: false,
    loading: false,
    versions: [],
    history: [],
    expandedHistory: '',
    showToast: false,
    toastMessage: '',
    canGenerate: false,
    generateError: ''
  },

  onShow() {
    const app = getApp()
    const needRefresh = app.globalData.needRefreshResumes
    if (needRefresh) {
      app.globalData.needRefreshResumes = false
    }

    const runLoad = (quiet = false) => {
      this.loadData({ quiet })
    }

    const mustLoad = needRefresh || !this._hasLoadedOnce

    if (!app.globalData.loginReady) {
      app.doLogin()
        .then(() => {
          if (mustLoad) {
            this._hasLoadedOnce = true
            runLoad(false)
          }
        })
        .catch(() => {
          if (this.data.resumes.length === 0) {
            this.setData({ generateError: '登录未就绪，请稍后重试' })
          }
        })
      return
    }

    if (mustLoad) {
      this._hasLoadedOnce = true
      runLoad(needRefresh)
    } else if (app.globalData.loginReady) {
      this.refreshHistory()
    }
  },

  async refreshHistory() {
    try {
      const historyRes = await api.getHistory()
      this.setData({ history: transformHistoryList(historyRes) })
    } catch (err) {
      console.warn('刷新历史记录失败', err)
    }
  },

  async loadData(options = {}) {
    const quiet = options.quiet
    const app = getApp()
    if (!quiet) {
      this.setData({ loading: true, generateError: '' })
    }
    try {
      const [resumeRes, historyRes] = await Promise.all([
        api.getResumes(),
        api.getHistory()
      ])
      const resumes = transformResumeList(resumeRes)
      const history = transformHistoryList(historyRes)
      const selectedResume = app.globalData.pendingSelectResumeId
        ? resumes.find((r) => r.id === app.globalData.pendingSelectResumeId) || resumes[0] || {}
        : this.data.selectedResume.id
          ? resumes.find((r) => r.id === this.data.selectedResume.id) || resumes[0] || {}
          : resumes[0] || {}

      if (app.globalData.pendingSelectResumeId) {
        app.globalData.pendingSelectResumeId = ''
      }

      this.setData({
        resumes,
        history,
        selectedResume,
        loading: false,
        canGenerate: this.checkCanGenerate(this.data.jobDescription, selectedResume)
      })
    } catch (err) {
      this.setData({ loading: false })
      const msg = toUserMessage(err, '加载失败，请稍后重试')
      this.showToastMsg(`❌ ${msg}`)
      if (isNetworkError(err) || err.code === 'SERVICE_UNAVAILABLE') {
        showServiceTip({ retry: () => this.loadData() })
      }
    }
  },

  checkCanGenerate(jobDescription, selectedResume) {
    return jobDescription.trim().length >= 10 && !!selectedResume.id
  },

  onJobInput(e) {
    const jobDescription = e.detail.value
    this.setData({
      jobDescription,
      generateError: '',
      canGenerate: this.checkCanGenerate(jobDescription, this.data.selectedResume)
    })
  },

  toggleResumePicker() {
    this.setData({ showResumePicker: !this.data.showResumePicker })
  },

  selectResume(e) {
    const id = e.currentTarget.dataset.id
    const selectedResume = this.data.resumes.find((r) => r.id === id) || {}
    this.setData({
      selectedResume,
      showResumePicker: false,
      canGenerate: this.checkCanGenerate(this.data.jobDescription, selectedResume)
    })
  },

  goUpload() {
    wx.navigateTo({ url: '/pages/upload/upload' })
  },

  async handleGenerate() {
    if (this.data.generating) return

    const jd = (this.data.jobDescription || '').trim()
    const resumeId = this.data.selectedResume && this.data.selectedResume.id

    if (!resumeId) {
      wx.showToast({ title: '请先上传并选择简历', icon: 'none' })
      return
    }
    if (jd.length < 10) {
      wx.showToast({ title: 'JD 至少输入 10 个字', icon: 'none' })
      return
    }

    this.setData({ generating: true, versions: [], generateError: '' })

    try {
      const response = await api.generateResume(jd, resumeId)
      const result = transformGenerateResponse(response, jd, resumeId)

      const app = getApp()
      app.setLastGeneration({
        ...result,
        jd,
        resume_id: resumeId
      })

      if (result.versions.length > 0) {
        app.setSelectedVersion(result.versions[0])
      }

      this.setData({
        generating: false,
        versions: result.versions
      })

      const historyRes = await api.getHistory()
      const history = transformHistoryList(historyRes)
      this.setData({
        history,
        expandedHistory: history.length ? history[0].id : ''
      })

      this.showToastMsg(`✅ 已生成 ${result.versions.length} 个优化版本`)
    } catch (err) {
      const msg = toUserMessage(err, '生成失败，请稍后重试')
      this.setData({
        generating: false,
        generateError: msg
      })
      this.showToastMsg(`❌ ${msg}`)
    }
  },

  toggleHistory(e) {
    const id = e.currentTarget.dataset.id
    this.setData({
      expandedHistory: this.data.expandedHistory === id ? '' : id
    })
  },

  goHistoryDetail(e) {
    const historyId = e.currentTarget.dataset.historyId || e.currentTarget.dataset.id
    wx.navigateTo({
      url: `/pages/history-detail/history-detail?id=${historyId}`
    })
  },

  onHistoryPreview(e) {
    const { historyId, versionId, name, score } = e.currentTarget.dataset
    if (!historyId || !versionId) {
      wx.showToast({ title: '无法打开预览', icon: 'none' })
      return
    }
    wx.navigateTo({
      url: `/pages/preview/preview?versionId=${versionId}&generationId=${historyId}&name=${encodeURIComponent(name || '优化版本')}&score=${score || 0}`
    })
  },

  onPreview(e) {
    const { version } = e.detail
    const app = getApp()
    app.setSelectedVersion(version)
    const gen = app.globalData.lastGeneration || {}
    const genId = gen.generation_id || ''
    const resumeId = version.resumeId || gen.resume_id || this.data.selectedResume.id || ''
    wx.navigateTo({
      url: `/pages/preview/preview?versionId=${version.versionId}&name=${encodeURIComponent(version.name)}&score=${version.score}&generationId=${genId}&resumeId=${resumeId}`
    })
  },

  async onExport(e) {
    const { version } = e.detail
    const app = getApp()
    app.setSelectedVersion(version)

    const directPdf = version.pdfUrl
    if (directPdf) {
      this.showToastMsg(`📄 正在打开「${version.name}」...`)
      openPdfWithName(directPdf, version.pdfDisplayName)
        .then(() => this.showToastMsg('✅ 已打开 PDF'))
        .catch(() => this.showToastMsg('❌ 打开失败'))
      return
    }

    this.showToastMsg(`📄 正在导出「${version.name}」...`)

    try {
      const payload = {
        resume_id: version.resumeId || this.data.selectedResume.id,
        role_type: version.role_type,
        resume: version.resume,
        generation_id: (app.globalData.lastGeneration && app.globalData.lastGeneration.generation_id) || '',
        version_id: version.versionId
      }

      const pdfRes = await api.exportPDF(payload)
      const pdfUrl = pdfRes.url || pdfRes.pdf_url
      const displayName = pdfRes.display_name || pdfRes.displayName || version.pdfDisplayName
      if (pdfUrl) {
        await openPdfWithName(pdfUrl, displayName)
      }
      this.showToastMsg('✅ 导出成功')
    } catch (err) {
      this.showToastMsg(`❌ ${err.message || '导出失败'}`)
    }
  },

  showToastMsg(message) {
    this.setData({ showToast: true, toastMessage: message })
    setTimeout(() => {
      this.setData({ showToast: false })
    }, 2500)
  }
})
