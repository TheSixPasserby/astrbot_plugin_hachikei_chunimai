"""猜歌游戏：猜歌、猜曲绘、答案匹配、重置猜歌。"""

from __future__ import annotations

import asyncio
import random
import secrets
from typing import TYPE_CHECKING, Any

from ..core.event import group_id as get_group_id, image_result, plain_result
from ..core.logging import get_logger
from ..core.models import GuessData
from ..data.mai_data import MusicDataManager
from ..render.image_utils import crop_cover_fft, image_to_base64, music_picture_path

if TYPE_CHECKING:
    from astrbot.api.event import AstrMessageEvent

logger = get_logger(__name__)


def _pick_guess_data(data_mgr: MusicDataManager) -> dict | None:
    """随机选一首热门歌曲生成猜歌数据。"""
    if not data_mgr.guess_data:
        return None
    music = secrets.choice(data_mgr.guess_data)
    aliases = data_mgr.get_aliases_for_music(music.id)
    answer = list(aliases) + [str(music.id), music.title]

    options = random.sample([
        f"的 Expert 难度是 {music.level[2]}" if len(music.level) > 2 else f"的难度是 {music.level[-1]}",
        f"的 Master 难度是 {music.level[3]}" if len(music.level) > 3 else f"的类型是 {music.type}",
        f"的分类是 {music.basic_info.genre}",
        f"的版本是 {music.basic_info.version}",
        f"的艺术家是 {music.basic_info.artist}",
        "不是 DX 谱面" if music.type == "SD" else "是 DX 谱面",
        "没有白谱" if len(music.ds) == 4 else "有白谱",
        f"的 BPM 是 {music.basic_info.bpm}",
    ], 6)

    return {"music": music, "answer": answer, "options": options}


def _format_hint(idx: int, option: str) -> str:
    prefix = f"🎵 猜歌开始！\n提示 1/7：" if idx == 0 else f"提示 {idx + 1}/7："
    # 若选项以“的”开头则避免拼出“这首歌的的...”
    body = f"这首歌{option}" if option.startswith(("的", "是", "不", "有", "没")) else f"这首歌的{option}"
    return prefix + body


async def mai_guess_music_handler(
    event: AstrMessageEvent,
    data_mgr: MusicDataManager,
    **_: Any,
):
    """开始文字+图片提示猜歌。"""
    gid = get_group_id(event)
    if not gid:
        yield plain_result(event, "猜歌只能在群聊中使用。")
        return

    if data_mgr.guess_manager.is_active(gid):
        yield plain_result(event, "当前群已有猜歌进行中，请先回答或重置。")
        return

    data = _pick_guess_data(data_mgr)
    if not data:
        yield plain_result(event, "猜歌数据未加载，请稍后再试。")
        return

    music = data["music"]
    guess_obj = GuessData(music=music, img="", answer=data["answer"], end=False)
    round_id = data_mgr.guess_manager.set(gid, guess_obj)

    hints = [_format_hint(i, opt) for i, opt in enumerate(data["options"])]
    yield plain_result(event, hints[0])

    async def send_hints() -> None:
        try:
            for i in range(1, len(hints)):
                await asyncio.sleep(8)
                if not data_mgr.guess_manager.is_round_active(gid, round_id):
                    return
                try:
                    await event.send(plain_result(event, hints[i]))
                except Exception:
                    pass

            await asyncio.sleep(8)
            if not data_mgr.guess_manager.is_round_active(gid, round_id):
                return
            try:
                cover_path = music_picture_path(music.id, data_mgr.cover_dir)
                cropped = await asyncio.to_thread(crop_cover_fft, cover_path)
                b64 = await asyncio.to_thread(image_to_base64, cropped)
                await event.send(
                    event.make_result().message("提示 7/7：这是歌曲封面的一部分：").base64_image(b64)
                )
            except Exception as e:
                logger.warning(f"发送封面裁切图失败: {e}")
                await event.send(plain_result(event, "提示 7/7：（封面图生成失败）"))
        except asyncio.CancelledError:
            return

    data_mgr.guess_manager.attach_task(gid, asyncio.create_task(send_hints()))


async def mai_guess_solve_handler(
    event: AstrMessageEvent,
    data_mgr: MusicDataManager,
    **_: Any,
):
    """猜歌答案匹配（在全局消息处理中调用）。匹配成功时 yield 结果，否则不 yield。"""
    gid = get_group_id(event)
    if not gid or not data_mgr.guess_manager.is_active(gid):
        return

    text = event.get_message_str().strip().lower()
    guess_data = data_mgr.guess_manager.get(gid)
    if not guess_data:
        return

    for ans in guess_data.answer:
        if text == ans.lower():
            music = guess_data.music
            data_mgr.guess_manager.end(gid)
            yield plain_result(event, f"🎉 回答正确！答案是：{music.title} (ID:{music.id})")
            return


async def mai_guess_pic_handler(
    event: AstrMessageEvent,
    data_mgr: MusicDataManager,
    **_: Any,
):
    """猜曲绘。"""
    gid = get_group_id(event)
    if not gid:
        yield plain_result(event, "猜曲绘只能在群聊中使用。")
        return

    if data_mgr.guess_manager.is_active(gid):
        yield plain_result(event, "当前群已有猜歌进行中。")
        return

    if not data_mgr.guess_data:
        yield plain_result(event, "猜歌数据未加载。")
        return

    music = secrets.choice(data_mgr.guess_data)
    aliases = data_mgr.get_aliases_for_music(music.id)
    answer = list(aliases) + [str(music.id), music.title]

    try:
        cover_path = music_picture_path(music.id, data_mgr.cover_dir)
        cropped = await asyncio.to_thread(crop_cover_fft, cover_path)
        b64 = await asyncio.to_thread(image_to_base64, cropped)

        guess_obj = GuessData(music=music, img=b64, answer=answer, end=False)
        round_id = data_mgr.guess_manager.set(gid, guess_obj)

        yield event.make_result().message("🎵 猜猜这是哪首歌的曲绘？30秒内回答！").base64_image(b64)

        async def auto_end() -> None:
            try:
                await asyncio.sleep(30)
                if data_mgr.guess_manager.is_round_active(gid, round_id):
                    data_mgr.guess_manager.end(gid)
                    try:
                        await event.send(
                            plain_result(event, f"⏰ 时间到！答案是：{music.title} (ID:{music.id})")
                        )
                    except Exception:
                        pass
            except asyncio.CancelledError:
                return

        data_mgr.guess_manager.attach_task(gid, asyncio.create_task(auto_end()))

    except Exception as e:
        logger.exception("猜曲绘异常")
        yield plain_result(event, f"生成失败：{e}")


async def mai_reset_guess_handler(
    event: AstrMessageEvent,
    data_mgr: MusicDataManager,
    **_: Any,
):
    """重置猜歌。"""
    gid = get_group_id(event)
    if not gid:
        return

    guess_data = data_mgr.guess_manager.get(gid)
    if guess_data:
        music = guess_data.music
        data_mgr.guess_manager.end(gid)
        yield plain_result(event, f"已重置。答案是：{music.title} (ID:{music.id})")
    else:
        yield plain_result(event, "当前群没有进行中的猜歌。")
