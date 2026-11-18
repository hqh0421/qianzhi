"""共享测试桩：自研协议桩模型的公共骨架（omc 纪律：第 3 处相似必须抽共享）。

历史上 9 个测试文件各自复制 ``_FakeChatModel``（deep-copy init + model_copy +
ainvoke 委托）——同一骨架的第 10 份拷贝。现在统一从本模块导入：

    from tests.helpers.fake_model import SharedFakeModel as _FakeChatModel

子类只写差异面（``_generate`` 脚本、``bind_tools`` 断言），骨架行为由这里锁定：
* 类属性里的 list/dict/set 默认值按实例深拷贝（避免跨用例共享可变默认）；
* ClassVar 注解的类属性不进实例（对齐 pydantic 时代 ClassVar 语义，供
  ``observed`` 这类跨用例记录面使用）；
* ``model_copy`` 手写克隆（bind_tools 不可变语义的载体）；
* ``ainvoke`` 委托 ``_generate``（子类的脚本化逻辑挂点）。
"""

from __future__ import annotations

import copy
import typing


class SharedFakeModel:
    """自研协议桩模型的公共骨架；脚本化逻辑保留在子类 ``_generate``。"""

    def __init__(self, **kwargs):
        class_vars = {
            name
            for klass in type(self).__mro__
            for name, hint in (getattr(klass, "__annotations__", None) or {}).items()
            if (isinstance(hint, str) and "ClassVar" in hint) or typing.get_origin(hint) is typing.ClassVar
        }
        for name, default in vars(type(self)).items():
            if name.startswith("_") or name in class_vars:
                continue
            if isinstance(default, (list, dict, set)) and not callable(default):
                setattr(self, name, copy.deepcopy(default))
        for key, value in kwargs.items():
            setattr(self, key, value)

    def model_copy(self, *, update=None, deep=False):
        clone = object.__new__(type(self))
        clone.__dict__.update(self.__dict__)
        if update:
            for key, value in update.items():
                setattr(clone, key, value)
        return clone

    async def ainvoke(self, messages, **kwargs):
        return self._generate(messages)
