# 执行指南

脚本仅是可复用助手；复杂版式可直接用原生演示库实现。输出写入用户的目标项目，不写回技能目录。

## 环境

Python 3.10+。已验证的核心版本为 python-pptx 1.0.2、lxml 6.1.1、Pillow 12.3.0、numpy 1.26.4、fontTools 4.63.0、PyMuPDF 1.28.0。部分辅助脚本使用 python-pptx 的 OOXML 接口，升级版本时需要重新做实际导出和回存检查。

HTML 捕获使用 Python Playwright 和已安装的 Chromium；若环境已有浏览器工具，可读取 scripts/capture_dom.js，在其 page.evaluate 中执行同样的捕获函数，保存返回场景。检查图像路径的本地映射。

PDF 渲染需要本机 LibreOffice 或受支持的 Office 渲染器。缺少组件时使用项目隔离环境；不要为了转换文件升级共享环境。受沙箱限制的渲染应通过环境的正常权限机制处理，不能把退出码成功当作 PDF 已生成。

## 常用命令

    python <skill-dir>/scripts/inspect_template.py template.pptx \
      --output work/template-inspection.json

捕获单个或多个已导航到的页面；每个 URL 中只捕获匹配且可见的 slide：

    python <skill-dir>/scripts/capture_html.py \
      --url 'http://localhost:<port>/?export#slide-1' \
      --selector '.slide' --asset-root work/public \
      --output work/scene.json --screenshots work/qa/html

可重复 --url 捕获其他页。图片 URL 默认相对于页面所在目录映射到 asset-root；若使用站点根路径资源，显式设置 --asset-url-prefix / 并指定相应文件根目录。外部或 data/blob 图片先按实际授权保存到项目。

捕获器使用第一页根元素 CSS 字体列表的首选具体字体作为场景 font，若为通用族则回退到 Arial。不同的 HTML 文字字体写入相应文本项的 font。SVG 标签统一使用场景字体。这里记录的是样式声明，无法保证目标机器上存在字体。检查两种字体的分工、中英文字形与实际回退情况，必要时在场景中同时调整全局和局部字体。

编辑 scene.json 中的模板对象、文本和必要的位置；所有捕获警告应经处理。然后构建：

    python <skill-dir>/scripts/build_pptx.py --scene work/scene.json \
      --template template.pptx --output work/final.pptx

输出既存时使用新文件名；用户已授权修订同一输出时可传 --overwrite。脚本始终拒绝覆盖模板本身。

    python <skill-dir>/scripts/render_validate.py work/final.pptx \
      --scene work/scene.json --output-dir work/qa/pptx

生成 PDF、逐页 PNG、渲染日志和 validation.json。报告中 visual_review=pending 是提醒人工看图；完成后在项目验收记录中写明实际观察，不将它提前改成通过。

## 可编辑性与显示检查

核对场景文字能在 PPTX 对象中找到，关键数值与单位能在最终渲染中读到；检查对象类型和原生文本数量，并对副本做改字、改形状、保存重开。统计数量不是质量本身。

检查所有页，不只看封面。字体被替代时尤其关注标题换行和数字间距。形状拆分后容易出现透明度、连接线末端、背景填充与分组边界变化，应对照原稿检查。

最后验证交付链接/文件，而不是只验证工作目录中的中间稿。若提供本地下载，将 PPTX/PDF 复制到已授权的专用公开目录，确认内容类型、大小及哈希与最终产物一致。
