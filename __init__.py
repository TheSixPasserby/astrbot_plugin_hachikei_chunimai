"""插件依赖组装入口。仅在构造运行时后加载业务模块。"""

from .core.context import PluginRuntime


def _build_services(rt: PluginRuntime) -> None:
    from .clients.cover import CoverCache
    from .clients.divingfish import MaimaiAPI
    from .clients.lxns import LxnsAPI
    from .clients.qqbot_panel import QQBotPanelClient
    from .data.chu_data import ChuDataManager
    from .data.ds_history import DSHistoryManager
    from .data.mai_data import MusicDataManager

    rt.api = MaimaiAPI(timeout=rt.timeout, http_proxy=rt.http_proxy)
    rt.lxns = LxnsAPI(timeout=rt.timeout, http_proxy=rt.http_proxy)
    rt.qqbot_panel = QQBotPanelClient(timeout=rt.timeout, http_proxy=rt.http_proxy)
    rt.music_data = MusicDataManager(rt.api, rt.data_dir)
    rt.chu_data = ChuDataManager(rt.lxns, rt.data_dir)
    rt.ds_history = DSHistoryManager(rt.data_dir)
    rt.mai_covers = CoverCache(
        rt.music_data.cover_dir,
        game="maimai",
        lxns=rt.lxns,
        http_proxy=rt.lxns.http_proxy,
    )
    rt.chu_covers = CoverCache(
        rt.chu_data.cover_dir,
        game="chunithm",
        lxns=rt.lxns,
        http_proxy=rt.lxns.http_proxy,
    )


def _create_qr_service(**kwargs):
    from .clients.qr_sync import QRSyncService

    return QRSyncService(**kwargs)


PluginRuntime.configure_factories(_build_services, _create_qr_service)
