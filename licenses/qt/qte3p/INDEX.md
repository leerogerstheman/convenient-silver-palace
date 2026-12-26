# Qt WebEngine 第三方许可原文：本地导航索引（项目自编，非 Qt 官方原文）

> **归档路径说明**：已为 Windows 打包缩短归档路径；原始文本字节未改。为避开 PyInstaller one-folder 在 Windows `MAX_PATH` 下复制超长 Qt 文档名失败，`licenses/qt/qtwebengine-3rdparty/` 下 126 个 Qt WebEngine 第三方许可 HTML 快照已整体移入 `licenses/qt/qte3p/`，文件名由 `qtwebengine-3rdparty-<slug>.html` 改为 `qte3p-<short>.html`。只改归档文件名/位置，**126 个 HTML 与官方索引的字节数、SHA-256 和正文均未改动**。
>
> **性质与口径**：本文件是 CSP 打包集成本项目生成的本地导航与旧名对照，**不是 Qt 官方文档，不是法律意见，也不构成法务清权或“最终包已完整审计/合规”的结论**。本索引指向的原文仍是历史参考样本采集的官方文档快照；当前清单仍是历史参考样本盘点，不是最终优化 one-folder 的完整审计，未为干净环境较新版本依赖重新采集文本，GPL-only/商业 Qt、LGPLv3/GPL 源码与可替换义务、Chromium notices、OCR 模型权重、OK-SP、游戏素材等风险继续保留。

## 怎么查

- 本地点下列任一条目即可打开对应 Qt 官方 HTML 原文（文件在 `licenses/qt/qte3p/`，与本索引同目录）。
- 机器可读的完整映射在 [`manifest.json`](../../manifest.json) 的 `archive_path_shortening` 与 `license_texts[*]`：`path` 是新短路径，`original_path` 是旧归档路径，`original_filename` 是 Qt 原始文件名，`official_title` 是官方页面 `<title>` 的解码文本（含 `| Qt WebEngine 6.140.1` 后缀），`url` 是原始官方来源 URL，`bytes`/`sha256` 与改名前的值完全相同。
- 相关交付文档：[根通知 THIRD_PARTY_NOTICES.md](../../../THIRD_PARTY_NOTICES.md)、[来源与校验台账 SOURCES.md](../../SOURCES.md)、[机器可读清单 manifest.json](../../manifest.json)。
- 官方索引快照 [`qtwebengine-3rdparty-index.html`](../qtwebengine-3rdparty-index.html) 作为 Qt 原文原件保持字节不变；它内部的相对 `href` 仍是 Qt 上游原始文件名（未改写官方原文），所以原索引里的相对链接不会直接落到新文件名。本地浏览请用本索引；validator 会核对官方索引列出的 126 个原始文件名全部能通过 manifest 映射到存在且哈希一致的短路径文件。

## 缩短规则（摘要）

- 数量：126 个 Qt 官方第三方 HTML 快照全部移入 `licenses/qt/qte3p/`，命名 `qte3p-<short>.html`。
- `<short>`：取 Qt 原文件名去掉前缀 `qtwebengine-3rdparty-` 与后缀 `.html` 的原 slug；长度不超过 51 字符时原样保留；更长的 slug 仅截短到“不超过 51 字符、以连字符为词边界的最长前缀”。不造新词、不改写正文。共 8 个 slug 被截短，无重名冲突；逐条原名与现名见下列清单及 manifest。
- 结果：全部 185 个登记文本的包内相对路径 `_internal/<path>` 最长 89 字符（改名前 208），文件名（basename）最长 61 字符（改名前 165）；超过 90 字符的路径 0 个，超过 100 字符的 0 个。
- 另 5 个仍偏长的纯文本许可已移到各自发行版归档目录的 `short/` 子目录，详见 manifest `archive_path_shortening.other_relocations`；其余原文路径未动。

## 原文列表（126 条，按 Qt 原文件名排序）

每项格式：`序号. [官方页面 <title> 全文](本地短文件名) — 原文件名；官方 URL`。

