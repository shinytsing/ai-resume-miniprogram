const api = require('../../services/api')
const { toUserMessage } = require('../../utils/network-error')

Page({
  data: {
    uploadStatus: 'idle',
    fileName: '',
    progress: 0,
    errorMessage: '',
    resumeId: '',
    tips: [
      '请确保简历内容清晰完整',
      '建议使用 PDF 格式以获得最佳解析效果',
      '上传后可在「我的」页面管理简历',
      '优化将基于上传的简历内容生成'
    ]
  },

  chooseFile() {
    wx.chooseMessageFile({
      count: 1,
      type: 'file',
      extension: ['pdf', 'doc', 'docx'],
      success: (res) => {
        const file = res.tempFiles[0]
        if (file.size > 10 * 1024 * 1024) {
          this.setData({
            uploadStatus: 'error',
            errorMessage: '文件大小超过 10MB 限制'
          })
          return
        }
        this.uploadFile(file.path, file.name)
      },
      fail: () => {
        wx.showToast({ title: '请选择文件', icon: 'none' })
      }
    })
  },

  uploadFile(filePath, fileName) {
    this.setData({
      uploadStatus: 'uploading',
      fileName,
      progress: 0,
      errorMessage: '',
      resumeId: ''
    })

    api.uploadResume.onProgress = (progress) => {
      this.setData({ progress: Math.min(progress, 99) })
    }

    api
      .uploadResume(filePath, fileName)
      .then((body) => {
        this.setData({
          uploadStatus: 'success',
          progress: 100,
          resumeId: body.resume_id
        })
      })
      .catch((err) => {
        this.setData({
          uploadStatus: 'error',
          errorMessage: toUserMessage(err, '上传失败，请稍后重试')
        })
      })
      .finally(() => {
        api.uploadResume.onProgress = null
      })
  },

  confirmUpload() {
    if (this.data.uploadStatus !== 'success') return
    const app = getApp()
    app.globalData.needRefreshResumes = true
    // 自动选中刚上传的简历
    if (this.data.resumeId) {
      app.globalData.pendingSelectResumeId = this.data.resumeId
    }
    wx.showToast({ title: '添加成功', icon: 'success' })
    setTimeout(() => wx.navigateBack(), 600)
  }
})
