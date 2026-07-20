function formatDate(date) {
  const d = date instanceof Date ? date : new Date(date)
  if (Number.isNaN(d.getTime())) return ''
  return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日`
}

function formatDateFromApi(value) {
  if (!value) return ''
  if (typeof value === 'string' && value.includes('年')) return value
  return formatDate(value)
}

module.exports = {
  formatDate,
  formatDateFromApi
}