1. [Abseil | Qt WebEngine 6.140.1](qte3p-abseil.html) — 原文件名 `qtwebengine-3rdparty-abseil.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-abseil.html>
2. [Acorn, a tiny, fast JavaScript parser written in JavaScript. | Qt WebEngine 6.140.1](qte3p-acorn-a-tiny-fast-javascript-parser-written-in.html) — 原文件名 `qtwebengine-3rdparty-acorn-a-tiny-fast-javascript-parser-written-in-javascript.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-acorn-a-tiny-fast-javascript-parser-written-in-javascript.html>
3. [Alliance for Open Media Video Codec | Qt WebEngine 6.140.1](qte3p-alliance-for-open-media-video-codec.html) — 原文件名 `qtwebengine-3rdparty-alliance-for-open-media-video-codec.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-alliance-for-open-media-video-codec.html>
4. [Almost Native Graphics Layer Engine | Qt WebEngine 6.140.1](qte3p-almost-native-graphics-layer-engine.html) — 原文件名 `qtwebengine-3rdparty-almost-native-graphics-layer-engine.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-almost-native-graphics-layer-engine.html>
5. [Android Explicit Synchronization | Qt WebEngine 6.140.1](qte3p-android-explicit-synchronization.html) — 原文件名 `qtwebengine-3rdparty-android-explicit-synchronization.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-android-explicit-synchronization.html>
6. [Anti-Grain Geometry | Qt WebEngine 6.140.1](qte3p-anti-grain-geometry.html) — 原文件名 `qtwebengine-3rdparty-anti-grain-geometry.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-anti-grain-geometry.html>
7. [BoringSSL | Qt WebEngine 6.140.1](qte3p-boringssl.html) — 原文件名 `qtwebengine-3rdparty-boringssl.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-boringssl.html>
8. [Brotli | Qt WebEngine 6.140.1](qte3p-brotli.html) — 原文件名 `qtwebengine-3rdparty-brotli.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-brotli.html>
9. [C++ Big Interger Library | Qt WebEngine 6.140.1](qte3p-c-big-interger-library.html) — 原文件名 `qtwebengine-3rdparty-c-big-interger-library.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-c-big-interger-library.html>
10. [C++ Signal/Slot Library | Qt WebEngine 6.140.1](qte3p-c-signal-slot-library.html) — 原文件名 `qtwebengine-3rdparty-c-signal-slot-library.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-c-signal-slot-library.html>
11. [Chromium License | Qt WebEngine 6.140.1](qte3p-chromium-global.html) — 原文件名 `qtwebengine-3rdparty-chromium-global.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-chromium-global.html>
12. [CityHash | Qt WebEngine 6.140.1](qte3p-cityhash.html) — 原文件名 `qtwebengine-3rdparty-cityhash.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-cityhash.html>
13. [CodeMirror 5 | Qt WebEngine 6.140.1](qte3p-codemirror-5.html) — 原文件名 `qtwebengine-3rdparty-codemirror-5.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-codemirror-5.html>
14. [CodeMirror 6 | Qt WebEngine 6.140.1](qte3p-codemirror-6.html) — 原文件名 `qtwebengine-3rdparty-codemirror-6.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-codemirror-6.html>
15. [Compact Encoding Detection | Qt WebEngine 6.140.1](qte3p-compact-encoding-detection.html) — 原文件名 `qtwebengine-3rdparty-compact-encoding-detection.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-compact-encoding-detection.html>
16. [Compact Language Detector v3 | Qt WebEngine 6.140.1](qte3p-compact-language-detector-v3.html) — 原文件名 `qtwebengine-3rdparty-compact-language-detector-v3.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-compact-language-detector-v3.html>
17. [cpuinfo | Qt WebEngine 6.140.1](qte3p-cpuinfo.html) — 原文件名 `qtwebengine-3rdparty-cpuinfo.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-cpuinfo.html>
18. [Crashpad | Qt WebEngine 6.140.1](qte3p-crashpad.html) — 原文件名 `qtwebengine-3rdparty-crashpad.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-crashpad.html>
19. [CRC32C | Qt WebEngine 6.140.1](qte3p-crc32c.html) — 原文件名 `qtwebengine-3rdparty-crc32c.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-crc32c.html>
20. [CSP Evaluator Core Library, a tool that allows developers to check if a Content Security Policy (CSP) serves as mitigation against XSS attacks | Qt WebEngine 6.140.1](qte3p-csp-evaluator-core-library-a-tool-that-allows.html) — 原文件名 `qtwebengine-3rdparty-csp-evaluator-core-library-a-tool-that-allows-developers-to-check-if-a-content-security-policy-csp-serves-as-mitigation-against-xss-attacks.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-csp-evaluator-core-library-a-tool-that-allows-developers-to-check-if-a-content-security-policy-csp-serves-as-mitigation-against-xss-attacks.html>
21. [d3 | Qt WebEngine 6.140.1](qte3p-d3.html) — 原文件名 `qtwebengine-3rdparty-d3.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-d3.html>
22. [dav1d is an AV1 decoder :) | Qt WebEngine 6.140.1](qte3p-dav1d-is-an-av1-decoder-.html) — 原文件名 `qtwebengine-3rdparty-dav1d-is-an-av1-decoder-.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-dav1d-is-an-av1-decoder-.html>
23. [Dawn | Qt WebEngine 6.140.1](qte3p-dawn.html) — 原文件名 `qtwebengine-3rdparty-dawn.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-dawn.html>
24. [Devtools-Frontend | Qt WebEngine 6.140.1](qte3p-devtools-frontend.html) — 原文件名 `qtwebengine-3rdparty-devtools-frontend.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-devtools-frontend.html>
25. [dragonbox | Qt WebEngine 6.140.1](qte3p-dragonbox.html) — 原文件名 `qtwebengine-3rdparty-dragonbox.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-dragonbox.html>
26. [Emoji Segmenter | Qt WebEngine 6.140.1](qte3p-emoji-segmenter.html) — 原文件名 `qtwebengine-3rdparty-emoji-segmenter.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-emoji-segmenter.html>
27. [Expat XML Parser | Qt WebEngine 6.140.1](qte3p-expat-xml-parser.html) — 原文件名 `qtwebengine-3rdparty-expat-xml-parser.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-expat-xml-parser.html>
28. [fast_float | Qt WebEngine 6.140.1](qte3p-fast-float.html) — 原文件名 `qtwebengine-3rdparty-fast-float.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fast-float.html>
29. [ffmpeg | Qt WebEngine 6.140.1](qte3p-ffmpeg.html) — 原文件名 `qtwebengine-3rdparty-ffmpeg.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ffmpeg.html>
30. [fft | Qt WebEngine 6.140.1](qte3p-fft.html) — 原文件名 `qtwebengine-3rdparty-fft.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fft.html>
31. [Fiat-Crypto: Synthesizing Correct-by-Construction Code for Cryptographic Primitives | Qt WebEngine 6.140.1](qte3p-fiat-crypto-synthesizing-correct-by-construction.html) — 原文件名 `qtwebengine-3rdparty-fiat-crypto-synthesizing-correct-by-construction-code-for-cryptographic-primitives.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fiat-crypto-synthesizing-correct-by-construction-code-for-cryptographic-primitives.html>
32. [flac | Qt WebEngine 6.140.1](qte3p-flac.html) — 原文件名 `qtwebengine-3rdparty-flac.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-flac.html>
33. [FlatBuffers | Qt WebEngine 6.140.1](qte3p-flatbuffers.html) — 原文件名 `qtwebengine-3rdparty-flatbuffers.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-flatbuffers.html>
34. [fontconfig | Qt WebEngine 6.140.1](qte3p-fontconfig.html) — 原文件名 `qtwebengine-3rdparty-fontconfig.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fontconfig.html>
35. [FP16 | Qt WebEngine 6.140.1](qte3p-fp16.html) — 原文件名 `qtwebengine-3rdparty-fp16.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-fp16.html>
36. [General Purpose FFT (Fast Fourier/Cosine/Sine Transform) Package | Qt WebEngine 6.140.1](qte3p-general-purpose-fft-fast-fourier-cosine-sine.html) — 原文件名 `qtwebengine-3rdparty-general-purpose-fft-fast-fourier-cosine-sine-transform-package.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-general-purpose-fft-fast-fourier-cosine-sine-transform-package.html>
37. [Google Double Conversion | Qt WebEngine 6.140.1](qte3p-google-double-conversion.html) — 原文件名 `qtwebengine-3rdparty-google-double-conversion.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-google-double-conversion.html>
38. [google-glog's symbolization library | Qt WebEngine 6.140.1](qte3p-google-glog-x27-s-symbolization-library.html) — 原文件名 `qtwebengine-3rdparty-google-glog-x27-s-symbolization-library.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-google-glog-x27-s-symbolization-library.html>
39. [harfbuzz | Qt WebEngine 6.140.1](qte3p-harfbuzz.html) — 原文件名 `qtwebengine-3rdparty-harfbuzz.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-harfbuzz.html>
40. [Headers for the Windows 10 WebAuthn API (webauthn.dll) | Qt WebEngine 6.140.1](qte3p-headers-for-the-windows-10-webauthn-api-webauthn.html) — 原文件名 `qtwebengine-3rdparty-headers-for-the-windows-10-webauthn-api-webauthn-dll.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-headers-for-the-windows-10-webauthn-api-webauthn-dll.html>
41. [Highway: C++ library for SIMD | Qt WebEngine 6.140.1](qte3p-highway-c-library-for-simd.html) — 原文件名 `qtwebengine-3rdparty-highway-c-library-for-simd.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-highway-c-library-for-simd.html>
42. [hunspell | Qt WebEngine 6.140.1](qte3p-hunspell.html) — 原文件名 `qtwebengine-3rdparty-hunspell.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-hunspell.html>
43. [icu | Qt WebEngine 6.140.1](qte3p-icu.html) — 原文件名 `qtwebengine-3rdparty-icu.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-icu.html>
44. [Implementation of WebDriver BiDi standard | Qt WebEngine 6.140.1](qte3p-implementation-of-webdriver-bidi-standard.html) — 原文件名 `qtwebengine-3rdparty-implementation-of-webdriver-bidi-standard.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-implementation-of-webdriver-bidi-standard.html>
45. [In line A-law and u-law conversion routines | Qt WebEngine 6.140.1](qte3p-in-line-a-law-and-u-law-conversion-routines.html) — 原文件名 `qtwebengine-3rdparty-in-line-a-law-and-u-law-conversion-routines.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-in-line-a-law-and-u-law-conversion-routines.html>
46. [Ink Stroke Modeler | Qt WebEngine 6.140.1](qte3p-ink-stroke-modeler.html) — 原文件名 `qtwebengine-3rdparty-ink-stroke-modeler.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ink-stroke-modeler.html>
47. [Ink | Qt WebEngine 6.140.1](qte3p-ink.html) — 原文件名 `qtwebengine-3rdparty-ink.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ink.html>
48. [inspector protocol | Qt WebEngine 6.140.1](qte3p-inspector-protocol.html) — 原文件名 `qtwebengine-3rdparty-inspector-protocol.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-inspector-protocol.html>
49. [intl-messageformat | Qt WebEngine 6.140.1](qte3p-intl-messageformat.html) — 原文件名 `qtwebengine-3rdparty-intl-messageformat.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-intl-messageformat.html>
50. [ipcz | Qt WebEngine 6.140.1](qte3p-ipcz.html) — 原文件名 `qtwebengine-3rdparty-ipcz.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ipcz.html>
51. [json5 | Qt WebEngine 6.140.1](qte3p-json5.html) — 原文件名 `qtwebengine-3rdparty-json5.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-json5.html>
52. [jsoncpp | Qt WebEngine 6.140.1](qte3p-jsoncpp.html) — 原文件名 `qtwebengine-3rdparty-jsoncpp.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-jsoncpp.html>
53. [legacy-javascript | Qt WebEngine 6.140.1](qte3p-legacy-javascript.html) — 原文件名 `qtwebengine-3rdparty-legacy-javascript.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-legacy-javascript.html>
54. [LevelDB: A Fast Persistent Key-Value Store | Qt WebEngine 6.140.1](qte3p-leveldb-a-fast-persistent-key-value-store.html) — 原文件名 `qtwebengine-3rdparty-leveldb-a-fast-persistent-key-value-store.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-leveldb-a-fast-persistent-key-value-store.html>
55. [libaddressinput | Qt WebEngine 6.140.1](qte3p-libaddressinput.html) — 原文件名 `qtwebengine-3rdparty-libaddressinput.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libaddressinput.html>
56. [libavif - Library for encoding and decoding .avif files | Qt WebEngine 6.140.1](qte3p-libavif---library-for-encoding-and-decoding-avif.html) — 原文件名 `qtwebengine-3rdparty-libavif---library-for-encoding-and-decoding-avif-files.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libavif---library-for-encoding-and-decoding-avif-files.html>
57. [libgav1 | Qt WebEngine 6.140.1](qte3p-libgav1.html) — 原文件名 `qtwebengine-3rdparty-libgav1.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libgav1.html>
58. [libsrtp | Qt WebEngine 6.140.1](qte3p-libsrtp.html) — 原文件名 `qtwebengine-3rdparty-libsrtp.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libsrtp.html>
59. [Libtess2 | Qt WebEngine 6.140.1](qte3p-libtess2.html) — 原文件名 `qtwebengine-3rdparty-libtess2.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libtess2.html>
60. [libvpx | Qt WebEngine 6.140.1](qte3p-libvpx.html) — 原文件名 `qtwebengine-3rdparty-libvpx.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libvpx.html>
61. [libxml | Qt WebEngine 6.140.1](qte3p-libxml.html) — 原文件名 `qtwebengine-3rdparty-libxml.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libxml.html>
62. [libxslt | Qt WebEngine 6.140.1](qte3p-libxslt.html) — 原文件名 `qtwebengine-3rdparty-libxslt.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libxslt.html>
63. [libyuv | Qt WebEngine 6.140.1](qte3p-libyuv.html) — 原文件名 `qtwebengine-3rdparty-libyuv.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-libyuv.html>
64. [Lighthouse i18n.js | Qt WebEngine 6.140.1](qte3p-lighthouse-i18n-js.html) — 原文件名 `qtwebengine-3rdparty-lighthouse-i18n-js.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-lighthouse-i18n-js.html>
65. [Lighthouse | Qt WebEngine 6.140.1](qte3p-lighthouse.html) — 原文件名 `qtwebengine-3rdparty-lighthouse.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-lighthouse.html>
66. [Lit | Qt WebEngine 6.140.1](qte3p-lit.html) — 原文件名 `qtwebengine-3rdparty-lit.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-lit.html>
67. [LZMA SDK | Qt WebEngine 6.140.1](qte3p-lzma-sdk.html) — 原文件名 `qtwebengine-3rdparty-lzma-sdk.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-lzma-sdk.html>
68. [Marked | Qt WebEngine 6.140.1](qte3p-marked.html) — 原文件名 `qtwebengine-3rdparty-marked.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-marked.html>
69. [Material color utilities | Qt WebEngine 6.140.1](qte3p-material-color-utilities.html) — 原文件名 `qtwebengine-3rdparty-material-color-utilities.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-material-color-utilities.html>
70. [Metrics Protos | Qt WebEngine 6.140.1](qte3p-metrics-protos.html) — 原文件名 `qtwebengine-3rdparty-metrics-protos.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-metrics-protos.html>
71. [minigbm | Qt WebEngine 6.140.1](qte3p-minigbm.html) — 原文件名 `qtwebengine-3rdparty-minigbm.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-minigbm.html>
72. [mitt | Qt WebEngine 6.140.1](qte3p-mitt.html) — 原文件名 `qtwebengine-3rdparty-mitt.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-mitt.html>
73. [modp base64 decoder | Qt WebEngine 6.140.1](qte3p-modp-base64-decoder.html) — 原文件名 `qtwebengine-3rdparty-modp-base64-decoder.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-modp-base64-decoder.html>
74. [One Euro Filter | Qt WebEngine 6.140.1](qte3p-one-euro-filter.html) — 原文件名 `qtwebengine-3rdparty-one-euro-filter.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-one-euro-filter.html>
75. [opus | Qt WebEngine 6.140.1](qte3p-opus.html) — 原文件名 `qtwebengine-3rdparty-opus.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-opus.html>
76. [OTS (OpenType Sanitizer) | Qt WebEngine 6.140.1](qte3p-ots-opentype-sanitizer.html) — 原文件名 `qtwebengine-3rdparty-ots-opentype-sanitizer.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-ots-opentype-sanitizer.html>
77. [Paul Hsieh's SuperFastHash | Qt WebEngine 6.140.1](qte3p-paul-hsieh-x27-s-superfasthash.html) — 原文件名 `qtwebengine-3rdparty-paul-hsieh-x27-s-superfasthash.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-paul-hsieh-x27-s-superfasthash.html>
78. [PDFium | Qt WebEngine 6.140.1](qte3p-pdfium.html) — 原文件名 `qtwebengine-3rdparty-pdfium.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-pdfium.html>
79. [Perfetto | Qt WebEngine 6.140.1](qte3p-perfetto.html) — 原文件名 `qtwebengine-3rdparty-perfetto.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-perfetto.html>
80. [PFFFT: a pretty fast FFT. | Qt WebEngine 6.140.1](qte3p-pffft-a-pretty-fast-fft.html) — 原文件名 `qtwebengine-3rdparty-pffft-a-pretty-fast-fft.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-pffft-a-pretty-fast-fft.html>
81. [Polymer | Qt WebEngine 6.140.1](qte3p-polymer.html) — 原文件名 `qtwebengine-3rdparty-polymer.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-polymer.html>
82. [Private Join and Compute subset | Qt WebEngine 6.140.1](qte3p-private-join-and-compute-subset.html) — 原文件名 `qtwebengine-3rdparty-private-join-and-compute-subset.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-private-join-and-compute-subset.html>
83. [Protocol Buffers (javascript) | Qt WebEngine 6.140.1](qte3p-protocol-buffers-javascript.html) — 原文件名 `qtwebengine-3rdparty-protocol-buffers-javascript.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-protocol-buffers-javascript.html>
84. [Protocol Buffers | Qt WebEngine 6.140.1](qte3p-protocol-buffers.html) — 原文件名 `qtwebengine-3rdparty-protocol-buffers.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-protocol-buffers.html>
85. [Puppeteer Core | Qt WebEngine 6.140.1](qte3p-puppeteer-core.html) — 原文件名 `qtwebengine-3rdparty-puppeteer-core.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-puppeteer-core.html>
86. [@puppeteer/replay | Qt WebEngine 6.140.1](qte3p-puppeteer-replay.html) — 原文件名 `qtwebengine-3rdparty-puppeteer-replay.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-puppeteer-replay.html>
87. [QUICHE | Qt WebEngine 6.140.1](qte3p-quiche.html) — 原文件名 `qtwebengine-3rdparty-quiche.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-quiche.html>
88. [rapidhash | Qt WebEngine 6.140.1](qte3p-rapidhash.html) — 原文件名 `qtwebengine-3rdparty-rapidhash.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-rapidhash.html>
89. [re2 - an efficient, principled regular expression library | Qt WebEngine 6.140.1](qte3p-re2---an-efficient-principled-regular-expression.html) — 原文件名 `qtwebengine-3rdparty-re2---an-efficient-principled-regular-expression-library.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-re2---an-efficient-principled-regular-expression-library.html>
90. [Recurrent neural network for audio noise reduction | Qt WebEngine 6.140.1](qte3p-recurrent-neural-network-for-audio-noise-reduction.html) — 原文件名 `qtwebengine-3rdparty-recurrent-neural-network-for-audio-noise-reduction.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-recurrent-neural-network-for-audio-noise-reduction.html>
91. [Search Engines resources | Qt WebEngine 6.140.1](qte3p-search-engines-resources.html) — 原文件名 `qtwebengine-3rdparty-search-engines-resources.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-search-engines-resources.html>
92. [Selenium Atoms | Qt WebEngine 6.140.1](qte3p-selenium-atoms.html) — 原文件名 `qtwebengine-3rdparty-selenium-atoms.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-selenium-atoms.html>
93. [simdutf unicode transcoder | Qt WebEngine 6.140.1](qte3p-simdutf-unicode-transcoder.html) — 原文件名 `qtwebengine-3rdparty-simdutf-unicode-transcoder.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-simdutf-unicode-transcoder.html>
94. [Sizzle | Qt WebEngine 6.140.1](qte3p-sizzle.html) — 原文件名 `qtwebengine-3rdparty-sizzle.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-sizzle.html>
95. [Snappy: A fast compressor/decompressor | Qt WebEngine 6.140.1](qte3p-snappy-a-fast-compressor-decompressor.html) — 原文件名 `qtwebengine-3rdparty-snappy-a-fast-compressor-decompressor.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-snappy-a-fast-compressor-decompressor.html>
96. [source-map-scopes-codec | Qt WebEngine 6.140.1](qte3p-source-map-scopes-codec.html) — 原文件名 `qtwebengine-3rdparty-source-map-scopes-codec.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-source-map-scopes-codec.html>
97. [Speech Dispatcher | Qt WebEngine 6.140.1](qte3p-speech-dispatcher.html) — 原文件名 `qtwebengine-3rdparty-speech-dispatcher.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-speech-dispatcher.html>
98. [SPIR-V Headers | Qt WebEngine 6.140.1](qte3p-spir-v-headers.html) — 原文件名 `qtwebengine-3rdparty-spir-v-headers.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-spir-v-headers.html>
99. [SPIR-V Tools | Qt WebEngine 6.140.1](qte3p-spir-v-tools.html) — 原文件名 `qtwebengine-3rdparty-spir-v-tools.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-spir-v-tools.html>
100. [spl sqrt floor | Qt WebEngine 6.140.1](qte3p-spl-sqrt-floor.html) — 原文件名 `qtwebengine-3rdparty-spl-sqrt-floor.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-spl-sqrt-floor.html>
101. [sqlite | Qt WebEngine 6.140.1](qte3p-sqlite.html) — 原文件名 `qtwebengine-3rdparty-sqlite.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-sqlite.html>
102. [The Chromium Project | Qt WebEngine 6.140.1](qte3p-the-chromium-project.html) — 原文件名 `qtwebengine-3rdparty-the-chromium-project.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-the-chromium-project.html>
103. [The Diff Match and Patch libraries offer robust algorithms to perform the operations required for synchronizing plain text. | Qt WebEngine 6.140.1](qte3p-the-diff-match-and-patch-libraries-offer-robust.html) — 原文件名 `qtwebengine-3rdparty-the-diff-match-and-patch-libraries-offer-robust-algorithms-to-perform-the-operations-required-for-synchronizing-plain-text.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-the-diff-match-and-patch-libraries-offer-robust-algorithms-to-perform-the-operations-required-for-synchronizing-plain-text.html>
104. [The ITU G.722 codec, encode and decode part. | Qt WebEngine 6.140.1](qte3p-the-itu-g-722-codec-encode-and-decode-part.html) — 原文件名 `qtwebengine-3rdparty-the-itu-g-722-codec-encode-and-decode-part.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-the-itu-g-722-codec-encode-and-decode-part.html>
105. [third-party-web | Qt WebEngine 6.140.1](qte3p-third-party-web.html) — 原文件名 `qtwebengine-3rdparty-third-party-web.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-third-party-web.html>
106. [URI Template Parser | Qt WebEngine 6.140.1](qte3p-uri-template-parser.html) — 原文件名 `qtwebengine-3rdparty-uri-template-parser.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-uri-template-parser.html>
107. [URL Pattern Library | Qt WebEngine 6.140.1](qte3p-url-pattern-library.html) — 原文件名 `qtwebengine-3rdparty-url-pattern-library.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-url-pattern-library.html>
108. [V8 fork of fdlibm | Qt WebEngine 6.140.1](qte3p-v8-fork-of-fdlibm.html) — 原文件名 `qtwebengine-3rdparty-v8-fork-of-fdlibm.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-v8-fork-of-fdlibm.html>
109. [Volk Meta loader for Vulkan API | Qt WebEngine 6.140.1](qte3p-volk-meta-loader-for-vulkan-api.html) — 原文件名 `qtwebengine-3rdparty-volk-meta-loader-for-vulkan-api.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-volk-meta-loader-for-vulkan-api.html>
110. [@vscode/web-custom-data | Qt WebEngine 6.140.1](qte3p-vscode-web-custom-data.html) — 原文件名 `qtwebengine-3rdparty-vscode-web-custom-data.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-vscode-web-custom-data.html>
111. [Vulkan API headers | Qt WebEngine 6.140.1](qte3p-vulkan-api-headers.html) — 原文件名 `qtwebengine-3rdparty-vulkan-api-headers.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-vulkan-api-headers.html>
112. [Vulkan Loader Components | Qt WebEngine 6.140.1](qte3p-vulkan-loader-components.html) — 原文件名 `qtwebengine-3rdparty-vulkan-loader-components.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-vulkan-loader-components.html>
113. [VulkanMemoryAllocator | Qt WebEngine 6.140.1](qte3p-vulkanmemoryallocator.html) — 原文件名 `qtwebengine-3rdparty-vulkanmemoryallocator.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-vulkanmemoryallocator.html>
114. [Wasmparser | Qt WebEngine 6.140.1](qte3p-wasmparser.html) — 原文件名 `qtwebengine-3rdparty-wasmparser.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-wasmparser.html>
115. [Web Vitals | Qt WebEngine 6.140.1](qte3p-web-vitals.html) — 原文件名 `qtwebengine-3rdparty-web-vitals.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-web-vitals.html>
116. [WebKit | Qt WebEngine 6.140.1](qte3p-webkit.html) — 原文件名 `qtwebengine-3rdparty-webkit.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-webkit.html>
117. [WebM container parser and writer. | Qt WebEngine 6.140.1](qte3p-webm-container-parser-and-writer.html) — 原文件名 `qtwebengine-3rdparty-webm-container-parser-and-writer.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-webm-container-parser-and-writer.html>
118. [WebP image encoder/decoder | Qt WebEngine 6.140.1](qte3p-webp-image-encoder-decoder.html) — 原文件名 `qtwebengine-3rdparty-webp-image-encoder-decoder.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-webp-image-encoder-decoder.html>
119. [WebRTC | Qt WebEngine 6.140.1](qte3p-webrtc.html) — 原文件名 `qtwebengine-3rdparty-webrtc.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-webrtc.html>
120. [Wicked Good XPath | Qt WebEngine 6.140.1](qte3p-wicked-good-xpath.html) — 原文件名 `qtwebengine-3rdparty-wicked-good-xpath.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-wicked-good-xpath.html>
121. [woff2 | Qt WebEngine 6.140.1](qte3p-woff2.html) — 原文件名 `qtwebengine-3rdparty-woff2.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-woff2.html>
122. [Wuffs (Wrangling Untrusted File Formats Safely) | Qt WebEngine 6.140.1](qte3p-wuffs-wrangling-untrusted-file-formats-safely.html) — 原文件名 `qtwebengine-3rdparty-wuffs-wrangling-untrusted-file-formats-safely.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-wuffs-wrangling-untrusted-file-formats-safely.html>
123. [xdg-user-dirs | Qt WebEngine 6.140.1](qte3p-xdg-user-dirs.html) — 原文件名 `qtwebengine-3rdparty-xdg-user-dirs.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-xdg-user-dirs.html>
124. [zlib | Qt WebEngine 6.140.1](qte3p-zlib.html) — 原文件名 `qtwebengine-3rdparty-zlib.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-zlib.html>
125. [zod | Qt WebEngine 6.140.1](qte3p-zod.html) — 原文件名 `qtwebengine-3rdparty-zod.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-zod.html>
126. [Zstandard | Qt WebEngine 6.140.1](qte3p-zstandard.html) — 原文件名 `qtwebengine-3rdparty-zstandard.html`；官方 URL <https://doc.qt.io/qtwebengine/qtwebengine-3rdparty-zstandard.html>


---

本导航文件为项目自编辅助材料；其本身不是 Qt 许可文本，不改变任何第三方原文或许可条件。原文以各链接指向的官方 HTML 快照字节为准。
