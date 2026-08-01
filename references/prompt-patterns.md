# 提示词模板

这些模板只解决一件事：把已经判断好的任务整理成模型可执行的提示词。替换方括号内容，删除不适用的句子，不要把模板说明写进最终提示词。

## 通用骨架

Create a high-fidelity [medium] for [subject and purpose]. Show [main content/state]. Composition: [layout, hierarchy, framing, and aspect ratio]. Include exact visible text: [copy]. Visual direction: [style, color, lighting, materials, and atmosphere]. Output constraints: [must preserve, must change, and must avoid]. Use realistic Chinese copy where text appears. Do not include placeholder gibberish or unrelated content.

## 新原型或 UI

Create a high-fidelity [platform/device] product prototype screenshot for [product/domain]. Target user: [user]. Goal: [goal]. Screen/state: [screen]. Information architecture: [navigation, primary module, secondary modules, status surfaces, and primary action]. Components and data: [list]. Interaction cue: [state transition or feedback]. Use credible product density, precise spacing, readable typography, coherent icons, and realistic Chinese UI copy. Style: [style]. Aspect ratio: [ratio].

## 参考图保守编辑

Using the provided image as the visual reference, edit only [target region/change]. Preserve every unrelated region: layout, colors, typography feel, spacing, proportions, icons, text, cards, background, and device framing. Match the original visual language. If a mask is provided, edit only the masked area and preserve all unmasked areas exactly. New text: [copy]. Do not introduce unrelated changes.

## 语义或多区域编辑

Using the provided image as the visual reference, edit these regions only:

- Region 1: [semantic location / coordinates] -> [change]
- Region 2: [semantic location / coordinates] -> [change]
- Region 3: [semantic location / coordinates] -> [change]

Preserve every unmasked and unspecified region exactly. Make all changes native to the original product style. Keep unchanged text, layout, colors, spacing, icons, and background. Do not add unrelated content.

## HTML 或画布切片编辑

Using the selected PNG slice from [HTML prototype / large prototype canvas] as the visual reference, preserve the original screen structure, layout density, component hierarchy, spacing, colors, typography feel, and unchanged modules. Slice source: [manifest index / selector / overview number]. Modify only [region or feature]. If a mask is provided, edit only the masked area. Do not introduce canvas annotations, sticky-note text, or unrelated board content.

## 自由重设计

Create a new high-fidelity design for [goal/reference]. Preserve only the product intent and required functions: [requirements]. Reinterpret the layout, hierarchy, copy, and visual style according to [new direction]. Use realistic Chinese copy, production-grade spacing, and a coherent visual system. Avoid generic purple gradients, random neon, meaningless cards, over-rounded card soup, and placeholder gibberish.

## 创意方向

Create a visually ambitious [platform/device] concept for [product/domain]. Product goal: [goal]. Required functions: [functions]. Creative intensity: [level]. Direction: [premium editorial / immersive spatial / motion-first / domain-native / experimental]. Show [composition and interaction state]. Materials and atmosphere: [details]. Keep the interface usable, grounded in the product context, and legible in a still image.
