# 本地调试夹具

## 固定 JD
- 文件：`jd_social_overseas_qa.txt`
- 岗位：泛娱乐社交出海 · 测试工程师
- 用途：本地生成/排版调试，调好后再回小程序验证

## 固定简历（本地私有，不入库）

真实简历 PDF 与预览图已被 `.gitignore` 排除，请自行放到本目录：

- `resume_sample.pdf`（或你的文件名）
- 上传到小程序后记下 `resume_id`，再用于下方 curl

## 快速复现

```bash
cd backend
# 先通过小程序或 /api/resume/upload 上传简历，拿到 resume_id
curl -s -X POST http://127.0.0.1:8787/api/resume/generate \
  -H 'Content-Type: application/json' \
  -d "$(python3 - <<'PY'
import json
from pathlib import Path
print(json.dumps({
  'jd': Path('fixtures/jd_social_overseas_qa.txt').read_text(),
  'resume_id': 'YOUR_RESUME_ID',
}, ensure_ascii=False))
PY
)"
```

最新预览图目录（本地）：`fixtures/preview_latest/`
