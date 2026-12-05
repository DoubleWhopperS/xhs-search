---
name: xhs-research
description: 按主题检索和批读小红书公开笔记，免登录读取分享链接正文、预览配图和视频关键帧，或下载原图和视频到指定目录。
---

# 小红书公开笔记调研与下载

通过公开网页搜索发现笔记，用本机 XHS-Downloader 2.8 和空 Cookie 读取公开笔记。将 `xhs_skill_dir` 设为本 Skill 的实际目录。`downloader-path` 输出脚本使用的 CLI 路径，其他安装位置可在脚本的子命令前传入 `--downloader`。[XHS-Downloader 2.8](https://github.com/JoeanAmier/XHS-Downloader/releases/tag/2.8)

Python 版本：脚本需要 Python 3.9 及以上（注解语法已兼容 3.9），推荐 3.10+。运行前用 `python3 --version` 自查；低于 3.9 或命令不存在时，改用更新的解释器（例如 Homebrew 安装的 `python3`），下文所有 `python3` 均可替换为该解释器的路径。

## 单条分享链接读正文

用户已有分享链接且只需要标题和正文时，从分享文案提取 URL 设为 `note_url`，保留原始查询参数。

```sh
python3 "$xhs_skill_dir/scripts/xhs_research.py" read "$note_url"
```

## 发现并批读

1. 按用户的子主题、时间和内容类型展开少量查询。通过宿主的网页搜索查 `site:rednote.com/zh/discovery/item <关键词>`，跨语言主题可补 `site:rednote.com/en/discovery/item`。也可使用当前任务提供的分享文案或公开来源中的笔记链接。优先选有标题、与子主题直接相关的笔记详情页。
2. 将选中的原始链接放到临时 UTF-8 文本，每行一条。保留原链接中的分享参数。脚本根据笔记 ID 去重，用小红书公开详情页读取 RedNote 索引中的同一笔记。只把返回 `status=ok` 的正文视为已核对。图片内容以实际查看的画面为准。

```sh
python3 "$xhs_skill_dir/scripts/xhs_research.py" read --input "$candidate_file"
```

网页索引的范围随主题而变。站内搜索的最新、热度与全量结果在这个入口没有保障。遇到候选拿不到正文时，按需补一组有区别的查询，并报告实际找到及读通的篇数。

批读默认对 `timeout` 条目自动串行重试一轮（`--retry 1`，0 关闭）。首轮 `timeout` 多为暂时性网络失败而非内容不可读，重试常能救回大部分，不要把首轮失败率当作通道不可用。结果中的 `retry_attempts` 和 `recovered_by_retry` 记录重试次数与救回篇数，重试过的条目带 `retried` 标记；仍失败的条目按实际状态报告，不要当作已核对。

## 预览配图或视频帧

正文已经能回答问题时直接综合。图中文字、构图或视频演示是证据时，为选中的笔记取几张图或少量帧。把 `note_url` 设为原候选链接，把 `preview_dir` 设为本轮创建的临时目录。

XHS-Downloader 2.8 退出时会删除空的 `Volume/Temp`，预览和下载命令会在启动前创建该目录。开始取媒体前，等同一安装上的其他 CLI 调用结束，避免它们在下载途中清理共享目录。

```sh
python3 "$xhs_skill_dir/scripts/xhs_research.py" preview "$note_url" --kind images --index 1 --index 3 --output-dir "$preview_dir"
python3 "$xhs_skill_dir/scripts/xhs_research.py" preview "$note_url" --kind video --frames 6 --output-dir "$preview_dir"
```

用宿主的图像读取工具查看 `items` 里的配图或关键帧。已配置 `codex-image-inspect` 时优先用它。关键帧按时间排列，必要时注明时间。原始媒体会随脚本的临时工作目录清理。使用完预览后，清理本轮创建的预览目录和临时候选文件。

视频预览包含画面和作者文案，`audio_present` 只表示检测到音轨。需要口播证据时，按下载命令把视频取到临时目录，再交给本机已有且获准使用的音视频分析流程。配置了 `video-intelligence` 时用它核对画面和口播，纯转写按 `audio-transcriber` 的入口执行。

## 下载原图或视频

用户要求保存原图或视频时，将 `note_url` 设为分享文案里提取的原始 URL，保留查询参数。下载选中的调研素材时，可用 `read` 返回的 `note_url`。若使用带语言前缀的 RedNote 分享链接，仅移除 `/discovery/item/` 前的语言段，保留其余路径和查询参数。

以下命令将原图下载到独立临时目录。下载视频时，把 `image_download` 改为 `false`，把 `video_download` 改为 `true`。只需要特定配图时，可追加 `--index "1 3"` 指定图片序号。

```sh
xhs_cli="$(python3 "$xhs_skill_dir/scripts/xhs_research.py" downloader-path)" &&
  xhs_stage="$(mktemp -d "${TMPDIR:-/tmp}/xhs-download.XXXXXX")" &&
  printf '%s\n' '{"cookie":"","image_download":true,"video_download":false,"video_cover_download":false,"live_download":false}' > "$xhs_stage/settings.json" &&
  mkdir -p "$(dirname "$xhs_cli")/Volume/Temp" &&
  "$xhs_cli" \
    --url "$note_url" --settings "$xhs_stage/settings.json" --cookie "" \
    --work_path "$xhs_stage" --folder_name media --name_format 作品ID \
    --download_record false --record_data false --image_format auto --note_format md
```

在 `$xhs_stage/media` 中核对笔记 ID 及实际可解码的媒体文件。只把用户请求的文件保存到目标目录，给同名文件选用无冲突的名称。按实际文件报告保存路径和缺失项，交付时省略分享链接的查询参数。用完后清理本轮创建的暂存目录。

## 交付

按用户的子主题回答，给结论标注真实来源。只引用已看到的图、视频时间点和读到的正文。发现索引只给摘要、媒体缺失或口播未分析时，说明证据到哪里为止。
