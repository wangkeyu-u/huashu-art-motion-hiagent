# 在 HiAgent 生成和交付动画

兼容版以花叔 huashu-art-motion 1.3.1 为基础。包内提供七种解说模板、绘图库和转场。包内保留原版字体及字重。浏览器也会为超出子集的字使用系统字体。原版的桌面渲染、语音复刻、批量参考片分析和示范影片需另用具备相应能力的工具。样片入口见[解说示范](offline-showcases.md)。

## 构建与交付

- 把 Skill ZIP 导入 HiAgent，添加到要使用的智能体。运行路径需要能读取 Skill 目录、执行 Python 脚本并交付生成的 HTML。
- 用 `python3 "<skill>/scripts/build_html.py" --demo chart --out "<工作目录>/chart.html"` 验证文件链路。构建命令也可直接在 Python 沙箱用系统解释器调用。构建只使用 Python 3.9+ 标准库。断网沙箱从 Skill 读取随包脚本、字体和示例，成品也可离线打开。
- 构建前把上传素材、截图、角色帧和录音保存为本地文件。只有网页或媒体链接时，先请用户上传文件。JSON 中的相对路径以各自文件所在目录为基准，绝对路径也可用。
- HTML 内嵌字体、脚本和素材。若平台预览不执行 JavaScript，下载 HTML 后在 Chrome 或 Edge 里打开。导出是实时编码，保持页面在前台。生成后点击下载 MP4 或 WebM。透明画面可保存带 alpha 的 PNG。
- 录音支持浏览器能解码的 WAV、MP3、M4A、Ogg。音轨从时间轴零点开始，导出随画面时长结束，短音频结束后续画面保持静音。先在浏览器播放检查同步。
- 带视频素材的分镜，可把已提取的 PNG、JPEG、WebP 帧写进原版 `cues[].frames`，目录或文件列表均可。目录按文件名排序。这里的原生视频导出使用客户端编码，实际帧率取决于浏览器和设备。最长边超过 1920 的画面会按比例缩小为视频，PNG 保存原尺寸。
- 源码与素材可留在任务目录供修订。发布仅用已配置的文件产物工具。

## 动画背景

在 `project.json` 或文件分析的 `plan.json` 根级写 `"background": "blueprint"`，或给某个 `shots[]` 项设置自己的背景。直接构建解说片段时，`spec.json` 根级同样支持 `background`。优先级为命令行 `--background`、逐镜设置、片段 spec、整片设置。逐镜写 `null` 可以恢复模板原本的背景。自定义背景与 `alpha: true` 分开使用。

| 想要的背景 | `background` 的值 |
| --- | --- |
| 深蓝聚光 | `"midnight"` |
| 蓝色工程网格 | `"blueprint"` |
| 暖色纸纹 | `"paper"` |
| 紫红暮色渐变 | `"dusk"` |
| 薄荷色与淡点阵 | `"mint"` |
| 品牌纯色 | `"#14263d"` |
| 自配渐变和纹理 | `{"type":"linear","colors":["#15294a","#48295f"],"angle":120,"pattern":"dots"}` |
| 上传的照片 | `{"type":"image","path":"背景.jpg","scrim":"#101827","opacity":0.72}` |

- `linear` 和 `radial` 支持 2–5 个色值。线性渐变默认 `135` 度，`90` 度向右。任何背景对象可选加 `"pattern":"grid"`、`"dots"` 或 `"grain"`。
- 图片支持本地 PNG、JPEG、WebP，相对路径以写该配置的 JSON 所在目录为准。图片等比铺满并内嵌，默认盖 72% 深色蒙层。浅色照片可改用浅色蒙层，例如 `"scrim":"#fff9ee"`。优先使用同明暗范围的几个渐变色，以便模板自动搭配文字。
- 图片可指定 `"focus":[0.73,0.61]` 和 `"zoom":[1,1.09]`。焦点是从原图左上角量起的横、纵比例，缩放是镜头开始和结束时的放大倍数。默认居中、静止。以人物脸部或产品为焦点，切换画幅时保留主体；希望镜头缓缓拉远时交换两个倍数。档案调查的照片摘句会在焦点对侧排字，横屏避开左右主体，竖屏避开上下主体。
- 背景随画面进入转场、PNG 和视频导出。满幅截图本身会挡住它，需要留出四周空间时使用片段的 `contain` 布局。示范片 `--showcase` 用于对照固定画面，制作新内容时用 `--spec` 或 `--project`。

```bash
python3 "<skill>/scripts/build_html.py" --demo chart --background dusk --out "chart.html"
```

## 混合分镜

项目时钟和画幅由项目级 `width`、`height`、`fps` 决定。解说片段 JSON 的 `duration` 算作镜长。自定义场景的秒数写在 `duration`。场景镜头需要填写 `scene` 与本地 `script`。参数化解说支持竖屏。

```json
{
  "title": "产品动画",
  "width": 1280,
  "height": 720,
  "fps": 30,
  "audio": "narration.mp3",
  "assets": {"photo": "product.png"},
  "shots": [
    {"scene": "opening", "script": "opening.js", "duration": 2.5},
    {"spec": "chart.json", "transition": {"type": "ripple", "dur": 0.45, "punch": false}}
  ]
}
```

`transition` 写在进入的镜头上。名称见 `scripts/engine/transitions.js`，不写时硬切，另可设置 `delay` 和 `punch`。转场在进入镜内发生，不增加总时长。统一画幅后再按留白与字幕区调整片段中的像素参数。

自定义 `opening.js` 的最小结构：

```js
window.SCENES.opening = {
  draw(context, localTime, filmTime, images, previous, background) {
    const { W, H } = window.STAGE;
    if (!background) {
      context.fillStyle = "#efe3c7";
      context.fillRect(0, 0, W, H);
    }
    const progress = window.U.ss(0, 1.2, localTime);
    const image = images.photo;
    const scale = Math.min(W * 0.55 / image.width, H * 0.72 / image.height);
    const width = image.width * scale;
    const height = image.height * scale;
    context.drawImage(image, W * (0.15 + 0.07 * progress), (H - height) / 2, width, height);
  }
};
```

- `localTime` 是镜内时间，上一镜在转场中会继续得到新的时间。用有种子的 `U.rng`，同一时刻应得到同一画面。
- 第六个参数 `background` 存在时，引擎已画好全幅背景。自定义场景这时只画内容层，可用 `window.MOTION_BACKGROUND.palette(background)` 获取适合当前底图的字色。
- 插值请写 `U.lerp(a, b, progress)`。运行时也提供全局 `lerp(a, b, progress)`，兼容 HiAgent 生成的旧场景代码。
- `images` 是项目级素材表，只有实际保存到本地的图片会被内嵌。需要布局框、图文、曲线或材质时，可复用 `scripts/engine/lib/` 中已有函数。
- 如果场景代码运行时才拼出字体名，在项目的 `"fonts"` 数组明确列出这些字体名。随包字体名见 `scripts/engine/lib/fonts.js`。

- `--spec` 可重复。若启用透明项目，写 `"alpha": true`，片段显式声明的 alpha 要一致。批量混合前逐镜确认文字与方向。
- 可用 `python3 "<skill>/scripts/storyboard_lint.py" "镜头表.md"` 辅助检查镜头表，口播稿用 `--script "文稿.txt"`。构建已调用原版片段 lint。浏览器可用时，还要实际拉动时间轴并播放，检查标签、转场、缺帧和空白。

上游出处：[alchaincyf/huashu-art-motion](https://github.com/alchaincyf/huashu-art-motion)。代码沿用 MIT，随包字体保留各自许可。随包工程可以生成离线示范 HTML。
