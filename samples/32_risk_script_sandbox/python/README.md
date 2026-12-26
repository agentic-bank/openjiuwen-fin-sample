# Python 版风控脚本沙箱执行

**待实现。**

Java 版已实现三种沙箱方式（本地目录沙箱、WASM 沙箱、虚拟机沙箱），见同级的 `../java/` 目录。

Python 版可基于 `openjiuwen` Python SDK 实现等价功能：
- 本地目录沙箱：`SysOperation(mode=LOCAL) + LocalWorkConfig`
- WASM 沙箱：`wasmtime` Python 包
- 虚拟机沙箱：`docker` Python SDK

待社区贡献或后续迭代补充。
