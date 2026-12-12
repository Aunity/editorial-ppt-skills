# 场景格式：editable-deck-scene/v1

场景坐标是固定画布的逻辑单位，不是缩放后的浏览器像素。所有页共用 canvas.width/height，并与模板纵横比一致。路径相对于 scene.json；图像必须位于 asset_root 内。

最小结构：

    {
      "format": "editable-deck-scene/v1",
      "canvas": {"width": 1600, "height": 900},
      "asset_root": "public",
      "font": "Arial",
      "title": "Example presentation",
      "template": {"base_slide": 1, "keep_shapes": ["Brand label"]},
      "slides": [{
        "id": "slide-1",
        "warnings": [],
        "items": [{
          "type": "text", "name": "Title",
          "text": "An illustrative workflow",
          "x": 80, "y": 100, "w": 1200, "h": 70,
          "fontSize": 48, "fontWeight": 600, "color": "#20364b"
        }],
        "notes": "Illustrative example."
      }]
    }

template.base_slide 为从 1 开始的模板正文页编号；该页的布局和背景被复用。keep_shapes 用模板检查得到的精确对象名称，支持图片、简单形状、线与文字。图表、复杂组、带外部关系的对象需要单独处理。旧模板示例页和旧分节导航不会作为内容保留。

## item 类型

除 group 外均有 x/y/w/h，w/h 应为正数。name 为选择窗格中的名称。

- **text** 使用 text、fontSize、fontWeight 或 bold、color，可选 font、align（left/center/right）、letterSpacing、rotation。font 指单个字体家族，默认继承场景的 font。捕获中的 90° 文本使用旋转后包围盒，脚本还原其布局。多行文字可由一个文本框表达，复杂行内样式可拆成相邻文本框。
- **image**：src 为本地素材相对路径；fit 为 contain 或 fill，alt 可选。SVG 文件按原生图形转换，普通位图作为独立图片嵌入。
- **svg**：svg 为完整 SVG 字符串；按 viewBox 保持比例适配。
- **rect / ellipse**：fill、stroke、lineWidth；rect 可用 radius。
- **box**：用于 HTML 背景与边框，含 fill、radius、borders；每个边有 side（Top/Right/Bottom/Left）、width、color、style=solid。
- **group**：items 为子项列表，坐标仍为画布绝对坐标；name 和 alt 用于组名与说明。

捕获器不理解页面叙事，不会自动决定标题或模板位置；这些是设计工作。warnings 记录不支持的 CSS/效果，处理相应元素后在项目记录中说明修改，再更新场景。

图形类型描述转换能力。按 [编辑式排版](../../iterative-slide-deck/references/editorial-design.md) 设计时，只用必要的分隔线和承载信息的图形。不要用 box 或带圆角的 rect 包裹内容。

图片或字体外部依赖、CSS 伪元素、复杂裁切与阴影应显式处理。不要直接删除警告来获得“成功导出”。
