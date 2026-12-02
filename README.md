# Yangrurui's Paper Notes

个人主页与论文精读笔记库，托管于 `https://yangrurui.github.io`。

## 日常新增论文解析

1. 将写好的独立 `.html` 文件放入 `notes/<分类>/` 目录（例如 `notes/locomotion/xxx.html`、`notes/vla/xxx.html`）。
2. 提交并推送到 GitHub：
   ```bash
   git add .
   git commit -m "Add note: <论文简称>"
   git push
   ```
3. GitHub Actions 会自动运行 `scripts/build_index.py` 生成索引，约 15 秒后自动发布上线。

## 本地预览

```bash
python3 scripts/build_index.py
python3 -m http.server 8000
# 浏览器打开 http://localhost:8000
```

## 可选元信息标签

脚本会自动读取 HTML 的 `<title>`、`<h1>`、`<h2>` 和正文摘要，也支持在 `<head>` 中手动补充更精确的元信息：

```html
<meta name="note-title" content="自定义展示标题" />
<meta name="description" content="一句话核心总结" />
<meta name="category" content="人形运动控制" />
<meta name="tags" content="Humanoid, Flow Matching, RL" />
<meta name="date" content="2026-12-02" />
<meta name="arxiv" content="2611.41517" />
```

目录名到中文分类名的映射可在 `categories.json` 中自由增删；未配置的目录名会直接按原目录名展示。
