Component({
  properties: {
    version: {
      type: Object,
      value: {}
    },
    delay: {
      type: Number,
      value: 0
    }
  },

  data: {
    expanded: false
  },

  methods: {
    toggleHighlights() {
      this.setData({ expanded: !this.data.expanded })
    },

    onPreview() {
      this.triggerEvent('preview', { version: this.data.version })
    },

    onExport() {
      this.triggerEvent('export', { version: this.data.version })
    }
  }
})
