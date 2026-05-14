from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict


class PayloadNormalizeError(RuntimeError):
    pass


REQUIRED_KEYS = {"key", "uin"}


@dataclass(slots=True)
class NormalizedPayload:
    data: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return dict(self.data)


def normalize_context_payload(raw: Dict[str, Any]) -> NormalizedPayload:
    missing = REQUIRED_KEYS.difference(raw.keys())
    if missing:
        raise PayloadNormalizeError(f"缺少必要字段: {', '.join(sorted(missing))}")

    normalized = {
        "key": raw.get("key"),
        "uin": raw.get("uin"),
        "__biz": raw.get("__biz"),
        "cookie": raw.get("cookie", ""),
        "appmsg_token": raw.get("appmsg_token"),
        "source": raw.get("source", "manual_or_external"),
    }
    return NormalizedPayload(normalized)


# ============================================
# mitmproxy Addon 框架（安全占位实现）
# ============================================
# 注意：以下代码是 addon 接口占位，不包含实际的流量拦截/凭证提取逻辑。
# 开发者需自行在 legal/ethical boundaries 内实现具体需求。

import json
from pathlib import Path
from typing import Any, Dict


class WechatContextAddon:
    """
    mitmproxy addon 占位器。

    设计用途：
    - 监听微信内置浏览器的请求/响应
    - 提取公众号目录页所需的上下文参数
    - 将结果写入 payload 文件供主程序读取

    安全边界：
    - 不包含实际的流量拦截/凭证提取代码
    - 不包含绕过平台反爬/认证的逻辑
    - 仅供学习、测试和合法授权场景使用
    """

    def __init__(self, output_file: Path = None) -> None:
        self.output_file = output_file or (
            Path.home() / ".wechat_downloader_context_payload.json"
        )
        self.seen_accounts: set = set()

    def load(self, loader) -> None:
        """addon 加载时调用"""
        print("WechatContextAddon 已加载")
        print(f"输出文件: {self.output_file}")

    def done(self) -> None:
        """addon 卸载时调用"""
        print("WechatContextAddon 已卸载")

    def request(self, flow) -> None:
        """
        拦截请求钩子（占位）。

        实际实现中，你可以：
        - 检查请求 URL 是否匹配公众号目录页
        - 从 query/cookie 中提取 __biz, key, uin 等参数
        - 规范化后写入 output_file
        """
        # 占位：仅记录日志，不做实际拦截
        if "mp.weixin.qq.com" in flow.request.pretty_url:
            # 示例：仅记录 URL，不提取任何凭证
            pass

    def response(self, flow) -> None:
        """
        拦截响应钩子（占位）。

        实际实现中，你可以：
        - 检查响应内容是否包含文章列表数据
        - 提取 api 响应中的 token/凭证信息
        """
        # 占位：不做任何处理
        pass

    def _write_payload(self, payload: Dict[str, Any]) -> None:
        """将 payload 写入文件供主程序读取"""
        try:
            normalized = normalize_context_payload(payload)
            self.output_file.write_text(
                json.dumps(normalized.to_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            print(f"Context 已写入: {self.output_file}")
        except PayloadNormalizeError as e:
            print(f"Payload 格式错误: {e}")


# mitmproxy 识别 addon 的入口
addons = [WechatContextAddon()]
