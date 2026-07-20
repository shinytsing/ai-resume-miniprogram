const api = require('../../services/api')
const { transformHistoryItem } = require('../../utils/transform')
const { formatDateFromApi } = require('../../utils/format')
const { openPdfWithName } = require('../../utils/pdf-download')

Page({
  data: {
    record: null,
    exports: [],
    loading: true
  },

  onLoad(options) {
    this.fetchHistory(options.id)
  },

  async fetchHistory(id) {
    this.setData({ loading: true })
    try {
      const response = await api.getHistoryById(id)
      const record = transformHistoryItem(response.item || response)
      const exports = (response.exports || response.export_records || []).map((item, index) => ({
        id: item.id || `e${index}`,
        name: item.display_name || item.name || item.role_type || '导出文件',
        format: (item.format || 'PDF').toUpperCase(),
        date: formatDateFromApi(item.date || item.created_at || record.date)
      }))

      this.setData({
        record,
        exports: exports.length
          ? exports
          : record.versions.slice(0, 1).map((v, i) => ({
              id: `e${i}`,
              name: v.name,
              format: 'PDF',
              date: record.date
            })),
        loading: false
      })
    } catch (err) {
      this.setData({ record: null, loading: false })
      wx.showToast({ title: err.message || '加载失败', icon: 'none' })
    }
  },

  goPreview(e) {
    const { id, name, score, roleType, historyId } = e.currentTarget.dataset
    const genId = historyId || this.data.record.id
    wx.navigateTo({
      url: `/pages/preview/preview?versionId=${id}&generationId=${genId}&name=${encodeURIComponent(name)}&score=${score}`
    })
  },

  goBack() {
    wx.navigateBack()
  }
})
