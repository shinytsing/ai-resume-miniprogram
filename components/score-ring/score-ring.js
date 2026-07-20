Component({
  properties: {
    score: {
      type: Number,
      value: 0
    },
    size: {
      type: Number,
      value: 160
    },
    color: {
      type: String,
      value: '#007AFF'
    },
    showLabel: {
      type: Boolean,
      value: null
    }
  },

  data: {
    valueFont: 44,
    labelFont: 20,
    sizeClass: 'md',
    labelVisible: true
  },

  observers: {
    'score, color, size, showLabel': function () {
      this.updateLayout()
      this.drawRing()
    }
  },

  lifetimes: {
    ready() {
      this.updateLayout()
      this.drawRing()
    }
  },

  methods: {
    updateLayout() {
      const size = this.data.size || 160
      const showLabel =
        this.properties.showLabel === null || this.properties.showLabel === undefined
          ? size >= 112
          : this.properties.showLabel
      const valueFont = Math.max(22, Math.round(size * 0.3))
      const labelFont = Math.max(18, Math.round(size * 0.14))
      const sizeClass = size >= 120 ? 'lg' : size >= 96 ? 'md' : 'sm'

      this.setData({
        valueFont,
        labelFont,
        sizeClass,
        labelVisible: showLabel
      })
    },

    drawRing() {
      const query = this.createSelectorQuery()
      query
        .select('#scoreCanvas')
        .fields({ node: true, size: true })
        .exec((res) => {
          if (!res || !res[0] || !res[0].node) return

          const canvas = res[0].node
          const ctx = canvas.getContext('2d')
          const dpr = wx.getSystemInfoSync().pixelRatio
          const width = res[0].width
          const height = res[0].height

          canvas.width = width * dpr
          canvas.height = height * dpr
          ctx.scale(dpr, dpr)

          const centerX = width / 2
          const centerY = height / 2
          const lineWidth = Math.max(4, Math.min(width, height) * 0.07)
          const radius = Math.min(width, height) / 2 - lineWidth - 1
          const progress = Math.min(100, Math.max(0, this.data.score)) / 100

          ctx.clearRect(0, 0, width, height)

          ctx.beginPath()
          ctx.arc(centerX, centerY, radius, 0, Math.PI * 2)
          ctx.strokeStyle = 'rgba(60, 60, 67, 0.08)'
          ctx.lineWidth = lineWidth
          ctx.lineCap = 'round'
          ctx.stroke()

          if (progress > 0) {
            ctx.beginPath()
            ctx.arc(
              centerX,
              centerY,
              radius,
              -Math.PI / 2,
              -Math.PI / 2 + Math.PI * 2 * progress
            )
            ctx.strokeStyle = this.data.color
            ctx.lineWidth = lineWidth
            ctx.lineCap = 'round'
            ctx.stroke()
          }
        })
    }
  }
})
