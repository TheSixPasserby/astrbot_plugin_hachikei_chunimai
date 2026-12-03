"""commands.admin AdminService 测试。"""

from astrbot_plugin_hachikei_chunimai.commands.admin import AdminService, _GAME_ALIASES, _PROBER_MAP


class _UserStore:
    def __init__(self):
        self.mode = {}

    async def set_game_mode(self, k, v):
        self.mode[k] = v

    def get_game_mode(self, k):
        return self.mode.get(k, "")


class _GroupStore:
    def __init__(self):
        self.game = {}
        self.prober = {}

    async def set_group_game_mode(self, k, v):
        self.game[k] = v

    def get_group_game_mode(self, k):
        return self.game.get(k, "maimai")

    async def set_prober(self, game, prober, gid):
        self.prober[(game, gid)] = prober

    def get_prober(self, game, gid=None):
        return self.prober.get((game, gid), "divingfish")


class _MusicData:
    def __init__(self):
        self.music_list = [1]
        self.alias_list = [1]
        self.lxns = None

    def configure_alias(self, **kw):
        pass


class _ChuData:
    def __init__(self):
        self.songs = {1: 1}
        self.aliases = {1: ["a"]}


class _Runtime:
    def __init__(self):
        self.user_store = _UserStore()
        self.group_store = _GroupStore()
        self.config = {}
        self.context = None
        self.music_data = _MusicData()
        self.chu_data = _ChuData()
        self.qr_sync = None

    def is_admin(self, e): return True
    def group_id(self, e): return "g1"
    def user_key(self, e): return "u1"
    def get_prober(self, e, game): return self.group_store.get_prober(game, self.group_id(e))


def test_game_alias_map():
    assert _GAME_ALIASES["舞萌"] == "maimai"
    assert _GAME_ALIASES["中二"] == "chunithm"
    assert _GAME_ALIASES["chunithm"] == "chunithm"


def test_prober_map():
    assert _PROBER_MAP["水鱼"] == "divingfish"
    assert _PROBER_MAP["落雪"] == "lxns"


def test_get_prober():
    svc = AdminService(_Runtime())
    assert svc.get_prober(object(), "maimai") == "divingfish"
