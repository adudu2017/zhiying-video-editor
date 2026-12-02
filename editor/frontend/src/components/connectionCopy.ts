import { errorMessage } from "../api";
import type { Capability } from "../localCompute";

// Keep actionable failures visible without exposing implementation names.
export function connectionError(error: unknown) {
  const message = errorMessage(error);
  if (message.includes("不安全的 HTTP"))
    return "当前浏览器限制了此页面的连接。请使用企业提供的 HTTPS 入口，或联系管理员配置访问权限后重试。";
  return message
    .replace(/本地连接面板/g, "连接窗口")
    .replace(/本地剪辑助手|本地助手|剪辑助手|助手/g, "剪辑服务")
    .replace(/本地计算组件|本地组件/g, "剪辑服务")
    .replace(/本地计算/g, "剪辑服务")
    .replace(/FFmpeg 视频引擎|FFmpeg/g, "视频处理功能")
    .replace(/SenseVoice INT8|SenseVoice/g, "字幕识别功能")
    .replace(/模型和运行库|模型完整性/g, "字幕识别资源")
    .replace(/验证模型加载|模型实际加载|模型加载|模型/g, "字幕识别")
    .replace(/本地网络／回环网络/g, "本地网络")
    .replace(/网页运行配置/g, "网页配置");
}

export function capabilityCopy(check: Capability["checks"][number]) {
  switch (check.id) {
    case "ffmpeg":
      return {
        name: "视频剪辑与导出",
        detail: check.ready
          ? "支持处理素材并导出成片"
          : "视频处理暂不可用，请先重启服务；仍失败时联系管理员检查资源",
      };
    case "sensevoice":
    case "asr":
      return {
        name: "AI 字幕",
        detail: check.ready
          ? "支持将原声转换为可编辑字幕"
          : "字幕识别暂不可用，请联系管理员检查资源；其他可用功能不受影响",
      };
    case "storage":
      return {
        name: "素材与草稿保存",
        detail: check.ready
          ? check.detail.match(/可用空间\s*[\d.]+\s*GB/)?.[0] ||
            "可以保存素材、草稿与成片"
          : check.detail.includes("不可写")
            ? "无法保存文件，请检查工作目录的访问权限"
            : "可用空间不足，请清理磁盘后重新检查",
      };
    case "pptx":
      return {
        name: "PPT 导入",
        detail: check.ready
          ? "支持将课件转为图片素材"
          : "暂未启用，可联系管理员配置；不影响视频与音频剪辑",
      };
    default:
      return {
        name: "其他功能",
        detail: check.ready ? "已通过检查" : "暂不可用，请联系管理员检查",
      };
  }
}
