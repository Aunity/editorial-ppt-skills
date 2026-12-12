# Editorial PPT Skills

一套中文演示稿制作技能，支持从材料整理、逐页 HTML 预览，到按指定模板交付可编辑的 PowerPoint。也可以直接用现有材料制作 PPTX。

![三页合成示例，依次展示社区图书馆的入馆占比、分时比较和延时开放建议](docs/preview.png)

示例用同一组模拟数据回答一个问题。社区图书馆是否应该晚一点闭馆？第一页突出最后一小时的入馆占比，第二页用相同尺度比较四个时段，第三页说明还缺什么证据，以及如何试行。

## 从哪里开始

| 需要完成的工作 | 使用的技能 |
| --- | --- |
| 整理材料、检查表述、设计页面、浏览器预览和局部修订 | [iterative-slide-deck](skills/iterative-slide-deck/SKILL.md) |
| 检查模板、生成原生文字和图形、渲染并验证编辑回存 | [template-editable-pptx](skills/template-editable-pptx/SKILL.md) |

将 [skills](skills/) 下的两个目录一起安装到客户端的技能目录，保留原名和同级关系。它们共用设计规范和文案检查。已有同名技能时先比较本地修改。也可以直接在仓库中让助手读取上表的入口文件。

例如，在能识别技能的会话中输入以下任一请求。

> 使用 $iterative-slide-deck 把这份调研整理成给决策者看的演示稿。突出关键发现和比较条件，提供逐页 HTML 预览。

> 使用 $template-editable-pptx 把这份材料做成可编辑的 PPTX。沿用所附模板的标识和页面尺寸，按叙事重新排版，保留数据和单位。

## 五项设计要求

1. **开放排版**　用留白、对齐、字号和细线分组，禁用侧边色条卡片、圆角容器、重复卡片网格和悬浮阴影。
2. **让视觉元素传达信息**　去掉无意义的渐变、发光、玻璃拟态、几何装饰、胶囊标签和成排图标。
3. **编辑式构图**　用统一基线、非对称构图、字号对比与负空间引导阅读。
4. **统一配色和字体**　原则上使用一种主色、一种强调色及中性色，字体家族至多两种。
5. **按叙事选择版式**　让结论、比较、过程和决策各有阅读顺序，避免反复套用同一结构。

[完整规范](skills/iterative-slide-deck/references/editorial-design.md) 包含排版取舍、模板处理和视觉验收方法。制作时逐页看实际渲染，再并排看整套缩略图。

## 本地试用

直接打开 [示例目录](skills/iterative-slide-deck/assets/starter/) 中的 `index.html`，用左右方向键翻页。示例使用 Noto Serif CJK SC 和 Noto Sans CJK SC。没有这两种字体时，浏览器可能替换字形。

运行完整示例需要 Python 3.10、Chromium、LibreOffice 和上述字体。在仓库根目录可用以下命令创建隔离环境并安装已验证的 Python 依赖。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m playwright install chromium
.venv/bin/python tests/check_starter.py
```

测试会生成一份空白宽屏模板，捕获三页 HTML，导出 PPTX，并用 LibreOffice 生成 PDF 和逐页 PNG。每次运行将结果保存在独立的 `qa/starter-*/` 目录。比较其中的 `html/` 和 `pptx/` 可检查页面变化。脚本验证示例的字体、文字颜色、数据比例和编辑回存，视觉焦点与全稿节奏仍需看图判断。

## 导出自己的演示稿

参考 [执行指南](skills/template-editable-pptx/references/execution.md)、[场景格式](skills/template-editable-pptx/references/scene-format.md) 和 [SVG 转换范围](skills/template-editable-pptx/references/svg-and-ooxml.md)。示例中的条形图导出为可拆分的形状和原生文字，无内嵌数据工作簿。复杂图片中的文字不会自动变成文本框。字体未嵌入时，请在最终演示设备上复核换行和字形。

把实际项目的原稿、模板和导出文件放在自己的工作目录。仓库中的示例仅使用合成内容。

## 许可证

本项目采用 [MIT 许可证](LICENSE)。
