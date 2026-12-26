# 第三方组件

项目自己的 MITNC-1.0 仅适用于围谈原创部分。源码仓库提供依赖清单，不捆绑第三方运行库、浏览器或模型。具体版本见 [requirements.txt](requirements.txt)，各组件以相应版本上游的授权和声明为准。

| 组件 | 许可或使用范围 |
| --- | --- |
| Python、typing_extensions | PSF 相关许可 |
| pywebview、Uvicorn、Starlette、HTTPX、httpcore、click、idna、pycparser、websockets、pywin32-ctypes | BSD-3-Clause |
| FastAPI、Pydantic、pydantic_core、pythonnet、clr_loader、bottle、proxy_tools、anyio、annotated-doc、annotated-types、typing-inspection、altgraph、pefile、h11、setuptools | MIT |
| cffi | MIT-0 |
| cryptography、packaging | 分别可选 Apache-2.0 或 BSD-3-Clause、Apache-2.0 或 BSD-2-Clause |
| [certifi](https://github.com/certifi/python-certifi) | MPL-2.0，保留上游证书包原许可与来源 |
| [PyInstaller](https://pyinstaller.org/en/stable/license.html)、pyinstaller-hooks-contrib | 打包工具。PyInstaller 为 GPL 带分发例外，hooks 按文件适用各自许可 |
| Playwright | Apache-2.0，仅用于浏览器回归 |
| WebView2 Runtime、Chrome | 使用系统安装的环境，遵循各自条款 |

打包时 scripts_licenses.py 收集 Python 和已安装包的许可材料。发布前另行核对实际附带的文件、原生组件、声明及源码提供要求。
