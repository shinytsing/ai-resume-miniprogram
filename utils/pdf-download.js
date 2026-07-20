/** 下载 PDF 并以指定文件名打开（微信临时文件默认名不可读） */
function openPdfWithName(url, displayName) {
  return new Promise((resolve, reject) => {
    if (!url) {
      reject(new Error('缺少 PDF 地址'))
      return
    }

    const safeName = (displayName || 'resume.pdf').replace(/[\\/:*?"<>|]/g, '').trim() || 'resume.pdf'
    const finalName = safeName.toLowerCase().endsWith('.pdf') ? safeName : `${safeName}.pdf`

    wx.downloadFile({
      url,
      success(res) {
        if (res.statusCode !== 200) {
          reject(new Error(`下载失败 (${res.statusCode})`))
          return
        }

        const fs = wx.getFileSystemManager()
        const target = `${wx.env.USER_DATA_PATH}/${finalName}`

        const openFile = (filePath) => {
          wx.openDocument({
            filePath,
            fileType: 'pdf',
            showMenu: true,
            success: () => resolve(filePath),
            fail: (err) => reject(new Error(err.errMsg || '打开失败'))
          })
        }

        fs.access({
          path: target,
          success: () => {
            fs.unlink({
              filePath: target,
              complete: () => copyTemp()
            })
          },
          fail: () => copyTemp()
        })

        function copyTemp() {
          fs.copyFile({
            srcPath: res.tempFilePath,
            destPath: target,
            success: () => openFile(target),
            fail: () => openFile(res.tempFilePath)
          })
        }
      },
      fail(err) {
        reject(new Error(err.errMsg || '下载失败'))
      }
    })
  })
}

module.exports = {
  openPdfWithName
}
