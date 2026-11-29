---
name: xhs-research
description: 按主题检索并批量解读小红书公开笔记，免登录读取正文，按需取图文配图和视频关键帧。用于多篇笔记的调研、素材参考和证据对比。
---

# 小红书公开笔记调研

本机脚本使用已安装的 XHS-Downloader 2.8。调研通过公开网页搜索和空 Cookie 的 HTTP 请求完成。用户选定素材需要留存时，使用 `$xhs-downloader` 保存到指定目录。只安装了 CLI 时，使用它的空 Cookie 下载模式并核验目标文件。

## 发现并批读

1. 按用户的子主题、时间和内容类型展开少量查询。通过宿主的网页搜索查 `site:rednote.com/zh/discovery/item <关键词>`，跨语言主题可补 `site:rednote.com/en/discovery/item`。也可使用当前任务提供的分享文案或公开来源中的笔记链接。优先选有标题、与子主题直接相关的笔记详情页。
2. 将选中的原始链接放到临时 UTF-8 文本，每行一条。保留原链接中的分享参数。脚本根据笔记 ID 去重，用小红书公开详情页读取 RedNote 索引中的同一笔记。只把返回 `status=ok` 的正文视为已核对。图片内容以实际查看的画面为准。

将 `xhs_skill_dir` 设为本 Skill 的实际目录。

```sh
python3 "$xhs_skill_dir/scripts/xhs_research.py" read --input "$candidate_file"
```

网页索引的范围随主题而变。站内搜索的最新、热度与全量结果在这个入口没有保障。遇到候选拿不到正文时，按需补一组有区别的查询，并报告实际找到及读通的篇数。

## 按问题取媒体

正文已经能回答问题时直接综合。图中文字、构图或视频演示是证据时，为选中的笔记取几张图或少量帧。把 `note_url` 设为原候选链接，把 `preview_dir` 设为本轮创建的临时目录。

```sh
python3 "$xhs_skill_dir/scripts/xhs_research.py" preview "$note_url" --kind images --index 1 --index 3 --output-dir "$preview_dir"
python3 "$xhs_skill_dir/scripts/xhs_research.py" preview "$note_url" --kind video --frames 6 --output-dir "$preview_dir"
```

用宿主的图像读取工具查看 `items` 里的配图或关键帧。已配置 `codex-image-inspect` 时优先用它。关键帧按时间排列，必要时注明时间。原始媒体会随脚本的临时工作目录清理。使用完预览后，清理本轮创建的预览目录和临时候选文件。

视频预览包含画面和作者文案，`audio_present` 只表示检测到音轨。需要口播证据时，用 Downloader 暂存选中的视频，交给本机已有且获准使用的音视频分析流程。配置了 `video-intelligence` 时用它核对画面和口播，纯转写按 `audio-transcriber` 的入口执行。

## 交付

按用户的子主题回答，给结论标注真实来源。只引用已看到的图、视频时间点和读到的正文。发现索引只给摘要、媒体缺失或口播未分析时，说明证据到哪里为止。
