from __future__ import annotations

import hashlib
import uuid
from typing import Any, Optional

import httpx

from config import WECHAT_APPID, WECHAT_SECRET


class WeChatAuthError(Exception):
    pass


async def code_to_session(js_code: str) -> dict[str, Any]:
    """wx.login 的 code 换取 openid / session_key"""
    if not WECHAT_APPID:
        raise WeChatAuthError("未配置 WECHAT_APPID")

    if not WECHAT_SECRET:
        # 本地开发：未配置 AppSecret 时使用确定性 mock openid
        digest = hashlib.sha256(js_code.encode()).hexdigest()[:16]
        return {
            "openid": f"dev_{digest}",
            "session_key": "dev_session",
            "unionid": None,
            "dev_mode": True,
        }

    url = "https://api.weixin.qq.com/sns/jscode2session"
    params = {
        "appid": WECHAT_APPID,
        "secret": WECHAT_SECRET,
        "js_code": js_code,
        "grant_type": "authorization_code",
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(url, params=params)
        data = resp.json()

    if data.get("errcode"):
        raise WeChatAuthError(data.get("errmsg") or f"微信登录失败 ({data.get('errcode')})")

    if not data.get("openid"):
        raise WeChatAuthError("微信未返回 openid")

    return {
        "openid": data["openid"],
        "session_key": data.get("session_key"),
        "unionid": data.get("unionid"),
        "dev_mode": False,
    }


def new_token() -> str:
    return uuid.uuid4().hex
